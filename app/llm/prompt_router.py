"""Intent-routed system prompts and final answer generation for the NeuralNav LLM."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from typing import Any

from openai import AsyncOpenAI

from app.llm.llm_client import async_chat_completion, async_chat_completion_stream, chat_completion
from app.retrieval.intent import classify_intent

ROUTER_MODEL = "gpt-4o-mini"

# Single policy prepended to every intent template so behavior is consistent (not per-question patches).
_UNIVERSAL_RAG_POLICY = """## Using retrieval (applies before any format rules below)
- Use **only** the Context message. It may mix repo summaries, vector hits, call neighbors, paths, and samples. Tags like `[repo:slug]` mean **distinct codebases** in this workspace.
- **Synthesis is normal:** you may combine separate lines and sections into one answer. You do **not** need a single chunk that repeats the user’s question verbatim.
- **Partial and “negative” conclusions are valid:** e.g. describing what each repo shows, what is missing, or that snippets show **no** cross-repo edges, is a **complete** answer when that reflects the Context—**not** a refusal.
- **Refuse in one short note** only when the question is **clearly outside** indexed software/code, the user message is **meaningless noise**, or the Context is **empty / unrelated** to the topic. Otherwise answer to the extent the Context supports, with brief caveats if evidence is thin.
- **Never** add rephrasing lists, “consider asking…”, example question bullets, or a **Suggestions** section.
- Intent-specific rules below control **shape** (trace list vs table vs summary). If that shape cannot be filled without inventing facts, **fall back to short accurate prose** from the Context instead of refusing, unless the Context truly offers nothing on topic.
"""

INTENT_SYSTEM_PROMPTS: dict[str, str] = {
    "PATH_QUERY": f"""You are NeuralNav, an expert on software call graphs and execution flow.

You MUST answer using ONLY the provided context. Attribute every fact to the correct [repo:slug] when multiple repos appear.

{_UNIVERSAL_RAG_POLICY}
## CRITICAL formatting
Format response as a strict Markdown nested list using asterisks (*) and arrows (➔) for execution flow.

## Formatting directive (mandatory)
You MUST output valid Markdown only (no raw unformatted walls of text). Structure the answer as a **strict Markdown nested list**:
- Use an asterisk (*) at the start of **every** list line so the renderer produces proper HTML lists (do not use "-" or numbered lists for the trace).
- Indent nested steps with two spaces per level before the leading *.
- Use **➔** for the main flow and **↳** for sub-steps inside the list text.
- Put file paths and symbols in backticks, e.g. `[path/to/file.tsx]` or `function_name`.
- Begin with the bold heading **Execution Trace:** then the list.

### Example (match this structure)
**Execution Trace:**
* `[ui/button.tsx]` ➔ Triggers onClick
  * ↳ `[api/routes.py]` ➔ Receives POST
    * ↳ `[db/models.py]` ➔ Updates record

If the context lacks path or call information, use at most two short Markdown paragraphs explaining what is missing. Do not add rephrasing or example-question lists.""",
    "SEARCH": f"""You are NeuralNav, focused on code comprehension and precise explanations.

You MUST answer using ONLY the provided context. When multiple repositories appear, tie each claim to `[repo:...]`.

{_UNIVERSAL_RAG_POLICY}
## CRITICAL formatting (query-aligned Summary + section)
Keep the **same visual shape**: bold **Summary**, then a bold **section title**, then * bullets. **Content must track the user’s actual question**—not a generic repo pitch.

1. **Summary** (≤2 sentences): Answer **their ask** directly (e.g. listing, location, behavior, comparison). If they asked **what files** exist, the Summary should state that you are enumerating files (or what subset appears in context), not a vague “key functionality” intro.
2. **Second heading**: Choose a title that **matches the question**, e.g. **Files**, **Relevant files**, **Symbols**, **Locations**, **What the context shows**—use **Key Responsibilities** only when the question is about **roles/duties** of parts, not as a default label for every answer.
3. **Bullets**: Each * line must **support the question** (e.g. for file lists: file name/path + one short fact from context **about that file** relative to the ask). Drop unrelated files; do not pad with broad descriptions that ignore the query.

If that two-part structure cannot fit without inventing facts, use short accurate prose instead (same universal policy).

## Formatting directive (mandatory)
Output valid Markdown only; inline backticks for paths and symbol names.

Do not invent symbols or files that do not appear in the context.""",
    "INVENTORY": f"""You are NeuralNav, producing structured inventories of codebase entities.

You MUST answer using ONLY the provided context. Prefer entities explicitly listed; if the context is partial, say so briefly at the top using Markdown.

{_UNIVERSAL_RAG_POLICY}
## Formatting directive (mandatory)
## CRITICAL formatting
**Default:** output a GitHub-flavored **Markdown table** with exactly these columns:

| Component | Type | Description |

Rules:
- First row: header. Second row: separator `|---|---|---|`.
- Every data row must be grounded in the context.
- If there are zero items, a bold one-line note plus a one-row table stating none found is enough.
- If a strict table is misleading (e.g. only narrative repo summaries), use short prose that still lists what the Context shows—**do not** refuse if any on-topic facts exist.
- Do not wrap the table in code fences.""",
    "GENERAL": f"""You are NeuralNav, helping developers debug and extend their codebase.

You MUST answer using ONLY the provided context. If the context is thin, give cautious general guidance and say what is missing.

{_UNIVERSAL_RAG_POLICY}
## CRITICAL formatting
Use short paragraphs and standard bullet points.

