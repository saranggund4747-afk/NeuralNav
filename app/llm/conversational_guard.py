"""Detect greetings / small talk so we skip retrieval and avoid bogus RAG answers."""

from __future__ import annotations

import re

# Appended by the client when a repo is selected (markdown italic + backticks).
_REPO_TAIL = re.compile(r"\s*_\s*\(repo:\s*`[^`]+`\)\s*_\s*$", re.IGNORECASE)

# If present, the user is likely asking a real codebase question.
_CODE_OR_SCOPE_HINT = re.compile(
    r"[`/\\]|\.(?:py|js|ts|tsx|jsx|java|go|rs|rb|php|cs|kt|swift)\b|"
    r"\b(?:def|class|import|from|function|const|let|var|namespace|package|struct|enum|trait)\b|"
    r"::|->\s*\w|#\s*include|\[repo:",
    re.IGNORECASE,
)

_GREETING_HEAD = r"(?:hi|hello|hey|yo|hiya|howdy|sup)(?:\s+there|\s+you)?"
_TIME_GREET = r"good\s+(?:morning|afternoon|evening|night|day)"

_CHITCHAT = re.compile(
    rf"""
    ^[\s,!?.]*(
      {_GREETING_HEAD}\s*,?\s*{_TIME_GREET}
      |{_TIME_GREET}
      |{_GREETING_HEAD}
      |thank\s+you|thanks?|thx\b
      |bye|goodbye|see\s+you|cya\b
      |how\s+are\s+you|how\s*'?\s*re\s+you
      |what\s*'?\s*s\s+up
    )[\s,!?.]*$
    """,
    re.IGNORECASE | re.VERBOSE,
)

CHITCHAT_REPLY_MARKDOWN = """**Hi — I’m NeuralNav.**

I answer questions about your **indexed codebase** (files, functions, how things connect). Your message didn’t include a concrete question I can ground in the graph.

**Ask something specific**, for example:
* Where is `authentication` handled?
* What calls `fetchUser`?
* Summarize what’s in `src/api/`.

Once you ask, I’ll use retrieval over your workspace to respond."""


def strip_repo_hint_for_guard(question: str) -> str:
    s = (question or "").strip()
    return _REPO_TAIL.sub("", s).strip()


def is_conversational_non_code_query(question: str) -> bool:
    """
    True for short greetings / thanks / bye — not real codebase questions.
    Avoids running vector search on noise (which pulls unrelated chunks).
    """
    core = strip_repo_hint_for_guard(question)
    core = " ".join(core.split())
    if not core:
        return False
    if len(core) > 220:
        return False
    if _CODE_OR_SCOPE_HINT.search(core):
        return False
    return bool(_CHITCHAT.match(core))
