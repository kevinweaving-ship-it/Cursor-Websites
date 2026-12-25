"""Rewrite roundup issue JSON-LD so story headlines are Thing, not Event.

Roundup pages are NewsArticle. Google flags Event/SportsEvent items in
about/mentions that have no startDate/location. Changing those items to
Thing keeps NewsArticle valid and does not touch visible HTML.

The ssa-gsc injector that originally wrote these tags is not in this repo.
Call rewrite_roundup_html() from that generator when it is pulled in.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

EVENT_TYPES = frozenset(
    {
        "Event",
        "SportsEvent",
        "BusinessEvent",
        "ChildrensEvent",
        "ComedyEvent",
        "CourseInstance",
        "DanceEvent",
        "DeliveryEvent",
        "EducationEvent",
        "ExhibitionEvent",
        "Festival",
        "FoodEvent",
        "Hackathon",
        "LiteraryEvent",
        "MusicEvent",
        "PublicationEvent",
        "SaleEvent",
        "ScreeningEvent",
        "SocialEvent",
        "TheaterEvent",
        "VisualArtsEvent",
    }
)

_LD_SCRIPT_RE = re.compile(
    r'(<script\b[^>]*type=["\']application/ld\+json["\'][^>]*>)(.*?)(</script>)',
    re.I | re.S,
)


def _local_type(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return value.rsplit("/", 1)[-1]


def _is_event_type(value: Any) -> bool:
    if isinstance(value, list):
        return any(_is_event_type(v) for v in value)
    return _local_type(value) in EVENT_TYPES


def _to_thing_type(value: Any) -> Any:
    if isinstance(value, list):
        out = []
        for item in value:
            out.append("Thing" if _is_event_type(item) else item)
        if not any(t == "Thing" for t in out):
            out.append("Thing")
        return out
    return "Thing"


def demote_about_mentions_events(obj: Any, *, in_about: bool = False) -> Any:
    """Change Event-like @type on about/mentions nodes to Thing. Recurse."""
    if isinstance(obj, list):
        return [demote_about_mentions_events(item, in_about=in_about) for item in obj]
    if not isinstance(obj, dict):
        return obj
    out = {}
    for key, value in obj.items():
        child_about = in_about or key in ("about", "mentions")
        out[key] = demote_about_mentions_events(value, in_about=child_about)
    if in_about and _is_event_type(out.get("@type")):
        out["@type"] = _to_thing_type(out.get("@type"))
    return out


def rewrite_roundup_html(html: str) -> str:
    """Replace JSON-LD only. Visible markup is unchanged."""

    def _sub(match: re.Match[str]) -> str:
        raw = match.group(2)
        try:
            data = json.loads(raw)
        except ValueError:
            return match.group(0)
        rewritten = demote_about_mentions_events(data)
        if rewritten == data:
            return match.group(0)
        return match.group(1) + json.dumps(rewritten, ensure_ascii=False, separators=(", ", ": ")) + match.group(3)

    return _LD_SCRIPT_RE.sub(_sub, html)


def rewrite_roundup_issue_tree(root: str | Path) -> dict[str, int]:
    root = Path(root)
    changed = 0
    scanned = 0
    for html_path in sorted(root.glob("*/index.html")):
        scanned += 1
        original = html_path.read_text(encoding="utf-8")
        updated = rewrite_roundup_html(original)
        if updated != original:
            html_path.write_text(updated, encoding="utf-8")
            changed += 1
    return {"scanned": scanned, "changed": changed}
