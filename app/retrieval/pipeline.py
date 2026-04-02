"""Sync retrieval: intent → vector (parallel) → graph → context; optional function fallback."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.api.services.graph_context import context_block, fetch_function_context_for_repo_keys
from app.config import EMBEDDING_ENABLED, RETRIEVAL_FALLBACK_FUNCTION_LIMIT
from app.embeddings.embedding_model import encode_texts
from app.graph.neo4j_client import Neo4jClient
from app.retrieval.context_builder import build_retrieval_context
from app.retrieval.graph_traversal import (
    fetch_repository_summaries,
    traverse_call_neighbors,
    traverse_call_paths,
)
from app.retrieval.intent import classify_intent
from app.retrieval.vector_search import collect_vector_hits_parallel, function_seed_ids


@dataclass
class RetrievalBundle:
    context: str
    intent_meta: dict[str, Any]
    repo_keys: list[str]
    application: str | None
    context_functions_shown: int
    indexed_functions_in_scope: int
    stats: dict[str, Any] = field(default_factory=dict)


def run_retrieval_sync(
    client: Neo4jClient,
    question: str,
    repo_keys: list[str],
    *,
    application: str | None = None,
) -> RetrievalBundle:
    intent_meta = classify_intent(question)
    intent = str(intent_meta.get("intent") or "GENERAL")

    embedding: list[float] | None = None
    if EMBEDDING_ENABLED:
        try:
            embedding = encode_texts([question])[0]
        except Exception:
            embedding = None

    vector_hits: list[dict[str, Any]] = []
    if embedding:
        vector_hits = collect_vector_hits_parallel(client, embedding, repo_keys)

    seeds = function_seed_ids(vector_hits, 12)
    neighbor_rows: list[dict[str, Any]] = []
    path_rows: list[dict[str, Any]] = []

    if intent == "PATH_QUERY" and seeds:
        path_rows = traverse_call_paths(client, repo_keys, seeds)
        neighbor_rows = traverse_call_neighbors(client, repo_keys, seeds)
    elif intent == "RELATIONSHIP_QUERY" and seeds:
        neighbor_rows = traverse_call_neighbors(client, repo_keys, seeds)
    elif intent in ("SEARCH", "EXPLAIN", "INVENTORY", "COMPARE") and seeds:
        neighbor_rows = traverse_call_neighbors(client, repo_keys, seeds[:6])

    repo_summaries = fetch_repository_summaries(client, repo_keys)

    context, ctx_stats = build_retrieval_context(
        intent=intent,
        vector_hits=vector_hits,
        neighbor_rows=neighbor_rows,
        path_rows=path_rows,
        repo_summaries=repo_summaries,
        repo_keys=repo_keys,
    )

    _, indexed_total = fetch_function_context_for_repo_keys(
        client, repo_keys, limit=RETRIEVAL_FALLBACK_FUNCTION_LIMIT
    )

    used_fallback = False
    if len(context.strip()) < 120 or (
        not vector_hits and not neighbor_rows and not path_rows
    ):
        rows, total = fetch_function_context_for_repo_keys(
            client, repo_keys, limit=RETRIEVAL_FALLBACK_FUNCTION_LIMIT
        )
        fb = context_block(rows)
        context = (
            context
            + "\n\n### Fallback function sample (limited graph signals)\n"
            + fb
        )
        used_fallback = True
        indexed_total = total
        ctx_stats["fallback_function_rows"] = len(rows)

    if vector_hits:
        ctx_stats["vector_top_score"] = round(
            max(float(h.get("score") or 0.0) for h in vector_hits),
            6,
        )

    fn_shown = len([h for h in vector_hits if h.get("label") == "Function"])
    fn_shown += len(neighbor_rows)
    if used_fallback:
        fn_shown = max(fn_shown, int(ctx_stats.get("fallback_function_rows", 0)))

    ctx_stats["used_fallback"] = used_fallback
    return RetrievalBundle(
        context=context,
        intent_meta=intent_meta,
        repo_keys=list(repo_keys),
        application=application,
        context_functions_shown=min(fn_shown, 500),
        indexed_functions_in_scope=int(indexed_total),
        stats=ctx_stats,
    )
