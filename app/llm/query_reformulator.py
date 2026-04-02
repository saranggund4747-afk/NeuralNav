"""Rewrite follow-up questions into standalone vector-search queries (pronoun resolution)."""

from __future__ import annotations

from app.config import OPENAI_MODEL
from app.llm.llm_client import chat_completion, sanitize_chat_history

REFORMULATOR_SYSTEM = """You are a Codebase Query Reformulator. Given the chat history, rewrite the latest user question into a standalone, highly specific search query for a Vector Database. Resolve any pronouns (it, this file) to their actual names. Do not answer the question. ONLY output the rewritten query."""

# Keep reformulation short to limit tokens; if the model returns garbage, we fall back.
_MAX_REFORMULATED_LEN = 4000


def reformulate_query(user_query: str, history: list[dict[str, str]] | None) -> str:
    """
    If history is empty, return ``user_query`` unchanged.
    Otherwise call a low-temperature LLM to produce a standalone search string for Neo4j / embeddings.
    """
    q = (user_query or "").strip()
    if not q:
        return q

    hist = sanitize_chat_history(history)
    if not hist:
        return q

    transcript = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in hist)
    user_block = (
        f"{transcript}\n\n"
        f"Latest question to rewrite as a standalone vector-search query (output nothing else):\n{q}"
    )

    try:
        out = chat_completion(
            REFORMULATOR_SYSTEM,
            user_block,
            model=OPENAI_MODEL,
            temperature=0.1,
            history=None,
        )
    except Exception:
        return q

    cleaned = (out or "").strip()
    if not cleaned or len(cleaned) > _MAX_REFORMULATED_LEN:
        return q
    return cleaned
