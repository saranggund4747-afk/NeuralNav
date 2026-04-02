import asyncio
import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.api.deps import Neo4jDep
from app.api.schemas import QueryRequest, QueryResponse
from app.applications.registry import UnknownApplicationError, resolve_query_repo_keys
from app.llm.conversational_guard import CHITCHAT_REPLY_MARKDOWN, is_conversational_non_code_query
from app.llm.llm_client import async_openai_client, default_llm_semaphore
from app.llm.prompt_router import (
    async_generate_final_answer,
    async_stream_final_answer,
    resolve_prompt_intent,
)
from app.llm.query_reformulator import reformulate_query
from app.retrieval.pipeline import run_retrieval_sync

router = APIRouter(tags=["query"])


def _sse_meta(payload: dict) -> str:
    return f"event: meta\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _sse_token(text: str) -> str:
    return f"event: token\ndata: {json.dumps({'t': text}, ensure_ascii=False)}\n\n"


def _sse_error(message: str) -> str:
    return f"event: error\ndata: {json.dumps({'message': message}, ensure_ascii=False)}\n\n"


def _sse_done() -> str:
    return "event: done\ndata: {}\n\n"


def _intent_detail_public(meta: dict, *, prompt_intent: str | None = None) -> dict:
    out = {
        "intent": meta.get("intent"),
        "priority": meta.get("priority"),
        "matched_keywords": meta.get("matched_keywords") or [],
    }
    if prompt_intent is not None:
        out["prompt_intent"] = prompt_intent
    return out


def _history_payload(body: QueryRequest) -> list[dict[str, str]] | None:
    if not body.history:
        return None
    return [{"role": m.role, "content": m.content} for m in body.history]


async def _resolve_scope_or_422(body: QueryRequest) -> tuple[list[str], str | None]:
    try:
        return resolve_query_repo_keys(application=body.application, repo_url=body.repo_url)
    except UnknownApplicationError:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown application id: {body.application!r}. Check config/applications.json.",
        ) from None
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.post("/query", response_model=QueryResponse)
@router.post("/ask", response_model=QueryResponse)
@router.post("/chat", response_model=QueryResponse)
async def ask(body: QueryRequest, neo4j: Neo4jDep) -> QueryResponse:
    repo_keys, app_id = await _resolve_scope_or_422(body)
    if is_conversational_non_code_query(body.question):
        chitchat_meta = {"intent": "CHITCHAT", "priority": None, "matched_keywords": []}
        return QueryResponse(
            answer=CHITCHAT_REPLY_MARKDOWN,
            context_functions_shown=0,
            indexed_functions_in_scope=0,
            intent="CHITCHAT",
            intent_detail=_intent_detail_public(chitchat_meta, prompt_intent="CHITCHAT"),
            application=app_id,
            repo_keys=repo_keys,
        )
    hist = _history_payload(body)
    hist_list = hist if hist is not None else []
    reformulated = await asyncio.to_thread(reformulate_query, body.question, hist_list)
    bundle = await asyncio.to_thread(
        run_retrieval_sync,
        neo4j,
        reformulated,
        repo_keys,
        application=app_id,
    )
    prompt_intent = resolve_prompt_intent(bundle)
    try:
        async with async_openai_client() as client:
            sem = default_llm_semaphore()
            answer = await async_generate_final_answer(
                client,
                prompt_intent,
                bundle.context,
                body.question,
                history=hist,
                semaphore=sem,
            )
    except ValueError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e

    return QueryResponse(
        answer=answer,
        context_functions_shown=bundle.context_functions_shown,
        indexed_functions_in_scope=bundle.indexed_functions_in_scope,
        intent=str(bundle.intent_meta.get("intent")),
        intent_detail=_intent_detail_public(bundle.intent_meta, prompt_intent=prompt_intent),
        application=app_id,
        repo_keys=bundle.repo_keys,
    )


@router.post("/query/stream")
@router.post("/ask/stream")
@router.post("/chat/stream")
async def ask_stream(body: QueryRequest, neo4j: Neo4jDep) -> StreamingResponse:
    """
    Server-Sent Events stream. See docs/retrieval_sse.md for the contract.
    Events: meta (once), token (many), error (optional), done (once).
    """
    repo_keys, app_id = await _resolve_scope_or_422(body)
    hist = _history_payload(body)

    async def event_gen():
        if is_conversational_non_code_query(body.question):
            yield _sse_meta(
                {
                    "intent": "CHITCHAT",
                    "prompt_intent": "CHITCHAT",
                    "repo_keys": repo_keys,
                    "application": app_id,
                    "stats": {},
                    "retrieval_query": None,
                }
            )
            yield _sse_token(CHITCHAT_REPLY_MARKDOWN)
            yield _sse_done()
            return

        hist_list = hist if hist is not None else []
        reformulated = await asyncio.to_thread(reformulate_query, body.question, hist_list)
        bundle = await asyncio.to_thread(
            run_retrieval_sync,
            neo4j,
            reformulated,
            repo_keys,
            application=app_id,
        )
        prompt_intent = resolve_prompt_intent(bundle)
        yield _sse_meta(
            {
                "intent": bundle.intent_meta.get("intent"),
                "prompt_intent": prompt_intent,
                "repo_keys": bundle.repo_keys,
                "application": bundle.application,
                "stats": bundle.stats,
                "retrieval_query": reformulated,
            }
        )
        try:
            async with async_openai_client() as client:
                sem = default_llm_semaphore()
                async for piece in async_stream_final_answer(
                    client,
                    prompt_intent,
                    bundle.context,
                    body.question,
                    history=hist,
                    semaphore=sem,
                ):
                    yield _sse_token(piece)
        except ValueError as e:
            yield _sse_error(str(e))
            return
        except Exception as e:
            yield _sse_error(str(e))
            return
        yield _sse_done()

    return StreamingResponse(event_gen(), media_type="text/event-stream")
