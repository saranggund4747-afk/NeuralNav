from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

BATCH_INGEST_MAX_REPOS = 50


def _normalize_github_http_url(url: str) -> str:
    """Use https for github.com so archive zip downloads behave reliably."""
    u = url.strip().rstrip("/")
    low = u.lower()
    if low.startswith("http://github.com") or low.startswith("http://www.github.com"):
        return "https://" + u.split("://", 1)[1]
    return u


class DeleteRepoRequest(BaseModel):
    """Body for deleting a single ingested repo (no application scope)."""

    repo_url: str = Field(..., min_length=4, description="Same URL style as ingest.")

    @field_validator("repo_url", mode="before")
    @classmethod
    def normalize_repo_url(cls, v: object) -> object:
        if isinstance(v, str):
            return _normalize_github_http_url(v)
        return v


class IngestRequest(BaseModel):
    """GitHub (or similar) repository URL; archive is fetched from main/master zip."""

    repo_url: str = Field(..., min_length=4, description="e.g. https://github.com/org/repo")
    application: str = Field(
        ...,
        min_length=1,
        description=(
            "Application id: after successful ingest, this repo URL is added to "
            "`config/applications.json` under that id (entry created if missing) for scoped queries."
        ),
    )

    @field_validator("repo_url", mode="before")
    @classmethod
    def normalize_repo_url(cls, v: object) -> object:
        if isinstance(v, str):
            return _normalize_github_http_url(v)
        return v

    @field_validator("application", mode="before")
    @classmethod
    def normalize_ingest_application(cls, v: object) -> object:
        if isinstance(v, str):
            s = v.strip()
            return s if s else v
        return v

    @field_validator("application")
    @classmethod
    def application_not_blank(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("application must not be blank")
        return s


class IngestAccepted(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "job_id": "f9abd9bd-51bb-40cc-9f87-1e1fd774d277",
                "status": "accepted",
                "message": (
                    "Ingestion running in the background; poll the URL in `poll_path` "
                    "until status is completed or failed."
                ),
                "poll_path": "/jobs/f9abd9bd-51bb-40cc-9f87-1e1fd774d277",
            }
        }
    )

    job_id: str
    status: str = "accepted"
    message: str = (
        "Ingestion queued (one repo at a time server-wide); poll the URL in `poll_path` until completed or failed."
    )
    poll_path: str = Field(
        ...,
        description="Relative URL for this job (e.g. /jobs/<job_id>). Prefix with your API base URL.",
    )


