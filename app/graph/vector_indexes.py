"""
Idempotent Neo4j 5.x vector indexes on `embedding` for all code graph labels.
Requires Neo4j 5.11+ with vector index support.
"""

from __future__ import annotations

from app.config import EMBEDDING_DIMENSION
from app.graph.neo4j_client import Neo4jClient

# Fixed index names (alphanumeric + underscore)
_INDEX_SPECS: list[tuple[str, str]] = [
    ("Repository", "idx_repository_embedding"),
    ("Folder", "idx_folder_embedding"),
    ("File", "idx_file_embedding"),
    ("Class", "idx_class_embedding"),
    ("Function", "idx_function_embedding"),
]

# Label → Neo4j vector index name (for db.index.vector.queryNodes)
VECTOR_INDEX_NAMES: dict[str, str] = {label: name for label, name in _INDEX_SPECS}


def ensure_vector_indexes(client: Neo4jClient, *, dimensions: int | None = None) -> None:
    """
    CREATE VECTOR INDEX ... IF NOT EXISTS for each label.
    `dimensions` should match the embedding model (default from config).
    """
    dim = dimensions if dimensions is not None else EMBEDDING_DIMENSION
    for label, index_name in _INDEX_SPECS:
        cypher = (
            f"CREATE VECTOR INDEX {index_name} IF NOT EXISTS "
            f"FOR (n:{label}) ON (n.embedding) "
            "OPTIONS { indexConfig: { "
            f"`vector.dimensions`: {dim}, "
            "`vector.similarity_function`: 'cosine' "
            "} }"
        )
        client.run(cypher)
