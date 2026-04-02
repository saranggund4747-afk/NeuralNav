"""Normalize enriched repo dicts into RAG-friendly node JSON (lists, ids, counts)."""

from __future__ import annotations

import json
import os
import re
from collections import Counter

_EXT_TO_LANG = {
    ".py": "Python",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".jsx": "JavaScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".kt": "Kotlin",
    ".sql": "SQL",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".json": "JSON",
    ".md": "Markdown",
    ".html": "HTML",
    ".css": "CSS",
    ".sh": "Shell",
}

_SKIP_DIRS = frozenset({"venv", "__pycache__", ".git", "node_modules", "dist", "build"})

_STOP = frozenset({
    "the", "a", "an", "and", "or", "for", "with", "from", "this", "that", "uses", "provides",
    "handles", "contains", "module", "file", "class", "function", "data", "using", "based",
})

_BULLET_SPLIT = re.compile(r"[\n\r]+|(?:^|\n)\s*[-*•]\s+")


def norm_path(p: str) -> str:
    return (p or "").replace("\\", "/")


def description_to_list(text: str | None) -> list[str]:
    """Turn LLM prose into a list of short sentences (matches schema `description: [...]`)."""
    if not text or not str(text).strip():
        return ["Description unavailable."]
    s = str(text).strip()
    parts = _BULLET_SPLIT.split(s)
    out: list[str] = []
    for block in parts:
        block = block.strip()
        if not block:
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", block):
            t = sentence.strip().strip("-•* ").strip()
            if len(t) > 3:
                out.append(t)
    if not out:
        out = [s[:500]]
    return out[:24]


def simple_keywords(*text_parts: str, extra: list[str] | None = None, limit: int = 12) -> list[str]:
    words: list[str] = []
    for part in text_parts:
        if not part:
            continue
        for w in re.findall(r"[a-zA-Z][a-zA-Z0-9_+-]{2,}", part.lower()):
            if w not in _STOP and not w.isdigit():
                words.append(w)
    for e in extra or []:
        if e:
            words.append(e.lower().replace(" ", "-"))
    counts = Counter(words)
    ranked = [w for w, _ in counts.most_common(limit * 2)]
    seen: set[str] = set()
    result: list[str] = []
    for w in ranked:
        key = w.replace("-", "")
        if key in seen:
            continue
        seen.add(key)
        result.append(w.replace("_", " ") if "_" in w else w)
        if len(result) >= limit:
            break
    return result


def technologies_list(repo_path: str) -> list[str]:
    from pathlib import Path

    out: list[str] = []
    req = Path(repo_path) / "requirements.txt"
    if req.is_file():
        try:
            for line in req.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                line = line.split("#", 1)[0].strip()
                pkg = line.split("==")[0].split("~=")[0].split("<")[0].split(">")[0]
                pkg = pkg.split("[", 1)[0].strip()
                if pkg:
                    out.append(pkg)
        except OSError:
            pass
    pj = Path(repo_path) / "package.json"
    if pj.is_file():
        try:
            data = json.loads(pj.read_text(encoding="utf-8", errors="replace"))
            for k in list((data.get("dependencies") or {}).keys())[:40]:
                out.append(k)
            for k in list((data.get("devDependencies") or {}).keys())[:20]:
                out.append(k)
        except (json.JSONDecodeError, OSError):
            pass
    seen: set[str] = set()
    uniq: list[str] = []
    for x in out:
        xl = x.lower()
        if xl not in seen:
            seen.add(xl)
            uniq.append(x)
    return uniq[:40]


def primary_languages_from_repo(repo_path: str) -> list[str]:
    counts: Counter[str] = Counter()
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext in _EXT_TO_LANG:
                counts[_EXT_TO_LANG[ext]] += 1
    if not counts:
        return ["Python"]
    return [lang for lang, _ in counts.most_common(12)]


def root_folder_names(repo_path: str) -> list[str]:
    try:
        return sorted(
            d for d in os.listdir(repo_path)
            if os.path.isdir(os.path.join(repo_path, d)) and d not in _SKIP_DIRS
        )
    except OSError:
        return []


