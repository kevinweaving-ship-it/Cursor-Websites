"""Traffic Roundup-opens card date: never a future Monday, Live Event uses updated_at."""
from __future__ import annotations

import json
from pathlib import Path


def card_display_date(folder_date: str, issues_root: Path, today_iso: str) -> str:
    """Label the traffic card with the edition's current day, not a future folder name.

    Weekly issues live in Monday folders (2026-12-14) even when they open on Sunday.
    A Live Event Special also keeps that URL and stamps updated_at as results land.
    """
    display = str(folder_date or "")[:10]
    try:
        data = json.loads((Path(issues_root) / folder_date / "issue.json").read_text(encoding="utf-8"))
        updated = str(data.get("updated_at") or "")[:10]
        title = str(data.get("title") or "").strip().lower()
        label = str(data.get("edition_label") or "").strip().lower()
        series = str(data.get("series") or "").strip().lower()
        if (
            title == "live event"
            or label == "special"
            or series == "live event"
        ) and len(updated) == 10:
            display = updated
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        pass
    if len(display) == 10 and today_iso and display > today_iso:
        display = today_iso
    return display
