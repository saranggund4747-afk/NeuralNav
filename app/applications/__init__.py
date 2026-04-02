"""Application-scoped allowlists of repo URLs for retrieval."""

from app.applications.registry import (
    UnknownApplicationError,
    list_repo_urls_for_application,
    load_applications_config,
    register_repo_for_application,
    remove_application_entry,
    resolve_query_repo_keys,
)

__all__ = [
    "UnknownApplicationError",
    "list_repo_urls_for_application",
    "load_applications_config",
    "register_repo_for_application",
    "remove_application_entry",
    "resolve_query_repo_keys",
]
