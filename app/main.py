import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.ingest_queue import IngestWorkItem, ingest_worker_loop
from app.api.job_store import job_store
from app.api.routers import applications, query, repos
from app.config import EMBEDDING_DIMENSION, EMBEDDING_ENABLED, NEO4J_PASSWORD, NEO4J_URI, NEO4J_USER
from app.embeddings.embedding_model import embedding_dimension
from app.graph.neo4j_client import Neo4jClient
from app.graph.vector_indexes import ensure_vector_indexes

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.neo4j = Neo4jClient(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD)
    ingest_queue: asyncio.Queue[IngestWorkItem] = asyncio.Queue()
    app.state.ingest_queue = ingest_queue
    ingest_worker = asyncio.create_task(ingest_worker_loop(job_store, ingest_queue, app.state.neo4j))
    try:
        if EMBEDDING_ENABLED:
            try:
                dims = embedding_dimension()
            except ModuleNotFoundError:
                logger.warning(
                    "sentence-transformers missing; using EMBEDDING_DIMENSION=%s for vector indexes. "
                    "Run: pip install sentence-transformers",
                    EMBEDDING_DIMENSION,
                )
                dims = EMBEDDING_DIMENSION
        else:
            dims = None
        ensure_vector_indexes(app.state.neo4j, dimensions=dims)
        yield
    finally:
        ingest_worker.cancel()
        try:
            await ingest_worker
        except asyncio.CancelledError:
            pass
        app.state.neo4j.close()


app = FastAPI(
    title="NeuralNav API",
    description="Ingest Git repos into Neo4j and ask questions over the function graph.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(applications.router)
app.include_router(repos.router)
app.include_router(query.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
