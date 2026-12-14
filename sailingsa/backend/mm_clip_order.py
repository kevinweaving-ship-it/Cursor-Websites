"""Public MM-clip order. Mirror Nationals is newest-first, never pin-first."""

from __future__ import annotations

MIRROR_NATS_RID = "2026-12-13-ldyc-mirror-nationals"


def sort_public_videos(videos: list, rid: str = "") -> list:
    items = list(videos or [])

    def started(v) -> str:
        return str((v or {}).get("started_at") or "")

    if str(rid) == MIRROR_NATS_RID:
        items.sort(key=started, reverse=True)
        return items

    def is_pin(v) -> bool:
        return bool((v or {}).get("pinned") or (v or {}).get("id") == "midmar-cup-1")

    pin = [v for v in items if is_pin(v)]
    rest = [v for v in items if not is_pin(v)]
    rest.sort(key=started, reverse=True)
    return pin + rest
