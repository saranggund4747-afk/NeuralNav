"""Read-only application and repo registry endpoints (config + Neo4j index state)."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException

from app.api.deps import Neo4jDep
from app.api.schemas import (
    ApplicationRepoRow,
    ApplicationReposResponse,
    ApplicationSummary,
    ApplicationsListResponse,
    _normalize_github_http_url,
)
from app.applications.registry import (
    UnknownApplicationError,
    list_repo_urls_for_application,
    load_applications_config,
    repo_key_from_url,
)

router = APIRouter(tags=["applications"])


def _indexed_repo_sets(urls: list[str], neo4j) -> tuple[set[str], set[str]]:
    """Return (repo_keys_present, normalized_source_urls_present) for Repository nodes."""
    if not urls or neo4j is None:
        return set(), set()
    keys: list[str] = []
    norm_urls: list[str] = []
    for u in urls:
        nu = _normalize_github_http_url(u)
        norm_urls.append(nu)
        keys.append(repo_key_from_url(nu))
    rows = neo4j.records(
        """
        MATCH (r:Repository)
        WHERE r.repo_key IN $keys OR coalesce(r.source_url, '') IN $urls
        RETURN coalesce(r.repo_key, '') AS repo_key,
               coalesce(r.source_url, '') AS source_url
        """,
        {"keys": list(dict.fromkeys(keys)), "urls": list(dict.fromkeys(norm_urls))},
    )
    key_hit: set[str] = set()
    url_hit: set[str] = set()
    for row in rows:
        rk = (row.get("repo_key") or "").strip()
        su = (row.get("source_url") or "").strip()
        if rk:
            key_hit.add(rk)
        if su:
            url_hit.add(_normalize_github_http_url(su))
    return key_hit, url_hit


@router.get(
    "/applications",
    response_model=ApplicationsListResponse,
    summary="List configured applications / workspaces",
)
def list_applications() -> ApplicationsListResponse:
    cfg = load_applications_config()
    out: list[ApplicationSummary] = []
    for app_id in sorted(cfg.keys()):
        entry = cfg.get(app_id)
        if not isinstance(entry, dict):
            continue
        raw_name = entry.get("name")
        name = raw_name.strip() if isinstance(raw_name, str) and raw_name.strip() else app_id
        out.append(ApplicationSummary(id=app_id, name=name))
    return ApplicationsListResponse(applications=out)


@router.get(
    "/applications/{application_id}/repos",
    response_model=ApplicationReposResponse,
    summary="List repositories registered for an application (with Neo4j ingest status)",
    responses={404: {"description": "Unknown `application_id`."}},
)
async def list_application_repos(application_id: str, neo4j: Neo4jDep) -> ApplicationReposResponse:
    aid = (application_id or "").strip()
    if not aid:
        raise HTTPException(status_code=422, detail="application_id required")
    try:
        urls = await asyncio.to_thread(list_repo_urls_for_application, aid)
    except UnknownApplicationError:
        raise HTTPException(status_code=404, detail="Unknown application") from None

    try:
        key_hit, url_hit = await asyncio.to_thread(_indexed_repo_sets, urls, neo4j)
    except Exception:
        key_hit, url_hit = set(), set()

    repos: list[ApplicationRepoRow] = []
    for u in urls:
        nu = _normalize_github_http_url(u)
        k = repo_key_from_url(nu)
        if k in key_hit or nu in url_hit:
            status = "completed"
        else:
            status = "registered"
        repos.append(ApplicationRepoRow(url=nu, status=status))

    return ApplicationReposResponse(repos=repos)
