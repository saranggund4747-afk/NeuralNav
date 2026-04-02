import asyncio

from fastapi import APIRouter, HTTPException, Request

from app.api.deps import Neo4jDep
from app.api.ingest_queue import IngestWorkItem
from app.api.job_store import job_store
from app.applications.registry import UnknownApplicationError, list_repo_urls_for_application, remove_application_entry
from app.api.schemas import (
    DELETE_REPO_SUCCESS_MESSAGE,
    BatchIngestAccepted,
    BatchIngestJobItem,
    BatchIngestRequest,
    DeleteApplicationRequest,
    DeleteApplicationRepoResult,
    DeleteApplicationResponse,
    DeleteRepoRequest,
    DeleteRepoResponse,
    IngestAccepted,
    IngestRequest,
    JobStatusResponse,
)
from app.api.services.repo_delete import delete_repo_everywhere

router = APIRouter(tags=["ingest"])


@router.post(
    "/ingest",
    response_model=IngestAccepted,
    status_code=202,
    summary="Start repo ingest",
    responses={
        422: {
            "description": "Validation error (e.g. `repo_url` / `application` missing or shorter than min length).",
        },
    },
)
@router.post(
    "/upload",
    response_model=IngestAccepted,
    status_code=202,
    summary="Start repo ingest (alias of /ingest)",
    responses={
        422: {
            "description": "Validation error (e.g. `repo_url` / `application` missing or shorter than min length).",
        },
    },
)
async def start_ingest(request: Request, body: IngestRequest) -> IngestAccepted:
    """Queue full ingest: download → parse → parallel LLM descriptions → Neo4j (one write transaction)."""
    job = job_store.create(body.repo_url)
    await request.app.state.ingest_queue.put(
        IngestWorkItem(job.id, body.repo_url, body.application),
    )
    return IngestAccepted(job_id=job.id, poll_path=f"/jobs/{job.id}")


@router.post(
    "/ingest/batch",
    response_model=BatchIngestAccepted,
    status_code=202,
    summary="Start multiple repo ingests",
    responses={
        422: {
            "description": "Validation error (e.g. empty `repo_urls`, missing `application`, or too many URLs).",
        },
    },
)
@router.post(
    "/upload/batch",
    response_model=BatchIngestAccepted,
    status_code=202,
    summary="Start multiple repo ingests (alias of /ingest/batch)",
    responses={
        422: {
            "description": "Validation error (e.g. empty `repo_urls`, missing `application`, or too many URLs).",
        },
    },
)
async def start_batch_ingest(request: Request, body: BatchIngestRequest) -> BatchIngestAccepted:
    """Queue one job per URL; the ingest worker processes repos sequentially."""
    q = request.app.state.ingest_queue
    jobs: list[BatchIngestJobItem] = []
    for url in body.repo_urls:
        job = job_store.create(url)
        await q.put(IngestWorkItem(job.id, url, body.application))
        jobs.append(BatchIngestJobItem(job_id=job.id, repo_url=url, poll_path=f"/jobs/{job.id}"))
    return BatchIngestAccepted(jobs=jobs)


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(job_id: str) -> JobStatusResponse:
    job = job_store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Unknown job_id")
    return JobStatusResponse(
        job_id=job.id,
        status=job.status.value,
        repo_url=job.repo_url,
        result=job.result,
        error=job.error,
    )


@router.delete(
    "/repo",
    response_model=DeleteRepoResponse,
    summary="Delete ingested repo",
    description=(
        "Removes all Neo4j nodes with matching `repo_key` (URL last segment, same as ingest) "
        "and deletes `data/repos/{repo_key}` plus `{repo_key}.zip` if present. "
        "Use POST /repo/delete if your client cannot send a JSON body on DELETE."
    ),
    responses={422: {"description": "Validation error on `repo_url`."}},
)
@router.post(
    "/repo/delete",
    response_model=DeleteRepoResponse,
    summary="Delete ingested repo (POST alias)",
    responses={422: {"description": "Validation error on `repo_url`."}},
)
async def delete_repo(body: DeleteRepoRequest, neo4j: Neo4jDep) -> DeleteRepoResponse:
    out = await asyncio.to_thread(delete_repo_everywhere, neo4j, body.repo_url)
    msg = DELETE_REPO_SUCCESS_MESSAGE
    if out["neo4j_nodes_deleted"] == 0 and not out["had_local_files"]:
        msg = (
            "No Neo4j nodes matched this repo_key and no local clone/zip found "
            "(already removed, or graph used a different ingest mode)."
        )
    return DeleteRepoResponse(
        repo_key=out["repo_key"],
        neo4j_nodes_deleted=out["neo4j_nodes_deleted"],
        had_local_files=out["had_local_files"],
        local_paths_removed=out["local_paths_removed"],
        message=msg,
    )


@router.delete(
    "/application",
    response_model=DeleteApplicationResponse,
    summary="Delete application and its repos",
    description=(
        "For each repo URL listed under this application in `config/applications.json`, "
        "removes Neo4j nodes and local clone/zip (same as DELETE /repo). "
        "Then removes the application entry from the config file. "
        "Use POST /application/delete if your client cannot send a JSON body on DELETE."
    ),
    responses={
        404: {"description": "Unknown `application` id."},
        422: {"description": "Validation error on `application`."},
    },
)
@router.post(
    "/application/delete",
    response_model=DeleteApplicationResponse,
    summary="Delete application and its repos (POST alias)",
    responses={
        404: {"description": "Unknown `application` id."},
        422: {"description": "Validation error on `application`."},
    },
)
async def delete_application(body: DeleteApplicationRequest, neo4j: Neo4jDep) -> DeleteApplicationResponse:
    app_id = body.application
    try:
        urls = await asyncio.to_thread(list_repo_urls_for_application, app_id)
    except UnknownApplicationError:
        raise HTTPException(status_code=404, detail="Unknown application") from None

    repos: list[DeleteApplicationRepoResult] = []
    for url in urls:
        out = await asyncio.to_thread(delete_repo_everywhere, neo4j, url)
        repos.append(
            DeleteApplicationRepoResult(
                repo_url=url,
                repo_key=out["repo_key"],
                neo4j_nodes_deleted=out["neo4j_nodes_deleted"],
                had_local_files=out["had_local_files"],
                local_paths_removed=out["local_paths_removed"],
            )
        )

    try:
        await asyncio.to_thread(remove_application_entry, app_id)
    except UnknownApplicationError:
        raise HTTPException(
            status_code=409,
            detail="Application was removed from config while deleting repos; retry if needed.",
        ) from None

    if urls:
        msg = (
            f"Removed application {app_id!r} and {len(repos)} repo(s) from the graph and local cache (if present)."
        )
    else:
        msg = f"Removed application {app_id!r} from config (no repo_urls were registered)."

    return DeleteApplicationResponse(application=app_id, repos=repos, message=msg)
