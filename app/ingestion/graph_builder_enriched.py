"""
Load `finalize_repo_export`-shaped JSON into Neo4j in one transaction.

Expects keys: repository, folders, files, classes, functions.
"""

from __future__ import annotations

import json
from typing import Any

from app.graph.neo4j_client import Neo4jClient
from app.ingestion.node_schema import function_node_id, norm_path, scoped_graph_id


def _clean_props(
    data: dict[str, Any],
    *,
    repo_key: str,
    repo_graph_id: str,
) -> dict[str, Any]:
    """Neo4j-safe properties; nested structures as JSON strings."""
    out: dict[str, Any] = {"repo_key": repo_key, "repo_graph_id": repo_graph_id}
    for k, v in data.items():
        if k in ("repo_key", "repo_graph_id"):
            continue
        if k == "embedding" and not v:
            continue
        if v is None:
            continue
        if isinstance(v, (str, int, float, bool)):
            out[k] = v
        elif isinstance(v, list):
            if not v:
                continue
            if all(isinstance(x, str) for x in v):
                out[k] = v
            elif all(isinstance(x, (int, float, bool, str)) or x is None for x in v):
                out[k] = list(v)
            else:
                out[k] = json.dumps(v, ensure_ascii=False)
        elif isinstance(v, dict):
            out[k] = json.dumps(v, ensure_ascii=False)
        else:
            out[k] = str(v)
    return out


def _folder_node_id(repo_graph_id: str, folder_path_norm: str) -> str:
    p = norm_path(folder_path_norm).rstrip("/")
    local = f"folder::{p}" if p else "folder::"
    return scoped_graph_id(repo_graph_id, local)


def _build_function_index(
    repo_graph_id: str, functions: list[dict]
) -> tuple[set[str], list[tuple[str, str, str | None, str]]]:
    ids: set[str] = set()
    rows: list[tuple[str, str, str | None, str]] = []
    for fn in functions:
        fp = norm_path(fn.get("file_path", ""))
        name = fn.get("name") or ""
        cn = fn.get("class_name")
        fid = fn.get("id") or scoped_graph_id(repo_graph_id, function_node_id(fp, name, cn))
        ids.add(fid)
        rows.append((fid, fp, cn if cn else None, name))
    return ids, rows


def _resolve_callee(
    repo_graph_id: str,
    callee: str,
    caller_file: str,
    caller_class: str | None,
    id_set: set[str],
    rows: list[tuple[str, str, str | None, str]],
) -> str | None:
    cf = norm_path(caller_file)
    tid = scoped_graph_id(repo_graph_id, function_node_id(cf, callee, None))
    if tid in id_set:
        return tid
    if caller_class:
        mid = scoped_graph_id(repo_graph_id, function_node_id(cf, callee, caller_class))
        if mid in id_set:
            return mid
    matches = [fid for fid, fp, _, n in rows if fp == cf and n == callee]
    if len(matches) == 1:
        return matches[0]
    return None


