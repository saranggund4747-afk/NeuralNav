"""Sequential ingest queue: one worker processes all repos to cap load (LLM, RAM, CPU)."""

from __future__ import annotations

import asyncio
import logging
import sys
from dataclasses import dataclass

from app.api.job_store import JobStore
from app.applications.registry import register_repo_for_application
from app.graph.neo4j_client import Neo4jClient
from app.orchestrator.system_orchestrator import ingest_full_pipeline

logger = logging.getLogger(__name__)


def _emit_console(msg: str) -> None:
    """stderr + flush so the line always shows (stdout is often fully buffered when not a TTY)."""
    print(f"[ingest] {msg}", file=sys.stderr, flush=True)


@dataclass(frozen=True)
class IngestWorkItem:
    job_id: str
    repo_url: str
    application: str


async def _run_ingest_item(store: JobStore, item: IngestWorkItem, neo4j: Neo4jClient) -> None:
    store.mark_running(item.job_id)
    try:
        result = await asyncio.to_thread(ingest_full_pipeline, item.repo_url, neo4j=neo4j)
        store.mark_completed(item.job_id, result)
        await asyncio.to_thread(register_repo_for_application, item.application, item.repo_url)
        counts = result.get("counts") or {}
        _emit_console(
            f"Ingest completed: job_id={item.job_id} repo_key={result.get('repo_key')} "
            f"functions={counts.get('functions', 0)} files={counts.get('files', 0)}"
        )
    except Exception as e:
        logger.exception("Ingest failed for job %s", item.job_id)
        store.mark_failed(item.job_id, str(e))
        _emit_console(f"Ingest failed: job_id={item.job_id} repo={item.repo_url} error={e!s}")


async def ingest_worker_loop(
    store: JobStore,
    queue: asyncio.Queue[IngestWorkItem],
    neo4j: Neo4jClient,
) -> None:
    _emit_console("Ingest worker started (repos are processed one at a time)")
    try:
        while True:
            item = await queue.get()
            try:
                await _run_ingest_item(store, item, neo4j)
            finally:
                queue.task_done()
    except asyncio.CancelledError:
        _emit_console("Ingest worker stopped")
        raise
