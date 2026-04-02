import os
from pathlib import Path

from dotenv import load_dotenv

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
# Optional: set DOTENV_PATH to an absolute path to load secrets from any folder.
_env_file = os.getenv("DOTENV_PATH")
load_dotenv(_env_file if _env_file else _PROJECT_ROOT / ".env")

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "password")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
def _positive_int_env(key: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(key, str(default))))
    except ValueError:
        return default


LLM_CONCURRENCY = _positive_int_env("LLM_CONCURRENCY", 20)

# Embeddings (BGE-small-en-v1.5 → 384 dims; override if you change model)
EMBEDDING_ENABLED = os.getenv("EMBEDDING_ENABLED", "true").lower() in ("1", "true", "yes")
EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "BAAI/bge-small-en-v1.5")
EMBEDDING_BATCH_SIZE = _positive_int_env("EMBEDDING_BATCH_SIZE", 32)
EMBEDDING_MAX_CHARS = _positive_int_env("EMBEDDING_MAX_CHARS", 2500)
EMBEDDING_DIMENSION = _positive_int_env("EMBEDDING_DIMENSION", 384)
EMBEDDING_KEYWORDS_CAP = _positive_int_env("EMBEDDING_KEYWORDS_CAP", 15)
EMBEDDING_IMPORTS_CAP = _positive_int_env("EMBEDDING_IMPORTS_CAP", 25)
EMBEDDING_EXPORTS_CAP = _positive_int_env("EMBEDDING_EXPORTS_CAP", 40)
EMBEDDING_CALLS_CAP = _positive_int_env("EMBEDDING_CALLS_CAP", 30)

REPO_STORAGE = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "data", "repos")
)
CACHE_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "data", "cache")
)

# Application → repo URL allowlist for retrieval (path relative to project root unless absolute)
APPLICATIONS_CONFIG_PATH = os.getenv("APPLICATIONS_CONFIG_PATH", "config/applications.json")

# Retrieval pipeline
RETRIEVAL_VECTOR_K_FUNCTION = _positive_int_env("RETRIEVAL_VECTOR_K_FUNCTION", 18)
RETRIEVAL_VECTOR_K_FILE = _positive_int_env("RETRIEVAL_VECTOR_K_FILE", 8)
RETRIEVAL_VECTOR_K_CLASS = _positive_int_env("RETRIEVAL_VECTOR_K_CLASS", 8)
RETRIEVAL_PATH_MAX_DEPTH = min(6, _positive_int_env("RETRIEVAL_PATH_MAX_DEPTH", 4))
RETRIEVAL_PATH_ROW_LIMIT = _positive_int_env("RETRIEVAL_PATH_ROW_LIMIT", 22)
RETRIEVAL_REL_CALL_LIMIT = _positive_int_env("RETRIEVAL_REL_CALL_LIMIT", 36)
RETRIEVAL_MAX_CONTEXT_CHARS = _positive_int_env("RETRIEVAL_MAX_CONTEXT_CHARS", 24000)
RETRIEVAL_MAX_CHARS_PER_REPO = _positive_int_env("RETRIEVAL_MAX_CHARS_PER_REPO", 12000)
RETRIEVAL_DESC_SNIPPET_CHARS = _positive_int_env("RETRIEVAL_DESC_SNIPPET_CHARS", 280)
RETRIEVAL_MAX_VECTOR_ROWS_PER_LABEL = _positive_int_env("RETRIEVAL_MAX_VECTOR_ROWS_PER_LABEL", 24)
RETRIEVAL_FALLBACK_FUNCTION_LIMIT = _positive_int_env("RETRIEVAL_FALLBACK_FUNCTION_LIMIT", 80)
