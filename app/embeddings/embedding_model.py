"""Local sentence-transformers wrapper for ingest-time embeddings."""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING

from app.config import EMBEDDING_BATCH_SIZE, EMBEDDING_MODEL_NAME

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer


@lru_cache(maxsize=1)
def _model() -> "SentenceTransformer":
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDING_MODEL_NAME)


def embedding_dimension() -> int:
    return int(_model().get_sentence_embedding_dimension())


def encode_texts(texts: list[str], *, normalize: bool = True) -> list[list[float]]:
    """
    Batch-encode non-empty strings; caller must align results with inputs
    (use placeholders for skipped empties) or only pass non-empty texts.
    """
    if not texts:
        return []
    model = _model()
    out = model.encode(
        texts,
        batch_size=EMBEDDING_BATCH_SIZE,
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=normalize,
    )
    return [row.astype(float).tolist() for row in out]
