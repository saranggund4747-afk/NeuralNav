import json
import os

from app.config import (
    EMBEDDING_ENABLED,
    NEO4J_PASSWORD,
    NEO4J_URI,
    NEO4J_USER,
    REPO_STORAGE,
)
from app.graph.neo4j_client import Neo4jClient
from app.ingestion.description_generator import build_function_description_job, enrich_all
from app.ingestion.embedding_generator import embed_enriched_export
from app.ingestion.graph_builder import process_single_repo
from app.ingestion.graph_builder_enriched import write_enriched_graph
from app.ingestion.node_schema import norm_path
from app.ingestion.parser import parse_file
from app.ingestion.repo_loader import download_repo, get_repo_structure


def ingest_to_graph(repo_url: str) -> str:
    repo_path = download_repo(repo_url)
    process_single_repo(repo_path, repo_url)
    return repo_path


def ingest_full_pipeline(repo_url: str, *, neo4j: Neo4jClient | None = None) -> dict:
    """
    Download GitHub archive → parse Python → parallel LLM descriptions → single Neo4j transaction.
    Returns paths, ids, and counts for job status.

    Pass ``neo4j`` to reuse the API process driver (avoids a new TCP/TLS connect per repo).
    Vector indexes are ensured once at app startup, not on every ingest.
    """
    repo_path = download_repo(repo_url)
    enriched = process_repo_to_enriched_json(repo_path)
    if EMBEDDING_ENABLED:
        embed_enriched_export(enriched)
    own_client = neo4j is None
    client = neo4j or Neo4jClient(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD)
    try:
        write_enriched_graph(client, enriched, source_url=repo_url)
    finally:
        if own_client:
            client.close()
    repo_key = repo_url.rstrip("/").split("/")[-1]
    return {
        "repo_path": repo_path,
        "repository_id": enriched["repository"]["id"],
        "repo_key": repo_key,
        "counts": {
            "folders": len(enriched.get("folders") or []),
            "files": len(enriched.get("files") or []),
            "classes": len(enriched.get("classes") or []),
            "functions": len(enriched.get("functions") or []),
        },
    }


def process_repo_to_enriched_json(repo_path: str) -> dict:
    files, folders = get_repo_structure(repo_path)
    for fo in folders:
        fo["path"] = norm_path(fo.get("path") or "")
        par = fo.get("parent")
        fo["parent"] = None if par is None else norm_path(par)
    repo_name = os.path.basename(repo_path.rstrip(os.sep))
    repo_output = {
        "repository": {"name": repo_name},
        "folders": folders,
        "files": [],
        "classes": [],
        "calls": [],
        "imports": [],
        "globals": [],
        "functions": [],
    }
    function_description_jobs: list = []
    for file in files:
        full_path = os.path.join(repo_path, file["path"])
        rel_path = norm_path(file["path"])
        data = parse_file(full_path)
        if not data:
            continue
        imports = data.get("imports", [])

        for fn in data["functions"]:
            row = {
                "name": fn["name"],
                "file_path": rel_path,
                "parameters": fn.get("parameters"),
                "parameters_typed": fn.get("parameters_typed"),
                "class_name": fn.get("class_name"),
                "signature": fn.get("signature"),
                "docstring": fn.get("docstring"),
                "description": None,
                "start_line": fn.get("start_line"),
                "end_line": fn.get("end_line"),
                "returns": fn.get("returns"),
            }
            function_description_jobs.append(
                build_function_description_job(
                    row,
                    imports,
                    fn["name"],
                    fn.get("signature"),
                    fn.get("docstring"),
                    fn.get("code"),
                )
            )
            repo_output["functions"].append(row)

        for c in data["classes"]:
            repo_output["classes"].append({**c, "file_path": rel_path})

        for call in data["calls"]:
            repo_output["calls"].append({
                "caller": call["caller"],
                "callee": call["callee"],
                "file_path": rel_path,
            })

        for mod in data["imports"]:
            repo_output["imports"].append({
                "module": mod,
                "file_path": rel_path,
            })

        for g in data["globals"]:
            repo_output["globals"].append({
                "name": g["name"],
                "file_path": rel_path,
            })

        repo_output["files"].append({
            "file_name": file["name"],
            "file_path": rel_path,
            "module_docstring": data.get("module_docstring"),
        })

    return enrich_all(
        repo_output,
        repo_path,
        function_description_jobs=function_description_jobs or None,
    )


def export_all_repos_json(output_file: str = "all_repos_output.json") -> None:
    all_data = []
    if not os.path.isdir(REPO_STORAGE):
        os.makedirs(REPO_STORAGE, exist_ok=True)
    for name in os.listdir(REPO_STORAGE):
        repo_path = os.path.join(REPO_STORAGE, name)
        if os.path.isdir(repo_path):
            all_data.append(process_repo_to_enriched_json(repo_path))
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(all_data, f, indent=2)
    print("JSON exported to", output_file)
