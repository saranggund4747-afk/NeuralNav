"""LLM-backed summaries for repo / folder / file / class / function entities."""

import asyncio
import os
from typing import Any

from openai import AsyncOpenAI

from app.ingestion.node_schema import (
    entry_points_list,
    primary_languages_from_repo,
    root_folder_names,
    technologies_list,
)
from app.llm.llm_client import (
    async_chat_completion,
    async_openai_client,
    chat_completion,
    default_llm_semaphore,
)
from app.llm.prompts import (
    CLASS_SYSTEM_PROMPT,
    CLASS_USER_PROMPT,
    DESCRIPTION_SYSTEM_PROMPT,
    FILE_SYSTEM_PROMPT,
    FILE_USER_PROMPT,
    FOLDER_SYSTEM_PROMPT,
    FOLDER_USER_PROMPT,
    REPOSITORY_SYSTEM_PROMPT,
    REPOSITORY_USER_PROMPT,
)


def _brace_escape(s) -> str:
    if s is None:
        return ""
    return str(s).replace("{", "{{").replace("}", "}}")


def _llm_describe(system: str, user_message: str) -> str:
    try:
        return chat_completion(system, user_message, temperature=0.2)
    except Exception as e:
        print("LLM Error:", e)
        return "Description unavailable"


def _function_user_message(func_name: str, context: str) -> str:
    return f"""
Entity: {_brace_escape(func_name)}

Context:
{_brace_escape(context)}
"""


def generate_description(title: str, context: str) -> str:
    return _llm_describe(DESCRIPTION_SYSTEM_PROMPT, _function_user_message(title, context))


async def _llm_describe_async(
    client: AsyncOpenAI,
    sem: asyncio.Semaphore,
    system: str,
    user_message: str,
) -> str:
    try:
        return await async_chat_completion(
            client,
            system,
            user_message,
            temperature=0.2,
            semaphore=sem,
        )
    except Exception as e:
        print("LLM Error:", e)
        return "Description unavailable"


async def _batch_descriptions(
    client: AsyncOpenAI,
    sem: asyncio.Semaphore,
    jobs: list[tuple[str, str, dict[str, Any]]],
) -> None:
    """Run LLM calls in parallel; each job is (system_prompt, user_message, target_dict)."""

    async def one(system: str, user: str, target: dict[str, Any]) -> None:
        target["description"] = await _llm_describe_async(client, sem, system, user)

    await asyncio.gather(*[one(s, u, t) for s, u, t in jobs])


def enrich_functions(data: dict) -> dict:
    """LLM descriptions for every function in this parse result (code stripped after)."""

    async def _run() -> None:
        async with async_openai_client() as client:
            sem = default_llm_semaphore()
            imports = data.get("imports", [])
            jobs: list[tuple[str, str, dict[str, Any]]] = []
            for func in data["functions"]:
                context = f"""
Imports: {imports}
Signature: {func.get("signature")}
Docstring: {func.get("docstring")}
Code: {func.get("code")}
"""
                user = _function_user_message(func["name"], context)
                jobs.append((DESCRIPTION_SYSTEM_PROMPT, user, func))
            await _batch_descriptions(client, sem, jobs)

    asyncio.run(_run())
    for func in data["functions"]:
        func.pop("code", None)
    return data


def _norm_path(p: str) -> str:
    return (p or "").replace("\\", "/")


def _parent_key(p: str | None) -> str:
    if p is None:
        return ""
    return _norm_path(p)


def gather_repo_metadata(repo_path: str) -> dict[str, str]:
    langs = primary_languages_from_repo(repo_path)
    tech_pkgs = technologies_list(repo_path)
    tech = ", ".join(tech_pkgs) if tech_pkgs else "(not detected)"
    eps = entry_points_list(repo_path)
    entry_points = ", ".join(eps) if eps else "(none detected)"
    roots = root_folder_names(repo_path)
    root_folders = ", ".join(roots) if roots else "(none)"
    readme = _read_readme_snippet(repo_path)
    return {
        "languages": ", ".join(langs) if langs else "Unknown",
        "main_technologies": tech,
        "entry_points": entry_points,
        "root_folders": root_folders,
        "readme_snippet": readme or "(no README found)",
    }


