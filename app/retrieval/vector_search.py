"""Parallel Neo4j vector index queries scoped by repo_key allowlist."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from app.config import (
    RETRIEVAL_MAX_VECTOR_ROWS_PER_LABEL,
    RETRIEVAL_VECTOR_K_CLASS,
    RETRIEVAL_VECTOR_K_FILE,
    RETRIEVAL_VECTOR_K_FUNCTION,
)
from app.graph.neo4j_client import Neo4jClient
from app.graph.vector_indexes import VECTOR_INDEX_NAMES


def query_vector_index(
    client: Neo4jClient,
    index_name: str,
    embedding: list[float],
    repo_keys: list[str],
    top_k: int,
) -> list[dict[str, Any]]:
    if not repo_keys or not embedding:
        return []
    try:
        rows = client.records(
            """
            CALL db.index.vector.queryNodes($indexName, $topK, $embedding)
            YIELD node, score
            WHERE node.repo_key IN $repo_keys
            RETURN labels(node)[0] AS label,
                   node.id AS id,
                   node.repo_key AS repo_key,
                   coalesce(node.name, "") AS name,
                   coalesce(node.file_path, node.path, "") AS path_or_file,
                   coalesce(node.signature, "") AS signature,
                   node.description AS description,
                   score AS score
            """,
            {
                "indexName": index_name,
                "topK": top_k,
                "embedding": embedding,
                "repo_keys": repo_keys,
            },
        )
        cap = min(top_k, RETRIEVAL_MAX_VECTOR_ROWS_PER_LABEL)
        return rows[:cap]
    except Exception:
        return []


_LABEL_PRIORITY: dict[str, int] = {
    "Function": 4,
    "Class": 3,
    "File": 2,
    "Folder": 1,
    "Repository": 0,
}


def _pri(label: str | None) -> int:
    return _LABEL_PRIORITY.get(label or "", -1)


def dedupe_vector_hits(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep one row per graph `id`; prefer higher label priority, then higher score."""
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        nid = r.get("id")
        if not nid:
            continue
        label = r.get("label")
        score = float(r.get("score") or 0.0)
        cur = best.get(nid)
        if cur is None:
            best[nid] = r
            continue
        c_label = cur.get("label")
        c_score = float(cur.get("score") or 0.0)
        if _pri(label) > _pri(c_label) or (_pri(label) == _pri(c_label) and score > c_score):
            best[nid] = r
    out = list(best.values())
    out.sort(key=lambda x: float(x.get("score") or 0.0), reverse=True)
    return out


def collect_vector_hits_parallel(
    client: Neo4jClient,
    embedding: list[float],
    repo_keys: list[str],
) -> list[dict[str, Any]]:
    if not embedding:
        return []
    specs: list[tuple[str, str, int]] = [
        ("Function", VECTOR_INDEX_NAMES["Function"], RETRIEVAL_VECTOR_K_FUNCTION),
        ("File", VECTOR_INDEX_NAMES["File"], RETRIEVAL_VECTOR_K_FILE),
        ("Class", VECTOR_INDEX_NAMES["Class"], RETRIEVAL_VECTOR_K_CLASS),
    ]
    merged: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        futs = {
            pool.submit(query_vector_index, client, idx, embedding, repo_keys, k): lab
            for lab, idx, k in specs
        }
        for fut in as_completed(futs):
            merged.extend(fut.result())
    return dedupe_vector_hits(merged)


def function_seed_ids(hits: list[dict[str, Any]], limit: int = 10) -> list[str]:
    out: list[str] = []
    for h in hits:
        if h.get("label") == "Function" and h.get("id"):
            out.append(str(h["id"]))
        if len(out) >= limit:
            break
    return out
