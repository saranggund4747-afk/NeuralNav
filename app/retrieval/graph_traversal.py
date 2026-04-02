"""Intent-specific Cypher; call-graph expansion stays within each seed's repo_key."""

from __future__ import annotations

from typing import Any

from app.config import RETRIEVAL_PATH_MAX_DEPTH, RETRIEVAL_PATH_ROW_LIMIT, RETRIEVAL_REL_CALL_LIMIT
from app.graph.neo4j_client import Neo4jClient


def fetch_repository_summaries(client: Neo4jClient, repo_keys: list[str]) -> list[dict[str, Any]]:
    if not repo_keys:
        return []
    return client.records(
        """
        MATCH (r:Repository)
        WHERE r.repo_key IN $repo_keys
        RETURN coalesce(r.name, "") AS name,
               r.repo_key AS repo_key,
               r.description AS description,
               coalesce(r.source_url, "") AS source_url
        """,
        {"repo_keys": repo_keys},
    )


def traverse_call_neighbors(
    client: Neo4jClient,
    repo_keys: list[str],
    seed_ids: list[str],
) -> list[dict[str, Any]]:
    if not seed_ids:
        return []
    lim = max(1, RETRIEVAL_REL_CALL_LIMIT // 2)
    out_rows = client.records(
        """
        MATCH (f:Function)-[:CALLS]->(g:Function)
        WHERE f.id IN $seed_ids AND f.repo_key IN $repo_keys
          AND g.repo_key = f.repo_key
        RETURN f.repo_key AS repo_key,
               f.name AS caller, f.file_path AS caller_file,
               g.name AS callee, g.file_path AS callee_file,
               'out' AS direction
        LIMIT $lim
        """,
        {"seed_ids": seed_ids, "repo_keys": repo_keys, "lim": lim},
    )
    in_rows = client.records(
        """
        MATCH (g:Function)-[:CALLS]->(f:Function)
        WHERE f.id IN $seed_ids AND f.repo_key IN $repo_keys
          AND g.repo_key = f.repo_key
        RETURN f.repo_key AS repo_key,
               g.name AS caller, g.file_path AS caller_file,
               f.name AS callee, f.file_path AS callee_file,
               'in' AS direction
        LIMIT $lim
        """,
        {"seed_ids": seed_ids, "repo_keys": repo_keys, "lim": lim},
    )
    return out_rows + in_rows


def traverse_call_paths(
    client: Neo4jClient,
    repo_keys: list[str],
    seed_ids: list[str],
) -> list[dict[str, Any]]:
    if not seed_ids:
        return []
    d = max(1, min(RETRIEVAL_PATH_MAX_DEPTH, 6))
    q = f"""
    MATCH p = (f:Function)-[:CALLS*1..{d}]->(g:Function)
    WHERE f.id IN $seed_ids AND f.repo_key IN $repo_keys AND g.repo_key = f.repo_key
    RETURN f.repo_key AS repo_key,
           [n IN nodes(p) | coalesce(n.name, "?")] AS names,
           [n IN nodes(p) | coalesce(n.file_path, "")] AS files,
           length(p) AS hops
    LIMIT $lim
    """
    return client.records(
        q,
        {"seed_ids": seed_ids, "repo_keys": repo_keys, "lim": RETRIEVAL_PATH_ROW_LIMIT},
    )
