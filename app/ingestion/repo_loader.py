import os
import shutil
import zipfile

import requests

from app.config import REPO_STORAGE


def _flatten_github_archive_root(extract_path: str) -> None:
    """
    GitHub archives use a single top-level folder `{repo}-{ref}` (e.g. foo-main).
    Hoist its contents to `extract_path` so paths are `src/...` not `foo-main/src/...`.
    """
    try:
        entries = [
            e
            for e in os.listdir(extract_path)
            if not e.startswith(".") and e not in ("__MACOSX",)
        ]
    except OSError:
        return
    dirs = [
        e
        for e in entries
        if os.path.isdir(os.path.join(extract_path, e))
    ]
    files = [
        e
        for e in entries
        if os.path.isfile(os.path.join(extract_path, e))
    ]
    if len(dirs) != 1 or files:
        return
    inner = os.path.join(extract_path, dirs[0])
    for name in os.listdir(inner):
        src = os.path.join(inner, name)
        dst = os.path.join(extract_path, name)
        if os.path.lexists(dst):
            if os.path.isdir(dst) and not os.path.islink(dst):
                shutil.rmtree(dst)
            else:
                os.remove(dst)
        shutil.move(src, dst)
    shutil.rmtree(inner, ignore_errors=True)


def get_zip_urls(repo_url: str) -> list[str]:
    return [
        repo_url + "/archive/refs/heads/main.zip",
        repo_url + "/archive/refs/heads/master.zip",
    ]


def download_repo(repo_url: str, save_dir: str | None = None) -> str:
    save_dir = save_dir or REPO_STORAGE
    os.makedirs(save_dir, exist_ok=True)

    repo_name = repo_url.rstrip("/").split("/")[-1]
    zip_path = os.path.join(save_dir, f"{repo_name}.zip")
    zip_urls = get_zip_urls(repo_url)

    for zip_url in zip_urls:
        try:
            print(f"Trying {zip_url}")
            response = requests.get(zip_url, timeout=120)
            if response.status_code != 200:
                continue
            with open(zip_path, "wb") as f:
                f.write(response.content)
            extract_path = os.path.join(save_dir, repo_name)
            if os.path.isdir(extract_path):
                shutil.rmtree(extract_path)
            os.makedirs(extract_path, exist_ok=True)
            with zipfile.ZipFile(zip_path, "r") as zip_ref:
                zip_ref.extractall(extract_path)
            _flatten_github_archive_root(extract_path)
            print(f"Extracted to {extract_path}")
            return extract_path
        except Exception:
            continue

    raise RuntimeError(f"Failed to download repo: {repo_url}")


def get_repo_structure(repo_path: str):
    files = []
    folders = []

    for root, dirs, filenames in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in ["venv", "__pycache__", ".git"]]

        rel_path = os.path.relpath(root, repo_path)
        if rel_path == ".":
            rel_path = ""

        folders.append({
            "name": os.path.basename(root) if rel_path else os.path.basename(repo_path),
            "path": rel_path,
            "parent": os.path.dirname(rel_path) if rel_path else None,
        })

        for file in filenames:
            if file.endswith(".py"):
                files.append({
                    "name": file,
                    "path": os.path.join(rel_path, file) if rel_path else file,
                })

    return files, folders