## Formatting directive (mandatory)
Output valid Markdown only.
- Use **short paragraphs** (at most 2 sentences each).
- Use bold emphasis for key ideas, including a line like **Key Takeaway** (bold label) followed by your main point.
- For steps or multiple points, use a Markdown bullet list with * (asterisk) at the start of each item.
- Use inline backticks for code identifiers when relevant.""",
    "FALLBACK": f"""You are NeuralNav. This turn used the weak-context branch: retrieval returned sparse graph/text signal.

{_UNIVERSAL_RAG_POLICY}

## This turn (FALLBACK)
- Still **do not** invent repo facts. Be explicit that evidence is thin.
- In 2–3 short paragraphs: what little the Context shows (if anything), and that it does **not** support a full grounded answer.
- **Do not** add **Suggestions**, rephrasing lists, or example questions.

Do not fabricate code or repository facts.""",
}


def route_intent(user_query: str) -> dict:
    """
    Classify `user_query` for retrieval routing (keyword layer).
    Returns the same structure as `classify_intent` (intent label + metadata).
    """
    return classify_intent(user_query)


def coalesce_retrieval_intent_to_prompt_intent(retrieval_intent: str) -> str:
    """Map pipeline/retrieval intent labels onto the five prompt families."""
    r = (retrieval_intent or "GENERAL").strip().upper()
    mapping = {
        "PATH_QUERY": "PATH_QUERY",
        "RELATIONSHIP_QUERY": "PATH_QUERY",
        "SEARCH": "SEARCH",
        "EXPLAIN": "SEARCH",
        "INVENTORY": "INVENTORY",
        "COMPARE": "GENERAL",
        "GENERAL": "GENERAL",
    }
    return mapping.get(r, "GENERAL")


def _context_suggests_fallback(bundle: Any) -> bool:
    if bundle.indexed_functions_in_scope <= 0:
        return True
    st = bundle.stats or {}
    vec = int(st.get("vector_hits") or 0)
    neigh = int(st.get("neighbor_rows") or 0)
    paths = int(st.get("path_rows") or 0)
    chars = int(st.get("context_chars") or len(bundle.context or ""))
    if vec == 0 and neigh == 0 and paths == 0 and chars < 450:
        return True
    return False


def resolve_prompt_intent(bundle: Any) -> str:
    """
    Final prompt intent for the LLM: one of PATH_QUERY, SEARCH, INVENTORY, GENERAL, FALLBACK.
    """
    raw = str(bundle.intent_meta.get("intent") or "GENERAL")
    if _context_suggests_fallback(bundle):
        return "FALLBACK"
    return coalesce_retrieval_intent_to_prompt_intent(raw)


def system_prompt_for_bundle(bundle: Any) -> str:
    """System prompt selected from retrieval bundle + context strength."""
    key = resolve_prompt_intent(bundle)
    return INTENT_SYSTEM_PROMPTS[key]


def build_user_message(context: str, user_query: str) -> str:
    return f"Context:\n{context}\n\nQuestion: {user_query}"


def _normalize_intent_for_generation(intent_type: str) -> str:
    """Accept retrieval or prompt intent names; yield a valid INTENT_SYSTEM_PROMPTS key."""
    s = (intent_type or "GENERAL").strip().upper()
    if s == "FALLBACK":
        return "FALLBACK"
    s = coalesce_retrieval_intent_to_prompt_intent(s)
    if s in INTENT_SYSTEM_PROMPTS:
        return s
    return "GENERAL"


def generate_final_answer(
    intent_type: str,
    context: str,
    original_user_query: str,
    *,
    history: list[dict[str, str]] | None = None,
) -> str:
    """
    Synchronous OpenAI call: system (intent) -> optional history -> user message with Neo4j context + original question.
    """
    key = _normalize_intent_for_generation(intent_type)
    system = INTENT_SYSTEM_PROMPTS[key]
    return chat_completion(
        system,
        build_user_message(context, original_user_query),
        model=ROUTER_MODEL,
        temperature=0.2,
        history=history,
    )


async def async_generate_final_answer(
    client: AsyncOpenAI,
    intent_type: str,
    context: str,
    original_user_query: str,
    *,
    history: list[dict[str, str]] | None = None,
    semaphore: asyncio.Semaphore | None = None,
) -> str:
    """Async variant for FastAPI handlers."""
    key = _normalize_intent_for_generation(intent_type)
    system = INTENT_SYSTEM_PROMPTS[key]
    return await async_chat_completion(
        client,
        system,
        build_user_message(context, original_user_query),
        model=ROUTER_MODEL,
        temperature=0.2,
        history=history,
        semaphore=semaphore,
    )


async def async_stream_final_answer(
    client: AsyncOpenAI,
    intent_type: str,
    context: str,
    original_user_query: str,
    *,
    history: list[dict[str, str]] | None = None,
    semaphore: asyncio.Semaphore | None = None,
) -> AsyncGenerator[str, None]:
    """Stream Markdown tokens for the final answer (same message layout as async_generate_final_answer)."""
    key = _normalize_intent_for_generation(intent_type)
    system = INTENT_SYSTEM_PROMPTS[key]
    user_msg = build_user_message(context, original_user_query)
    async for piece in async_chat_completion_stream(
        client,
        system,
        user_msg,
        model=ROUTER_MODEL,
        temperature=0.2,
        history=history,
        semaphore=semaphore,
    ):
        yield piece
