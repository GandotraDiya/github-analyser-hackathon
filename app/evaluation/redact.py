"""Remove secret-shaped literals from text that may be returned to clients."""

from __future__ import annotations

import re

_ASSIGNED_SECRET = re.compile(
    r"(?i)\b((?:api[_-]?key|secret|token|password|private[_-]?key)\s*[:=]\s*)"
    r"(['\"])([^'\"]{6,})(\2)"
)
_BARE_TOKEN = re.compile(r"\b(?:ghp_|github_pat_|sk-|AIza)[A-Za-z0-9_\-]{8,}\b")


def redact_text(value: str) -> str:
    if not value:
        return value
    redacted = _ASSIGNED_SECRET.sub(r"\1\2<redacted>\4", value)
    return _BARE_TOKEN.sub("<redacted>", redacted)


def contains_secret(value: str) -> bool:
    if not value:
        return False
    return bool(_ASSIGNED_SECRET.search(value) or _BARE_TOKEN.search(value))
