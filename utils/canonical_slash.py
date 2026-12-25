"""Permanent 301 for trailing-slash variants of no-slash canonical URLs.

FastAPI/Starlette redirect_slashes uses 307. Google should see 301 for
/events/ and /club/hmyc/. Directories that canonically end in a slash
(/sailing-roundup/, /sailing-roundup/issues/<date>/, /marketplace/,
/guides/, /guides/<slug>/)
must not be stripped.
"""
from __future__ import annotations

import re

_GUIDE_DIR_RE = re.compile(r"^/guides/[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*/$")


def no_slash_canonical_redirect_path(path: str) -> str | None:
    """Return the no-slash canonical path, or None if this URL should be left alone."""
    raw = (path or "").split("?", 1)[0]
    if len(raw) < 2 or raw == "/" or not raw.endswith("/"):
        return None
    if raw.startswith("/sailing-roundup/"):
        return None
    if raw.startswith("/marketplace/"):
        return None
    if raw == "/guides/" or raw.startswith("/guides/"):
        return None
    if _GUIDE_DIR_RE.fullmatch(raw):
        return None
    stripped = raw.rstrip("/")
    return stripped or None