def write_enriched_graph(client: Neo4jClient, enriched: dict[str, Any], *, source_url: str) -> None:
    """
    Persist enriched export. All writes run in a single write transaction.
    """
    repo = enriched.get("repository") or {}
    repo_graph_id = repo.get("id") or ""
    repo_key = source_url.rstrip("/").split("/")[-1]
    if not repo_graph_id:
        raise ValueError("enriched.repository.id is required")

    folders = enriched.get("folders") or []
    files = enriched.get("files") or []
    classes = enriched.get("classes") or []
    functions = enriched.get("functions") or []

    id_set, fn_rows = _build_function_index(repo_graph_id, functions)

    repo_props = _clean_props({**repo, "source_url": source_url}, repo_key=repo_key, repo_graph_id=repo_graph_id)

    folder_payloads = [
        (_clean_props(f, repo_key=repo_key, repo_graph_id=repo_graph_id), f.get("id"), f.get("parent_folder"))
        for f in folders
    ]
    file_payloads = [(_clean_props(f, repo_key=repo_key, repo_graph_id=repo_graph_id), f.get("id")) for f in files]
    class_payloads = [(_clean_props(c, repo_key=repo_key, repo_graph_id=repo_graph_id), c.get("id")) for c in classes]
    function_payloads = [
        (_clean_props(fn, repo_key=repo_key, repo_graph_id=repo_graph_id), fn.get("id")) for fn in functions
    ]

    call_edges: list[tuple[str, str]] = []
    for fn in functions:
        caller_id = fn.get("id") or scoped_graph_id(
            repo_graph_id,
            function_node_id(
                norm_path(fn.get("file_path", "")),
                fn.get("name") or "",
                fn.get("class_name"),
            ),
        )
        fp = norm_path(fn.get("file_path", ""))
        cclass = fn.get("class_name")
        for callee in fn.get("calls") or []:
            if not isinstance(callee, str):
                continue
            target = _resolve_callee(
                repo_graph_id, callee, fp, cclass if cclass else None, id_set, fn_rows
            )
            if target:
                call_edges.append((caller_id, target))

    def work(tx) -> None:
        tx.run(
            """
            MERGE (r:Repository {id: $id})
            SET r += $props
            """,
            {"id": repo_graph_id, "props": repo_props},
        )

        for props, fid, _parent in folder_payloads:
            if not fid:
                continue
            tx.run(
                """
                MERGE (n:Folder {id: $id})
                SET n += $props
                """,
                {"id": fid, "props": props},
            )

        for props, fid in file_payloads:
            if not fid:
                continue
            tx.run(
                """
                MERGE (n:File {id: $id})
                SET n += $props
                """,
                {"id": fid, "props": props},
            )

        for props, cid in class_payloads:
            if not cid:
                continue
            tx.run(
                """
                MERGE (n:Class {id: $id})
                SET n += $props
                """,
                {"id": cid, "props": props},
            )

        for props, fnid in function_payloads:
            if not fnid:
                continue
            tx.run(
                """
                MERGE (n:Function {id: $id})
                SET n += $props
                """,
                {"id": fnid, "props": props},
            )

        for props, fid, parent_folder in folder_payloads:
            if not fid:
                continue
            if not parent_folder:
                tx.run(
                    """
                    MATCH (r:Repository {id: $rid})
                    MATCH (f:Folder {id: $fid})
                    MERGE (r)-[:HAS_FOLDER]->(f)
                    """,
                    {"rid": repo_graph_id, "fid": fid},
                )
            else:
                parent_path = norm_path(str(parent_folder).rstrip("/"))
                pid = _folder_node_id(repo_graph_id, parent_path)
                tx.run(
                    """
                    MATCH (p:Folder {id: $pid})
                    MATCH (c:Folder {id: $cid})
                    MERGE (p)-[:CONTAINS_FOLDER]->(c)
                    """,
                    {"pid": pid, "cid": fid},
                )

        for props, fid in file_payloads:
            if not fid:
                continue
            path = norm_path(props.get("path", ""))
            parent = norm_path(path.rsplit("/", 1)[0]) if "/" in path else ""
            if parent:
                pfid = _folder_node_id(repo_graph_id, parent)
                hit = tx.run(
                    "MATCH (fo:Folder {id: $id}) RETURN 1 AS ok LIMIT 1",
                    {"id": pfid},
                ).single()
                if hit:
                    tx.run(
                        """
                        MATCH (fo:Folder {id: $pfid})
                        MATCH (fi:File {id: $fid})
                        MERGE (fo)-[:HAS_FILE]->(fi)
                        """,
                        {"pfid": pfid, "fid": fid},
                    )
                    continue
            tx.run(
                """
                MATCH (r:Repository {id: $rid})
                MATCH (fi:File {id: $fid})
                MERGE (r)-[:HAS_FILE]->(fi)
                """,
                {"rid": repo_graph_id, "fid": fid},
            )

        for props, cid in class_payloads:
            if not cid:
                continue
            fp = norm_path(props.get("file_path", ""))
            if not fp:
                continue
            fiid = scoped_graph_id(repo_graph_id, f"file::{fp}")
            tx.run(
                """
                MATCH (fi:File {id: $fiid})
                MATCH (c:Class {id: $cid})
                MERGE (fi)-[:DECLARES_CLASS]->(c)
                """,
                {"fiid": fiid, "cid": cid},
            )

        for props, fnid in function_payloads:
            if not fnid:
                continue
            fp = norm_path(props.get("file_path", ""))
            cname = props.get("class_name")
            fiid = scoped_graph_id(repo_graph_id, f"file::{fp}")
            if cname:
                cid = scoped_graph_id(repo_graph_id, f"{fp}::{cname}")
                tx.run(
                    """
                    MATCH (c:Class {id: $cid})
                    MATCH (fn:Function {id: $fnid})
                    MERGE (c)-[:HAS_METHOD]->(fn)
                    """,
                    {"cid": cid, "fnid": fnid},
                )
            else:
                tx.run(
                    """
                    MATCH (fi:File {id: $fiid})
                    MATCH (fn:Function {id: $fnid})
                    MERGE (fi)-[:DECLARES_FUNCTION]->(fn)
                    """,
                    {"fiid": fiid, "fnid": fnid},
                )

        for a, b in call_edges:
            tx.run(
                """
                MATCH (x:Function {id: $a})
                MATCH (y:Function {id: $b})
                MERGE (x)-[:CALLS]->(y)
                """,
                {"a": a, "b": b},
            )

    with client.driver.session() as session:
        session.execute_write(work)