class BatchIngestRequest(BaseModel):
    """One or more repository URLs; each gets its own job, processed sequentially by the ingest worker."""

    repo_urls: list[str] = Field(
        ...,
        min_length=1,
        max_length=BATCH_INGEST_MAX_REPOS,
        description="Unique URLs after normalization; duplicates are dropped.",
    )
    application: str = Field(
        ...,
        min_length=1,
        description=(
            "Application id: after each successful ingest, each repo URL is registered "
            "under this id (same as single ingest)."
        ),
    )

    @field_validator("repo_urls", mode="before")
    @classmethod
    def normalize_repo_urls(cls, v: object) -> object:
        if not isinstance(v, list):
            return v
        seen: set[str] = set()
        out: list[str] = []
        for item in v:
            if not isinstance(item, str):
                continue
            u = _normalize_github_http_url(item)
            if len(u) < 4:
                continue
            if u not in seen:
                seen.add(u)
                out.append(u)
        return out

    @field_validator("application", mode="before")
    @classmethod
    def normalize_batch_application(cls, v: object) -> object:
        if isinstance(v, str):
            s = v.strip()
            return s if s else v
        return v

    @field_validator("application")
    @classmethod
    def batch_application_not_blank(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("application must not be blank")
        return s


class BatchIngestJobItem(BaseModel):
    job_id: str
    repo_url: str
    poll_path: str


class BatchIngestAccepted(BaseModel):
    status: str = "accepted"
    jobs: list[BatchIngestJobItem]
    message: str = (
        "Jobs are queued; the server processes one repo at a time. Poll each `poll_path` until completed or failed."
    )


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    repo_url: str
    result: dict | None = None
    error: str | None = None


class ChatHistoryMessage(BaseModel):
    """One turn in the conversational memory window (user or assistant only)."""

    model_config = ConfigDict(extra="ignore")

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=50000)

    @field_validator("content", mode="after")
    @classmethod
    def strip_content(cls, v: str) -> str:
        return v.strip()


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=8000)
    history: list[ChatHistoryMessage] | None = Field(
        default=None,
        description="Prior messages (user/assistant); only the last 4 are kept.",
    )
    application: str | None = Field(
        None,
        description="Application id from config/applications.json (allowlisted repo URLs). Mutually exclusive with repo_url.",
    )
    repo_url: str | None = Field(
        None,
        description="Single-repo scope (same URL style as ingest). Mutually exclusive with application.",
    )

    @field_validator("application", mode="before")
    @classmethod
    def normalize_application(cls, v: object) -> object:
        if v is None:
            return None
        if isinstance(v, str):
            s = v.strip()
            return s if s else None
        return v

    @field_validator("repo_url", mode="before")
    @classmethod
    def normalize_query_repo_url(cls, v: object) -> object:
        if isinstance(v, str):
            s = v.strip()
            if not s:
                return None
            return _normalize_github_http_url(s)
        return v

    @field_validator("history", mode="after")
    @classmethod
    def cap_history_length(cls, v: list[ChatHistoryMessage] | None) -> list[ChatHistoryMessage] | None:
        if not v:
            return None
        return v[-4:]

    @model_validator(mode="after")
    def exactly_one_scope(self) -> "QueryRequest":
        has_app = self.application is not None
        has_repo = self.repo_url is not None
        if has_app == has_repo:
            raise ValueError("Provide exactly one of `application` or `repo_url`.")
        return self


class QueryResponse(BaseModel):
    answer: str
    context_functions_shown: int
    indexed_functions_in_scope: int
    intent: str | None = None
    intent_detail: dict | None = None
    application: str | None = None
    repo_keys: list[str] | None = None


DELETE_REPO_SUCCESS_MESSAGE = "Repo removed from graph and local cache (if present)."


class DeleteRepoResponse(BaseModel):
    repo_key: str
    neo4j_nodes_deleted: int
    had_local_files: bool
    local_paths_removed: list[str] = Field(default_factory=list)
    message: str = DELETE_REPO_SUCCESS_MESSAGE


class DeleteApplicationRequest(BaseModel):
    """Remove an application from `config/applications.json` and delete all its repos from Neo4j and disk."""

    application: str = Field(..., min_length=1, description="Application id as in applications.json.")

    @field_validator("application", mode="before")
    @classmethod
    def normalize_application_id(cls, v: object) -> object:
        if isinstance(v, str):
            s = v.strip()
            return s if s else v
        return v

    @field_validator("application")
    @classmethod
    def application_id_not_blank(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("application must not be blank")
        return s


class DeleteApplicationRepoResult(BaseModel):
    repo_url: str
    repo_key: str
    neo4j_nodes_deleted: int
    had_local_files: bool
    local_paths_removed: list[str] = Field(default_factory=list)


class DeleteApplicationResponse(BaseModel):
    application: str
    repos: list[DeleteApplicationRepoResult] = Field(default_factory=list)
    message: str


class ApplicationSummary(BaseModel):
    """Workspace / application row from `config/applications.json`."""

    id: str
    name: str


class ApplicationsListResponse(BaseModel):
    applications: list[ApplicationSummary]


class ApplicationRepoRow(BaseModel):
    """Registered repo URL plus coarse ingest state from Neo4j."""

    url: str
    status: str = Field(
        ...,
        description="completed = indexed in Neo4j; registered = listed in config only.",
    )


class ApplicationReposResponse(BaseModel):
    repos: list[ApplicationRepoRow]
