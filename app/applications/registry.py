"""Load `application` id → allowed GitHub URLs; derive `repo_key` list for Cypher."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from app.config import APPLICATIONS_CONFIG_PATH, _PROJECT_ROOT

_registry_file_lock = threading.Lock()


def _normalize_github_http_url(url: str) -> str:
    u = url.strip().rstrip("/")
    low = u.lower()
    if low.startswith("http://github.com") or low.startswith("http://www.github.com"):
        return "https://" + u.split("://", 1)[1]
    return u


class UnknownApplicationError(KeyError):
    """Raised when `application` id is not in the registry file."""


def repo_key_from_url(url: str) -> str:
    return url.rstrip("/").split("/")[-1]


def _config_path() -> Path:
    p = Path(APPLICATIONS_CONFIG_PATH)
    if p.is_absolute():
        return p
    return _PROJECT_ROOT / p


def load_applications_config() -> dict[str, dict]:
    path = _config_path()
    if not path.is_file():
        return {}
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    if not isinstance(raw, dict):
        return {}
    return raw


def resolve_application_repo_urls(application_id: str) -> list[str]:
    cfg = load_applications_config()
    app_id = (application_id or "").strip()
    if not app_id or app_id not in cfg:
        raise UnknownApplicationError(application_id)
    entry = cfg[app_id]
    if not isinstance(entry, dict):
        raise UnknownApplicationError(application_id)
    urls = entry.get("repo_urls") or []
    if not isinstance(urls, list) or not urls:
        raise ValueError(f"Application '{app_id}' has no repo_urls")
    out: list[str] = []
    for u in urls:
        if isinstance(u, str) and u.strip():
            out.append(_normalize_github_http_url(u.strip()))
    if not out:
        raise ValueError(f"Application '{app_id}' has no valid repo_urls")
    return out


def urls_to_unique_repo_keys(urls: list[str]) -> list[str]:
    keys: list[str] = []
    seen: set[str] = set()
    for u in urls:
        k = repo_key_from_url(u)
        if k not in seen:
            seen.add(k)
            keys.append(k)
    return keys


def list_repo_urls_for_application(application_id: str) -> list[str]:
    """
    Return normalized, deduplicated repo URLs registered for `application_id`.
    Raises UnknownApplicationError if the application is not in config.
    """
    cfg = load_applications_config()
    app_id = (application_id or "").strip()
    if not app_id or app_id not in cfg:
        raise UnknownApplicationError(application_id)
    entry = cfg[app_id]
    if not isinstance(entry, dict):
        raise UnknownApplicationError(application_id)
    raw = entry.get("repo_urls")
    if not isinstance(raw, list):
        return []
    seen: set[str] = set()
    ordered: list[str] = []
    for u in raw:
        if isinstance(u, str) and u.strip():
            nu = _normalize_github_http_url(u.strip())
            if nu not in seen:
                seen.add(nu)
                ordered.append(nu)
    return ordered


def remove_application_entry(application_id: str) -> None:
    """Remove `application_id` from applications.json. Thread-safe. Raises UnknownApplicationError if missing."""
    app_id = (application_id or "").strip()
    if not app_id:
        raise UnknownApplicationError(application_id)
    path = _config_path()
    with _registry_file_lock:
        cfg = load_applications_config()
        if app_id not in cfg:
            raise UnknownApplicationError(application_id)
        del cfg[app_id]
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
            f.write("\n")


def register_repo_for_application(application_id: str, repo_url: str) -> None:
    """
    Append normalized `repo_url` to `application_id`'s `repo_urls` in applications.json.
    Creates the application entry if missing. Idempotent per URL. Thread-safe.
    Called after a successful ingest when the client passed `application`.
    """
    app_id = (application_id or "").strip()
    if not app_id:
        return
    norm_url = _normalize_github_http_url(repo_url)
    path = _config_path()
    with _registry_file_lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        cfg = load_applications_config()
        if app_id not in cfg or not isinstance(cfg.get(app_id), dict):
            cfg[app_id] = {"repo_urls": []}
        entry = cfg[app_id]
        raw_urls = entry.get("repo_urls")
        if not isinstance(raw_urls, list):
            raw_urls = []
        seen: set[str] = set()
        ordered: list[str] = []
        for u in raw_urls:
            if isinstance(u, str) and u.strip():
                nu = _normalize_github_http_url(u.strip())
                if nu not in seen:
                    seen.add(nu)
                    ordered.append(nu)
        if norm_url not in seen:
            ordered.append(norm_url)
        entry["repo_urls"] = ordered
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
            f.write("\n")


def resolve_query_repo_keys(*, application: str | None, repo_url: str | None) -> tuple[list[str], str | None]:
    """
    Returns (repo_keys, application_id or None).
    Caller must enforce exactly one of application / repo_url.
    """
    if application is not None and str(application).strip():
        app_id = str(application).strip()
        urls = resolve_application_repo_urls(app_id)
        return urls_to_unique_repo_keys(urls), app_id
    if repo_url:
        return [repo_key_from_url(repo_url)], None
    raise ValueError("Provide application or repo_url")
