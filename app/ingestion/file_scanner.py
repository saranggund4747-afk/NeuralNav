import os

IGNORE_DIRS = frozenset({"venv", "__pycache__", ".git", ".venv", "node_modules"})


def get_python_files(repo_path: str) -> list[str]:
    out: list[str] = []
    for root, dirs, filenames in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for name in filenames:
            if name.endswith(".py"):
                out.append(os.path.join(root, name))
    return out
