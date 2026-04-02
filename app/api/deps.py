from typing import Annotated

from fastapi import Depends, Request

from app.graph.neo4j_client import Neo4jClient


def get_neo4j(request: Request) -> Neo4jClient:
    client = getattr(request.app.state, "neo4j", None)
    if client is None:
        raise RuntimeError("Neo4j client not initialized")
    return client


Neo4jDep = Annotated[Neo4jClient, Depends(get_neo4j)]