def folder_display_path(folder_path_norm: str) -> str:
    if not folder_path_norm:
        return ""
    return folder_path_norm.rstrip("/") + "/"


def parent_folder_field(parent: str | None) -> str | None:
    if parent is None or parent == "":
        return None
    return norm_path(parent).rstrip("/") + "/"


def function_visibility(name: str) -> str:
    """Dunder methods are treated as public API; single-leading-underscore as private."""
    if name.startswith("__") and name.endswith("__"):
        return "public"
    if name.startswith("_"):
        return "private"
    return "public"


def method_names_from_signatures(methods_list: list[str] | None) -> list[str]:
    if not methods_list:
        return []
    names: list[str] = []
    for m in methods_list:
        if "(" in m:
            names.append(m.split("(", 1)[0].strip())
        else:
            names.append(m.strip())
    return names


def calls_for_function(
    all_calls: list[dict],
    file_path: str,
    caller: str,
) -> list[str]:
    fp = norm_path(file_path)
    callees: list[str] = []
    seen: set[str] = set()
    for c in all_calls:
        if norm_path(c.get("file_path", "")) != fp:
            continue
        if c.get("caller") != caller:
            continue
        ce = c.get("callee")
        if ce and ce not in seen:
            seen.add(ce)
            callees.append(ce)
    return sorted(callees)


def function_node_id(file_path: str, name: str, class_name: str | None) -> str:
    p = norm_path(file_path)
    if class_name:
        return f"{p}::{class_name}::{name}"
    return f"{p}::{name}"


def scoped_graph_id(repo_graph_id: str, local_id: str) -> str:
    """
    Neo4j logical node id, unique per repository. `local_id` is the path-relative
    id (e.g. folder::src, file::a.py, or function_node_id output); `repo_graph_id`
    is the Repository node's id (e.g. repo::myproject).
    """
    if not local_id:
        return repo_graph_id
    return f"{repo_graph_id}/{local_id}"


_TECH_DISPLAY: dict[str, str] = {
    "fastapi": "FastAPI",
    "sqlalchemy": "SQLAlchemy",
    "pydantic": "Pydantic",
    "uvicorn": "Uvicorn",
    "httpx": "HTTPX",
    "starlette": "Starlette",
    "requests": "Requests",
    "django": "Django",
    "flask": "Flask",
    "celery": "Celery",
    "aiohttp": "aiohttp",
    "asyncpg": "asyncpg",
    "psycopg2": "psycopg2",
    "psycopg2-binary": "psycopg2",
    "motor": "Motor",
    "pymongo": "PyMongo",
    "boto3": "Boto3",
    "numpy": "NumPy",
    "pandas": "Pandas",
    "pytest": "pytest",
    "bcrypt": "bcrypt",
    "cryptography": "Cryptography",
    "passlib": "Passlib",
    "redis": "Redis",
    "neo4j": "Neo4j",
    "ujson": "uJSON",
    "orjson": "orjson",
    "python-dotenv": "python-dotenv",
    "python-jose": "python-jose",
}


def technology_display_name(package_name: str) -> str:
    """Readable labels for graph `main_technologies` (e.g. fastapi -> FastAPI)."""
    raw = (package_name or "").strip()
    if not raw:
        return raw
    key = raw.lower().replace("_", "-")
    if key in _TECH_DISPLAY:
        return _TECH_DISPLAY[key]
    parts = [p for p in re.split(r"[-_.]+", raw) if p]
    if not parts:
        return raw
    return " ".join(p[:1].upper() + p[1:].lower() if len(p) > 1 else p.upper() for p in parts)


def entry_points_list(repo_path: str) -> list[str]:
    found: list[str] = []
    names = ("main.py", "app.py", "__main__.py", "manage.py", "run.py")
    for n in names:
        p = os.path.join(repo_path, n)
        if os.path.isfile(p):
            found.append(n.replace("\\", "/"))
    try:
        for child in sorted(os.listdir(repo_path)):
            cdir = os.path.join(repo_path, child)
            if not os.path.isdir(cdir) or child in {"venv", "__pycache__", ".git", "node_modules"}:
                continue
            for n in ("main.py", "__main__.py", "app.py"):
                if os.path.isfile(os.path.join(cdir, n)):
                    found.append(f"{child}/{n}".replace("\\", "/"))
    except OSError:
        pass
    return found[:20]


