import json
import logging
import threading
import uuid
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_JOB_STORE_PATH = _PROJECT_ROOT / "data" / "job_store.json"
_RESTART_MSG = "Interrupted: API restarted before this job finished (re-run ingest if needed)."


class JobStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


@dataclass
class Job:
    id: str
    status: JobStatus
    repo_url: str
    result: dict[str, Any] | None = None
    error: str | None = None


def _job_to_dict(j: Job) -> dict[str, Any]:
    return {
        "id": j.id,
        "status": j.status.value,
        "repo_url": j.repo_url,
        "result": j.result,
        "error": j.error,
    }


def _dict_to_job(d: dict[str, Any]) -> Job:
    return Job(
        id=d["id"],
        status=JobStatus(d["status"]),
        repo_url=d["repo_url"],
        result=dict(d["result"]) if d.get("result") else None,
        error=d.get("error"),
    )


class JobStore:
    """Thread-safe jobs with JSON persistence under data/job_store.json (survives API restarts)."""

    def __init__(self, persist_path: Path | None = None) -> None:
        self._path = persist_path or _JOB_STORE_PATH
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._load()

    def _load(self) -> None:
        path = self._path
        if not path.is_file():
            return
        try:
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw)
            items = data.get("jobs") if isinstance(data, dict) else None
            if not isinstance(items, list):
                return
            loaded: dict[str, Job] = {}
            for row in items:
                if not isinstance(row, dict) or "id" not in row:
                    continue
                try:
                    j = _dict_to_job(row)
                except (KeyError, ValueError):
                    continue
                if j.status in (JobStatus.pending, JobStatus.running):
                    j = Job(
                        id=j.id,
                        status=JobStatus.failed,
                        repo_url=j.repo_url,
                        result=None,
                        error=_RESTART_MSG,
                    )
                loaded[j.id] = j
            with self._lock:
                self._jobs = loaded
            logger.info("Loaded %s job(s) from %s", len(loaded), path)
        except (OSError, json.JSONDecodeError) as e:
            logger.warning("Could not load job store from %s: %s", path, e)

    def _save_unlocked(self) -> None:
        path = self._path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"jobs": [_job_to_dict(j) for j in self._jobs.values()]}
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            tmp.replace(path)
        except OSError as e:
            logger.warning("Could not persist job store to %s: %s", path, e)

    def _save(self) -> None:
        with self._lock:
            self._save_unlocked()

    def create(self, repo_url: str) -> Job:
        jid = str(uuid.uuid4())
        job = Job(id=jid, status=JobStatus.pending, repo_url=repo_url)
        with self._lock:
            self._jobs[jid] = job
            self._save_unlocked()
        return job

    def mark_running(self, jid: str) -> None:
        with self._lock:
            j = self._jobs.get(jid)
            if j:
                j.status = JobStatus.running
                self._save_unlocked()

    def mark_completed(self, jid: str, result: dict[str, Any]) -> None:
        with self._lock:
            j = self._jobs.get(jid)
            if j:
                j.status = JobStatus.completed
                j.result = result
                self._save_unlocked()

    def mark_failed(self, jid: str, message: str) -> None:
        with self._lock:
            j = self._jobs.get(jid)
            if j:
                j.status = JobStatus.failed
                j.error = message
                self._save_unlocked()

    def get(self, jid: str) -> Job | None:
        with self._lock:
            j = self._jobs.get(jid)
            if j is None:
                return None
            return Job(
                id=j.id,
                status=j.status,
                repo_url=j.repo_url,
                result=dict(j.result) if j.result else None,
                error=j.error,
            )


job_store = JobStore()
