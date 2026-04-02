"""
Build compact embed text per node and set `embedding` on enriched export dicts.

Aligned with plan: semantic fields only; omit counts and line numbers from text.
"""

from __future__ import annotations

from typing import Any

from app.config import (
    EMBEDDING_CALLS_CAP,
    EMBEDDING_EXPORTS_CAP,
    EMBEDDING_IMPORTS_CAP,
    EMBEDDING_KEYWORDS_CAP,
    EMBEDDING_MAX_CHARS,
)
from app.embeddings.embedding_model import encode_texts


def _truncate(s: str, max_chars: int) -> str:
    s = (s or "").strip()
    if len(s) <= max_chars:
        return s
    return s[: max_chars - 3] + "..."


def _join_description(raw: Any) -> str:
    if raw is None:
        return ""
    if isinstance(raw, list):
        return " ".join(str(x).strip() for x in raw if x)
    return str(raw).strip()


def _cap_join_str(items: Any, cap: int) -> str:
    if not items:
        return ""
    seq = list(items)[:cap]
    return ", ".join(str(x) for x in seq if x is not None)


def _params_line(params: Any) -> str:
    if not params:
        return ""
    if isinstance(params, list) and params and isinstance(params[0], dict):
        parts = []
        for p in params:
            if not isinstance(p, dict):
                continue
            n = p.get("name", "")
            t = p.get("type", "Any")
            parts.append(f"{n}: {t}")
        return "; ".join(parts)
    return str(params)


def _repository_text(r: dict[str, Any]) -> str:
    parts = [
        f"Name: {r.get('name') or ''}",
        f"Language: {r.get('language') or ''}",
        f"Description: {_join_description(r.get('description'))}",
        f"Technologies: {_cap_join_str(r.get('main_technologies'), 40)}",
        f"Entry points: {_cap_join_str(r.get('entry_points'), 25)}",
    ]
    return _truncate("\n".join(parts), EMBEDDING_MAX_CHARS)


def _folder_text(f: dict[str, Any]) -> str:
    parts = [
        f"Name: {f.get('name') or ''}",
        f"Path: {f.get('path') or ''}",
        f"Parent: {f.get('parent_folder') or ''}",
        f"Description: {_join_description(f.get('description'))}",
        f"Keywords: {_cap_join_str(f.get('keywords'), EMBEDDING_KEYWORDS_CAP)}",
    ]
    return _truncate("\n".join(parts), EMBEDDING_MAX_CHARS)


def _file_text(fi: dict[str, Any]) -> str:
    parts = [
        f"Name: {fi.get('name') or ''}",
        f"Path: {fi.get('path') or ''}",
        f"Language: {fi.get('language') or ''}",
        f"Description: {_join_description(fi.get('description'))}",
        f"Imports: {_cap_join_str(fi.get('imports'), EMBEDDING_IMPORTS_CAP)}",
        f"Exports: {_cap_join_str(fi.get('exports'), EMBEDDING_EXPORTS_CAP)}",
        f"Keywords: {_cap_join_str(fi.get('keywords'), EMBEDDING_KEYWORDS_CAP)}",
    ]
    return _truncate("\n".join(parts), EMBEDDING_MAX_CHARS)


def _class_text(c: dict[str, Any]) -> str:
    parts = [
        f"Name: {c.get('name') or ''}",
        f"File: {c.get('file_path') or ''}",
        f"Language: {c.get('language') or ''}",
        f"Description: {_join_description(c.get('description'))}",
        f"Methods: {_cap_join_str(c.get('methods'), 50)}",
        f"Inherits: {_cap_join_str(c.get('inherits_from'), 20)}",
        f"Imports: {_cap_join_str(c.get('imports'), EMBEDDING_IMPORTS_CAP)}",
        f"Keywords: {_cap_join_str(c.get('keywords'), EMBEDDING_KEYWORDS_CAP)}",
    ]
    return _truncate("\n".join(parts), EMBEDDING_MAX_CHARS)


def _function_text(fn: dict[str, Any]) -> str:
    cn = fn.get("class_name")
    class_line = f"Class: {cn}" if cn else "Class: (module function)"
    parts = [
        f"Name: {fn.get('name') or ''}",
        f"File: {fn.get('file_path') or ''}",
        class_line,
        f"Language: {fn.get('language') or ''}",
        f"Signature: {fn.get('signature') or ''}",
        f"Description: {_join_description(fn.get('description'))}",
        f"Parameters: {_params_line(fn.get('parameters'))}",
        f"Returns: {fn.get('returns') or ''}",
        f"Imports: {_cap_join_str(fn.get('imports'), EMBEDDING_IMPORTS_CAP)}",
        f"Calls: {_cap_join_str(fn.get('calls'), EMBEDDING_CALLS_CAP)}",
        f"Visibility: {fn.get('visibility') or ''}",
        f"Keywords: {_cap_join_str(fn.get('keywords'), EMBEDDING_KEYWORDS_CAP)}",
    ]
    return _truncate("\n".join(parts), EMBEDDING_MAX_CHARS)


def embed_enriched_export(enriched: dict[str, Any]) -> None:
    """
    Mutate enriched dict in place: set `embedding` on repository, each folder,
    file, class, and function when embed text is non-empty.
    """
    jobs: list[tuple[dict[str, Any], str]] = []

    repo = enriched.get("repository")
    if isinstance(repo, dict):
        t = _repository_text(repo)
        if t:
            jobs.append((repo, t))

    for f in enriched.get("folders") or []:
        if isinstance(f, dict):
            t = _folder_text(f)
            if t:
                jobs.append((f, t))

    for fi in enriched.get("files") or []:
        if isinstance(fi, dict):
            t = _file_text(fi)
            if t:
                jobs.append((fi, t))

    for c in enriched.get("classes") or []:
        if isinstance(c, dict):
            t = _class_text(c)
            if t:
                jobs.append((c, t))

    for fn in enriched.get("functions") or []:
        if isinstance(fn, dict):
            t = _function_text(fn)
            if t:
                jobs.append((fn, t))

    if not jobs:
        return

    texts = [t for _, t in jobs]
    vectors = encode_texts(texts)
    if len(vectors) != len(jobs):
        raise RuntimeError("embedding count mismatch")

    for (node, _), vec in zip(jobs, vectors, strict=True):
        node["embedding"] = vec