def finalize_repository_node(
    r: dict,
    repo: dict,
    repo_path: str | None,
) -> dict:
    name = r.get("name") or ""
    desc = description_to_list(r.get("description"))
    entry = entry_points_list(repo_path) if repo_path and os.path.isdir(repo_path) else []
    tech_raw = technologies_list(repo_path) if repo_path and os.path.isdir(repo_path) else []
    tech = [technology_display_name(t) for t in tech_raw]
    files_n = len(repo.get("files") or [])
    classes_n = len(repo.get("classes") or [])
    funcs_n = len(repo.get("functions") or [])
    return {
        "id": f"repo::{norm_path(name)}",
        "type": "Repository",
        "language": "python",
        "name": name,
        "description": desc,
        "main_technologies": tech,
        "entry_points": entry,
        "num_files": files_n,
        "num_classes": classes_n,
        "num_functions": funcs_n,
        "embedding": [],
    }


def finalize_folder_node(folder: dict, repo: dict, repo_graph_id: str) -> dict:
    fpath = norm_path(folder.get("path") or "")
    path_slash = folder_display_path(fpath)
    parent = parent_folder_field(folder.get("parent"))
    files = repo.get("files") or []
    direct = [
        fi for fi in files
        if norm_path(os.path.dirname(fi.get("path") or fi.get("file_path", ""))) == fpath
    ]
    desc_text = folder.get("description")
    if isinstance(desc_text, list):
        desc_list = desc_text
    else:
        desc_list = description_to_list(desc_text)
    kw = simple_keywords(
        " ".join(desc_list),
        folder.get("name", ""),
        path_slash,
        extra=[folder.get("name", "")],
    )
    local_fid = f"folder::{fpath}" if fpath else "folder::"
    fid = scoped_graph_id(repo_graph_id, local_fid)
    return {
        "id": fid,
        "type": "Folder",
        "name": folder.get("name", ""),
        "path": path_slash if path_slash else "",
        "description": desc_list,
        "parent_folder": parent,
        "num_files": len(direct),
        "keywords": kw,
        "embedding": [],
    }


def finalize_file_node(fi: dict, repo: dict, repo_graph_id: str) -> dict:
    path = norm_path(fi.get("path") or fi.get("file_path", ""))
    name = fi.get("name") or fi.get("file_name") or os.path.basename(path)
    desc_text = fi.get("description")
    desc_list = desc_text if isinstance(desc_text, list) else description_to_list(desc_text)
    imports = _imports_for_file_path(repo, path)
    funcs = _functions_for_path(repo, path)
    classes = _classes_for_path(repo, path)
    top_names = [fn["name"] for fn in funcs if not fn.get("class_name")]
    export_names = sorted(set(top_names + [c.get("name", "") for c in classes if c.get("name")]))
    kw = simple_keywords(" ".join(desc_list), name, path, extra=imports[:5])
    return {
        "id": scoped_graph_id(repo_graph_id, f"file::{path}"),
        "type": "File",
        "language": "python",
        "name": name,
        "path": path,
        "description": desc_list,
        "imports": imports,
        "exports": export_names,
        "num_classes": len(classes),
        "num_functions": len(funcs),
        "keywords": kw,
        "embedding": [],
    }


def finalize_class_node(cls: dict, repo: dict, repo_graph_id: str) -> dict:
    fp = norm_path(cls.get("file_path", ""))
    cname = cls.get("name", "")
    desc_text = cls.get("description")
    desc_list = desc_text if isinstance(desc_text, list) else description_to_list(desc_text)
    methods_full = cls.get("methods_list") or []
    methods = method_names_from_signatures(methods_full)
    imports = _imports_for_file_path(repo, fp)
    inherits = cls.get("inherits_from") or []
    kw = simple_keywords(
        " ".join(desc_list),
        cname,
        " ".join(inherits),
        extra=methods[:5],
    )
    start = int(cls.get("start_line") or 1)
    end = int(cls.get("end_line") if cls.get("end_line") is not None else start)
    return {
        "id": scoped_graph_id(repo_graph_id, f"{fp}::{cname}"),
        "type": "Class",
        "language": "python",
        "name": cname,
        "file_path": fp,
        "start_line": start,
        "end_line": end,
        "description": desc_list,
        "methods": methods,
        "inherits_from": inherits,
        "imports": imports,
        "keywords": kw,
        "num_methods": len(methods),
        "embedding": [],
    }


