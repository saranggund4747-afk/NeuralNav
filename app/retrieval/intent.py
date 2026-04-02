"""Keyword-based intent classification for retrieval routing."""

from __future__ import annotations

import re
from typing import Any

from app.retrieval.intent_config import INTENT_KEYWORDS


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


def _keyword_matches(query_norm: str, keyword: str) -> bool:
    kw = keyword.strip().lower()
    if not kw:
        return False
    if " " in kw or "-" in kw:
        return kw in query_norm
    return re.search(rf"\b{re.escape(kw)}\b", query_norm) is not None


def classify_intent(query: str) -> dict[str, Any]:
    """
    Classify user query into one intent using keyword overlap.
    When multiple intents match, the one with the lowest priority number wins.
    """
    query_norm = _normalize(query)
    if not query_norm:
        return {
            "intent": "GENERAL",
            "priority": INTENT_KEYWORDS["GENERAL"]["priority"],
            "matched_keywords": [],
            "all_matches": [],
        }

    all_matches: list[dict[str, Any]] = []

    for intent_name, spec in INTENT_KEYWORDS.items():
        priority = spec["priority"]
        hits = [k for k in spec["keywords"] if _keyword_matches(query_norm, k)]
        if hits:
            all_matches.append(
                {
                    "intent": intent_name,
                    "priority": priority,
                    "matched_keywords": hits,
                }
            )

    if not all_matches:
        return {
            "intent": "GENERAL",
            "priority": INTENT_KEYWORDS["GENERAL"]["priority"],
            "matched_keywords": [],
            "all_matches": [],
            "note": "no_keyword_match_default",
        }

    best = min(all_matches, key=lambda m: m["priority"])
    return {
        "intent": best["intent"],
        "priority": best["priority"],
        "matched_keywords": best["matched_keywords"],
        "all_matches": all_matches,
    }
