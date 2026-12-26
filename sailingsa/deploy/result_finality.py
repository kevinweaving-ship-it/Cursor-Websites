"""Source-agnostic published result finality; never substitutes for score validation."""
from datetime import date, datetime
from zoneinfo import ZoneInfo
import re


def source_result_label(text):
    """Return a literal source label separately from effective status."""
    plain = re.sub(r"<[^>]*>", " ", text or "")
    plain = re.sub(r"\s+", " ", plain)
    if re.search(r"\b(?:results?\s+(?:are\s+)?provision(?:al|l)|provision(?:al|l)\s+results?)\b", plain, re.I):
        return "Provisional"
    if re.search(r"\b(?:results?\s+(?:are\s+)?final|final\s+results?)\b", plain, re.I):
        return "Final"
    return None


def resolve_result_finality(source_label, event_end, *, latest_source_verified=False,
                            completed_scope_verified=False, known_incomplete=False,
                            completion_evidence="", today=None):
    """Only promote a completed, verified full/latest source; keep source label."""
    now = today or datetime.now(ZoneInfo("Africa/Johannesburg")).date()
    if isinstance(event_end, str):
        try:
            event_end = date.fromisoformat(event_end[:10])
        except ValueError:
            event_end = None
    if isinstance(event_end, datetime):
        event_end = event_end.date()
    ended = isinstance(event_end, date) and event_end < now
    original = source_label if source_label in ("Final", "Provisional") else None
    if known_incomplete:
        return {"source_label": original, "effective_status": "Provisional",
                "reason": "known incomplete or superseded source; do not promote",
                "promoted": False}
    if original == "Final":
        return {"source_label": original, "effective_status": "Final",
                "reason": "source explicitly labelled Final; existing validation gates still apply",
                "promoted": False}
    if (ended and latest_source_verified is True and completed_scope_verified is True
            and isinstance(completion_evidence, str) and completion_evidence.strip()):
        return {"source_label": original, "effective_status": "Final",
                "reason": completion_evidence.strip(), "promoted": True}
    return {"source_label": original, "effective_status": original,
            "reason": "preserve source status until the latest full completed scope is verified",
            "promoted": False}