def finalize_function_node(fn: dict, repo: dict, repo_graph_id: str) -> dict:
    fp = norm_path(fn.get("file_path", ""))
    fname = fn.get("name", "")
    caller = fname
    class_name = fn.get("class_name")
    desc_text = fn.get("description")
    desc_list = desc_text if isinstance(desc_text, list) else description_to_list(desc_text)
    imports = _imports_for_file_path(repo, fp)
    calls = calls_for_function(repo.get("calls") or [], fp, caller)
    raw_params = fn.get("parameters_typed")
    if raw_params:
        params = [
            {"name": str(p.get("name", "")), "type": str(p.get("type") or "Any")}
            for p in raw_params
            if isinstance(p, dict)
        ]
    else:
        params = [
            {"name": n, "type": "Any"}
            for n in (fn.get("parameters") or [])
            if isinstance(n, str)
        ]
    start = int(fn.get("start_line") or 1)
    end = int(fn.get("end_line") if fn.get("end_line") is not None else start)
    num_lines = max(0, end - start + 1) if end >= start else 0
    visibility = function_visibility(fname)
    ret = fn.get("returns")
    sig = fn.get("signature") or fname
    kw = simple_keywords(
        " ".join(desc_list),
        sig,
        " ".join(imports[:8]),
        extra=calls[:6],
    )
    return {
        "id": scoped_graph_id(repo_graph_id, function_node_id(fp, fname, class_name)),
        "type": "Function",
        "language": "python",
        "name": fname,
        "file_path": fp,
        "start_line": start,
        "end_line": end,
        "signature": sig,
        "description": desc_list,
        "parameters": params,
        "returns": ret,
        "imports": imports,
        "calls": calls,
        "keywords": kw,
        "class_name": class_name,
        "visibility": visibility,
        "num_lines": num_lines,
        "embedding": [],
    }


def _imports_for_file_path(repo: dict, file_path: str) -> list[str]:
    fp = norm_path(file_path)
    return sorted({
        row["module"]
        for row in (repo.get("imports") or [])
        if norm_path(row.get("file_path", "")) == fp
    })


def _functions_for_path(repo: dict, file_path: str) -> list[dict]:
    fp = norm_path(file_path)
    return [f for f in (repo.get("functions") or []) if norm_path(f.get("file_path", "")) == fp]


def _classes_for_path(repo: dict, file_path: str) -> list[dict]:
    fp = norm_path(file_path)
    return [c for c in (repo.get("classes") or []) if norm_path(c.get("file_path", "")) == fp]


def finalize_repo_export(repo: dict, repo_path: str | None) -> dict:
    """Graph-shaped export: repository, folders, files, classes, functions only."""
    r = repo.get("repository") or {}
    if isinstance(r, str):
        r = {"name": r}
    repo_node = finalize_repository_node(dict(r), repo, repo_path)
    repo_graph_id = repo_node["id"]

    folders_out = [
        finalize_folder_node(dict(f), repo, repo_graph_id) for f in (repo.get("folders") or [])
    ]
    files_out = [finalize_file_node(dict(f), repo, repo_graph_id) for f in (repo.get("files") or [])]
    functions_out = [
        finalize_function_node(dict(fn), repo, repo_graph_id) for fn in (repo.get("functions") or [])
    ]
    classes_out = [
        finalize_class_node(dict(c), repo, repo_graph_id) for c in (repo.get("classes") or [])
    ]

    return {
        "repository": repo_node,
        "folders": folders_out,
        "files": files_out,
        "classes": classes_out,
        "functions": functions_out,
    }
