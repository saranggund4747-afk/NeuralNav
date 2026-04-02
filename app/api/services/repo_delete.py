"""Remove an ingested repo from Neo4j and local REPO_STORAGE."""

import os
import shutil

from app.config import REPO_STORAGE
from app.graph.neo4j_client import Neo4jClient


def repo_slug_from_url(repo_url: str) -> str:
    return repo_url.strip().rstrip("/").split("/")[-1]


def remove_local_repo_clone(repo_slug: str) -> tuple[bool, list[str]]:
    """Remove `data/repos/{slug}` and `data/repos/{slug}.zip` if present."""
    removed: list[str] = []
    base = REPO_STORAGE
    dir_path = os.path.join(base, repo_slug)
    zip_path = os.path.join(base, f"{repo_slug}.zip")
    if os.path.isdir(dir_path):
        shutil.rmtree(dir_path, ignore_errors=True)
        removed.append(dir_path)
    if os.path.isfile(zip_path):
        try:
            os.remove(zip_path)
            removed.append(zip_path)
        except OSError:
            pass
    return bool(removed), removed


def detach_delete_by_repo_key(client: Neo4jClient, repo_key: str) -> int:
    """Delete all nodes with `repo_key` (enriched ingest). Returns count deleted."""

    def work(tx) -> int:
        rec = tx.run(
            "MATCH (n {repo_key: $k}) RETURN count(n) AS c",
            {"k": repo_key},
        ).single()
        n = int(rec["c"]) if rec else 0
        tx.run(
            "MATCH (n {repo_key: $k}) DETACH DELETE n",
            {"k": repo_key},
        )
        return n

    with client.driver.session() as session:
        return session.execute_write(work)


def delete_repo_everywhere(client: Neo4jClient, repo_url: str) -> dict:
    """
    `repo_url` same style as ingest (GitHub URL). Uses URL last segment as `repo_key`
    and local folder/zip name.
    """
    slug = repo_slug_from_url(repo_url)
    neo4j_deleted = detach_delete_by_repo_key(client, slug)
    disk_ok, paths = remove_local_repo_clone(slug)
    return {
        "repo_key": slug,
        "neo4j_nodes_deleted": neo4j_deleted,
        "local_paths_removed": paths,
        "had_local_files": disk_ok,
    }
