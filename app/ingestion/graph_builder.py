from app.config import NEO4J_PASSWORD, NEO4J_URI, NEO4J_USER
from app.graph.neo4j_client import Neo4jClient
from app.ingestion.file_scanner import get_python_files
from app.ingestion.parser import parse_file


def process_single_repo(repo_path: str, repo_url: str) -> None:
    repo_name = repo_url.rstrip("/").split("/")[-1]
    client = Neo4jClient(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD)
    try:
        files = get_python_files(repo_path)
        for file_path in files:
            data = parse_file(file_path)
            if not data:
                continue

            for func in data["functions"]:
                func_id = f"{repo_name}::{func['file_path']}::{func['name']}"
                client.run(
                    """
                    MERGE (f:Function {id: $id})
                    SET f += $props
                    """,
                    {"id": func_id, "props": func},
                )

            for call in data["calls"]:
                caller_id = f"{repo_name}::{call['file_path']}::{call['caller']}"
                client.run(
                    """
                    MATCH (a:Function {id: $caller})
                    MERGE (b:Function {name: $callee})
                    MERGE (a)-[:CALLS]->(b)
                    """,
                    {"caller": caller_id, "callee": call["callee"]},
                )
    finally:
        client.close()
