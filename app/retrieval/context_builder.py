"""Assemble LLM context from vector hits and graph rows with size budgets."""

from __future__ import annotations

from typing import Any

from app.api.services.graph_context import _description_as_text
from app.config import (
    RETRIEVAL_DESC_SNIPPET_CHARS,
    RETRIEVAL_MAX_CHARS_PER_REPO,
    RETRIEVAL_MAX_CONTEXT_CHARS,
)


def _snip(s: str, n: int) -> str:
    s = (s or "").strip()
    if len(s) <= n:
        return s
    return s[: max(0, n - 3)] + "..."


def _format_vector_hits(
    hits: list[dict[str, Any]],
    repo_keys: list[str],
    budget: int,
) -> str:
    if not hits or budget < 80:
        return ""
    per_repo_cap = RETRIEVAL_MAX_CHARS_PER_REPO if len(repo_keys) > 1 else budget
    lines: list[str] = []
    used_by_repo: dict[str, int] = {k: 0 for k in repo_keys}
    total = 0

    def can_add(line: str, rk: str) -> bool:
        nonlocal total
        if total + len(line) + 1 > budget:
            return False
        if len(repo_keys) > 1 and used_by_repo.get(rk, 0) + len(line) > per_repo_cap:
            return False
        return True

    for h in sorted(hits, key=lambda x: float(x.get("score") or 0.0), reverse=True):
        rk = h.get("repo_key") or ""
        label = h.get("label") or "?"
        name = h.get("name") or ""
        path = h.get("path_or_file") or ""
        sig = h.get("signature") or ""
        desc = _snip(_description_as_text(h.get("description")), RETRIEVAL_DESC_SNIPPET_CHARS)
        sc = float(h.get("score") or 0.0)
        line = f"[repo:{rk}] [{label}] score={sc:.4f} {name} | {path}"
        if sig:
            line += f" | {sig}"
        if desc:
            line += f"\n    {desc}"
        if not can_add(line, rk):
            continue
        lines.append(line)
        total += len(line) + 1
        used_by_repo[rk] = used_by_repo.get(rk, 0) + len(line) + 1

    if not lines:
        return ""
    return "### Vector-ranked entities\n" + "\n".join(lines)


def _format_neighbors(rows: list[dict[str, Any]], budget: int) -> str:
    if not rows or budget < 60:
        return ""
    lines: list[str] = []
    total = 0
    for r in rows:
        line = (
            f"[repo:{r.get('repo_key')}] {r.get('direction')}: "
            f"{r.get('caller')} ({r.get('caller_file')}) -> "
            f"{r.get('callee')} ({r.get('callee_file')})"
        )
        if total + len(line) + 1 > budget:
            break
        lines.append(line)
        total += len(line) + 1
    if not lines:
        return ""
    return "### Call graph (neighbors)\n" + "\n".join(lines)


def _format_paths(rows: list[dict[str, Any]], budget: int) -> str:
    if not rows or budget < 60:
        return ""
    lines: list[str] = []
    total = 0
    for r in rows:
        names = r.get("names") or []
        files = r.get("files") or []
        chain = " -> ".join(f"{n}" for n in names if n)
        line = f"[repo:{r.get('repo_key')}] hops={r.get('hops')}: {chain}"
        if files:
            line += f"\n    files: {' -> '.join(str(f) for f in files if f)}"
        if total + len(line) + 1 > budget:
            break
        lines.append(line)
        total += len(line) + 1
    if not lines:
        return ""
    return "### Call paths (multi-hop)\n" + "\n".join(lines)


def _format_repos(summaries: list[dict[str, Any]], budget: int) -> str:
    if not summaries or budget < 40:
        return ""
    parts: list[str] = []
    total = 0
    for s in summaries:
        name = s.get("name") or ""
        rk = s.get("repo_key") or ""
        url = s.get("source_url") or ""
        desc = _snip(_description_as_text(s.get("description")), RETRIEVAL_DESC_SNIPPET_CHARS * 2)
        line = f"### Repository: {name} [repo:{rk}]"
        if url:
            line += f" ({url})"
        if desc:
            line += f"\n{desc}"
        if total + len(line) + 1 > budget:
            break
        parts.append(line)
        total += len(line) + 1
    return "\n\n".join(parts)


def build_retrieval_context(
    *,
    intent: str,
    vector_hits: list[dict[str, Any]],
    neighbor_rows: list[dict[str, Any]],
    path_rows: list[dict[str, Any]],
    repo_summaries: list[dict[str, Any]],
    repo_keys: list[str],
) -> tuple[str, dict[str, int]]:
    """
    Merge sections under RETRIEVAL_MAX_CONTEXT_CHARS.
    Returns (context_text, stats).
    """
    max_total = RETRIEVAL_MAX_CONTEXT_CHARS
    # Reserve tail budget for graph sections
    vec_budget = int(max_total * 0.55)
    rel_budget = int(max_total * 0.25)
    path_budget = int(max_total * 0.12)
    repo_budget = int(max_total * 0.18)

    sections: list[str] = []
    stats: dict[str, int] = {
        "vector_hits": len(vector_hits),
        "neighbor_rows": len(neighbor_rows),
        "path_rows": len(path_rows),
    }

    intro = (
        f"User intent (routing): {intent}\n"
        "Context may include multiple repositories; attribute facts to [repo:...] tags.\n"
    )
    sections.append(intro)

    repo_block = _format_repos(repo_summaries, repo_budget)
    if repo_block:
        sections.append(repo_block)

    vsec = _format_vector_hits(vector_hits, repo_keys, vec_budget)
    if vsec:
        sections.append(vsec)

    if intent == "PATH_QUERY" and path_rows:
        psec = _format_paths(path_rows, path_budget)
        if psec:
            sections.append(psec)
    if intent == "PATH_QUERY" and neighbor_rows:
        nsec = _format_neighbors(neighbor_rows, rel_budget // 2)
        if nsec:
            sections.append(nsec)
    elif intent == "RELATIONSHIP_QUERY" and neighbor_rows:
        nsec = _format_neighbors(neighbor_rows, rel_budget)
        if nsec:
            sections.append(nsec)
    elif intent in ("SEARCH", "EXPLAIN", "INVENTORY") and neighbor_rows:
        nsec = _format_neighbors(neighbor_rows, rel_budget // 2)
        if nsec:
            sections.append(nsec)

    text = "\n\n".join(s for s in sections if s)
    if len(text) > max_total:
        text = text[: max_total - 24] + "\n\n...[context truncated]"
    stats["context_chars"] = len(text)
    return text, stats