def _read_readme_snippet(repo_path: str, max_chars: int = 3500) -> str:
    for name in ("README.md", "README.rst", "README.txt", "README"):
        p = os.path.join(repo_path, name)
        if os.path.isfile(p):
            try:
                with open(p, encoding="utf-8", errors="replace") as fp:
                    return fp.read(max_chars)
            except OSError:
                return ""
    return ""


def enrich_repository(repo: dict, repo_path: str | None) -> dict:
    r = repo.get("repository")
    if isinstance(r, str):
        repo["repository"] = {"name": r}
        r = repo["repository"]
    elif not isinstance(r, dict):
        repo["repository"] = {"name": ""}
        r = repo["repository"]

    name = r.get("name") or ""
    meta = gather_repo_metadata(repo_path) if repo_path and os.path.isdir(repo_path) else {
        "languages": "Unknown",
        "main_technologies": "(not detected)",
        "entry_points": "(none detected)",
        "root_folders": "(none)",
        "readme_snippet": "(no README found)",
    }
    user = REPOSITORY_USER_PROMPT.format(
        repo_name=_brace_escape(name),
        languages=_brace_escape(meta["languages"]),
        main_technologies=_brace_escape(meta["main_technologies"]),
        entry_points=_brace_escape(meta["entry_points"]),
        root_folders=_brace_escape(meta["root_folders"]),
        readme_snippet=_brace_escape(meta["readme_snippet"]),
    )
    r["description"] = _llm_describe(REPOSITORY_SYSTEM_PROMPT, user)
    r["id"] = f"repo::{_norm_path(name)}"
    r["type"] = "Repository"
    return repo


def _functions_for_file(repo: dict, file_path: str) -> list[dict]:
    n = _norm_path(file_path)
    return [
        f for f in (repo.get("functions") or [])
        if _norm_path(f.get("file_path", "")) == n
    ]


def _classes_for_file(repo: dict, file_path: str) -> list[dict]:
    n = _norm_path(file_path)
    return [
        c for c in (repo.get("classes") or [])
        if _norm_path(c.get("file_path", "")) == n
    ]


def _imports_for_file(repo: dict, file_path: str) -> list[str]:
    n = _norm_path(file_path)
    return [
        row["module"]
        for row in (repo.get("imports") or [])
        if _norm_path(row.get("file_path", "")) == n
    ]


