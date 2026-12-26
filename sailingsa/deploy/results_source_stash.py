"""Phase-2 stash: keep source bytes + URLs for sheets that are not 100% parseable."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Africa/Johannesburg")
_LIVE_DATA = Path("/var/www/sailingsa/sailingsa/deploy/data")
DATA_DIR = _LIVE_DATA if _LIVE_DATA.parent.exists() else Path(__file__).resolve().parent / "data"
PHASE2_DIR = DATA_DIR / "phase2_sources"
PHASE2_QUEUE = DATA_DIR / "phase2_queue.json"


def _load_queue() -> list[dict]:
    if not PHASE2_QUEUE.exists():
        return []
    try:
        data = json.loads(PHASE2_QUEUE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def save_source(
    url: str,
    reason: str,
    issues: list[str] | None = None,
    data: bytes | None = None,
    label: str = "",
    meta: dict | None = None,
    extra: dict | None = None,
) -> dict:
    """Write the source document (when we have bytes) and append/replace the URL in the phase-2 queue."""
    PHASE2_DIR.mkdir(parents=True, exist_ok=True)
    PHASE2_QUEUE.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "url": url,
        "label": label,
        "reason": reason,
        "issues": list(issues or []),
        "saved_at": datetime.now(TZ).isoformat(),
        "year": (meta or {}).get("year"),
        "as_at": (meta or {}).get("as_at"),
        "source_path": None,
        "sha256": None,
    }
    if extra:
        rec.update(extra)
    if data:
        suffix = Path(urlparse(url).path).suffix.lower()
        if suffix not in (".htm", ".html", ".pdf", ".csv", ".txt", ".xlsx", ".xls"):
            suffix = ".bin"
        digest = hashlib.sha256(data).hexdigest()
        path = PHASE2_DIR / f"{digest[:16]}{suffix}"
        path.write_bytes(data)
        rec["source_path"] = str(path)
        rec["sha256"] = digest
        rec["bytes"] = len(data)
    queue = [q for q in _load_queue() if q.get("url") != url]
    queue.append(rec)
    PHASE2_QUEUE.write_text(json.dumps(queue, indent=2, default=str) + "\n", encoding="utf-8")
    print("PHASE2", reason, url, rec["issues"][:8], flush=True)
    return rec
