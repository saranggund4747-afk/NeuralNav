"""Pull structured context from Neo4j for code Q&A."""

from app.graph.neo4j_client import Neo4jClient

CONTEXT_LIMIT = 120


def repo_key_from_url(repo_url: str) -> str:
    return repo_url.rstrip("/").split("/")[-1]


def _description_as_text(raw: object) -> str:
    if raw is None:
        return ""
    if isinstance(raw, list):
        return " ".join(str(x) for x in raw if x).strip()
    return str(raw).strip()


def fetch_function_context_for_repo_keys(
    client: Neo4jClient,
    repo_keys: list[str],
    *,
    limit: int = CONTEXT_LIMIT,
) -> tuple[list[dict], int]:
    """Sample functions across one or more repos (repo_key on each row)."""
    if not repo_keys:
        return [], 0
    rows = client.records(
        """
        MATCH (f:Function)
        WHERE f.repo_key IN $repo_keys
        RETURN f.name AS name,
               f.file_path AS file_path,
               f.signature AS signature,
               coalesce(f.docstring, "") AS docstring,
               f.description AS description,
               f.repo_key AS repo_key
        LIMIT $limit
        """,
        {"repo_keys": repo_keys, "limit": limit},
    )
    counts = client.records(
        """
        MATCH (f:Function)
        WHERE f.repo_key IN $repo_keys
        RETURN count(f) AS c
        """,
        {"repo_keys": repo_keys},
    )
    total = int(counts[0]["c"]) if counts else 0
    for r in rows:
        doc = (r.get("docstring") or "").strip()
        if not doc:
            doc = _description_as_text(r.get("description"))
        r["docstring"] = doc
        r.pop("description", None)
    return rows, total


def fetch_function_context(
    client: Neo4jClient,
    *,
    repo_url: str | None,
    limit: int = CONTEXT_LIMIT,
) -> tuple[list[dict], int]:
    """
    Returns (rows for prompting, total approximate count for that scope).
    Rows contain name, file_path, signature, docstring (from description when present).
    """
    key = repo_key_from_url(repo_url) if repo_url else None
    if key:
        return fetch_function_context_for_repo_keys(client, [key], limit=limit)

    rows = client.records(
        """
        MATCH (f:Function)
        RETURN f.name AS name,
               f.file_path AS file_path,
               f.signature AS signature,
               coalesce(f.docstring, "") AS docstring,
               f.description AS description
        LIMIT $limit
        """,
        {"limit": limit},
    )
    counts = client.records("MATCH (f:Function) RETURN count(f) AS c")
    total = int(counts[0]["c"]) if counts else 0
    for r in rows:
        doc = (r.get("docstring") or "").strip()
        if not doc:
            doc = _description_as_text(r.get("description"))
        r["docstring"] = doc
        r.pop("description", None)
    return rows, total


def context_block(rows: list[dict]) -> str:
    parts: list[str] = []
    for r in rows:
        sig = r.get("signature") or ""
        doc = (r.get("docstring") or "").strip()
        path = r.get("file_path") or ""
        name = r.get("name") or ""
        rk = r.get("repo_key")
        prefix = f"[repo:{rk}] " if rk else ""
        line = f"- {prefix}{path} :: {name} :: {sig}"
        if doc:
            line += f"\n  doc: {doc[:400]}"
        parts.append(line)
    return "\n".join(parts) if parts else "(no functions indexed yet)"