async def _enrich_all_async(
    repo: dict,
    repo_path: str | None,
    function_description_jobs: list[tuple[str, str, dict[str, Any]]] | None,
) -> dict:
    """Parallel LLM passes: functions → files → classes → folders; then sync repository."""
    async with async_openai_client() as client:
        sem = default_llm_semaphore()

        if function_description_jobs:
            await _batch_descriptions(client, sem, function_description_jobs)

        file_jobs: list[tuple[str, str, dict[str, Any]]] = []
        for file in repo["files"]:
            file_funcs = _functions_for_file(repo, file["file_path"])
            top_funcs = [f["name"] for f in file_funcs if not f.get("class_name")]
            top_sigs = [f.get("signature", f["name"]) for f in file_funcs if not f.get("class_name")]
            class_names = [c["name"] for c in _classes_for_file(repo, file["file_path"])]
            exports = sorted(set(top_funcs + class_names))
            imports_str = ", ".join(_imports_for_file(repo, file["file_path"]))
            user = FILE_USER_PROMPT.format(
                file_name=_brace_escape(file["file_name"]),
                file_path=_brace_escape(file["file_path"]),
                imports=_brace_escape(imports_str if imports_str else "(none)"),
                exports=_brace_escape(", ".join(exports) if exports else "(none inferred)"),
                classes_list=_brace_escape(", ".join(class_names) if class_names else "(none)"),
                functions_list=_brace_escape(", ".join(top_sigs) if top_sigs else "(none)"),
                docstring=_brace_escape(file.get("module_docstring") or "(none)"),
            )
            file_jobs.append((FILE_SYSTEM_PROMPT, user, file))
        if file_jobs:
            await _batch_descriptions(client, sem, file_jobs)
        for file in repo["files"]:
            file["id"] = f"file::{file['file_path']}"
            file["type"] = "File"

        class_jobs: list[tuple[str, str, dict[str, Any]]] = []
        for cls in repo.get("classes") or []:
            imports = ", ".join(_imports_for_file(repo, cls["file_path"]))
            inherits = cls.get("inherits_from") or []
            methods = cls.get("methods_list") or []
            user = CLASS_USER_PROMPT.format(
                class_name=_brace_escape(cls["name"]),
                file_path=_brace_escape(cls["file_path"]),
                inherits_from=_brace_escape(", ".join(inherits) if inherits else "(none)"),
                imports=_brace_escape(imports),
                methods_list=_brace_escape("\n".join(methods) if methods else "(none)"),
                docstring=_brace_escape(cls.get("docstring") or "(none)"),
                code_snippet=_brace_escape(cls.get("code_snippet") or "(unavailable)"),
            )
            class_jobs.append((CLASS_SYSTEM_PROMPT, user, cls))
        if class_jobs:
            await _batch_descriptions(client, sem, class_jobs)
        for cls in repo.get("classes") or []:
            cls["id"] = f"{cls['file_path']}::{cls['name']}"
            cls["type"] = "Class"
            cls.pop("code_snippet", None)

        files = repo.get("files") or []
        folders = repo.get("folders") or []
        folder_jobs: list[tuple[str, str, dict[str, Any]]] = []
        for folder in folders:
            fpath = _norm_path(folder.get("path") or "")
            sub_names = sorted(
                fo["name"]
                for fo in folders
                if _parent_key(fo.get("parent")) == fpath
            )
            direct_files = [
                fi for fi in files
                if _norm_path(os.path.dirname(fi["file_path"])) == fpath
            ]
            file_names = sorted(fi["file_name"] for fi in direct_files)
            desc_parts = [
                f"{fi['file_name']}: {fi.get('description', '')}"
                for fi in direct_files
                if fi.get("description")
            ]
            file_ctx = "\n".join(desc_parts) if desc_parts else "(no file descriptions yet — infer from file names only)"
            user = FOLDER_USER_PROMPT.format(
                folder_name=_brace_escape(folder.get("name", "")),
                folder_path=_brace_escape(fpath or "(repository root)"),
                sub_folders_list=_brace_escape(", ".join(sub_names) if sub_names else "(none)"),
                files_list=_brace_escape(", ".join(file_names) if file_names else "(none)"),
                file_descriptions_concatenated=_brace_escape(file_ctx),
            )
            folder_jobs.append((FOLDER_SYSTEM_PROMPT, user, folder))
        if folder_jobs:
            await _batch_descriptions(client, sem, folder_jobs)
        for folder in folders:
            folder["id"] = f"folder::{folder['path']}"
            folder["type"] = "Folder"

    enrich_repository(repo, repo_path)
    return repo


def enrich_all(
    repo: dict,
    repo_path: str | None = None,
    *,
    function_description_jobs: list[tuple[str, str, dict[str, Any]]] | None = None,
) -> dict:
    from app.ingestion.node_schema import finalize_repo_export

    async def _run() -> dict:
        return await _enrich_all_async(repo, repo_path, function_description_jobs)

    asyncio.run(_run())
    return finalize_repo_export(repo, repo_path)


def build_function_description_job(
    func_row: dict[str, Any],
    imports: list[str],
    name: str,
    signature: str | None,
    docstring: str | None,
    code: str | None,
) -> tuple[str, str, dict[str, Any]]:
    context = f"""
Imports: {imports}
Signature: {signature}
Docstring: {docstring}
Code: {code}
"""
    user = _function_user_message(name, context)
    return (DESCRIPTION_SYSTEM_PROMPT, user, func_row)
