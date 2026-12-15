"""Windsail series URL → boat count for event cards.

Only used when a Windsail URL is known for that regatta. Youth Nationals
has none, so it must not grow a Mirror entry chip from Interested.
"""

from __future__ import annotations

import re
import time
from urllib.parse import urlparse
from urllib.request import Request, urlopen

WINDSAIL_BY_REGATTA = {
    "2026-12-13-ldyc-mirror-nationals": "https://windsail.co.za/resultsseries.php?sid=572",
}

_CACHE: dict[str, tuple[float, int]] = {}
_TTL_SEC = 300.0


def windsail_url_for_regatta(regatta_id: str, results_url: str | None = None) -> str:
    rid = str(regatta_id or "").strip()
    candidates = [str(results_url or "").strip(), WINDSAIL_BY_REGATTA.get(rid, "")]
    for url in candidates:
        if is_windsail_url(url):
            return url
    return ""


def is_windsail_url(url: str) -> bool:
    raw = str(url or "").strip().lower()
    if not raw:
        return False
    try:
        host = (urlparse(raw).hostname or "").lower()
    except Exception:
        return False
    return host.endswith("windsail.co.za")


def count_windsail_boats(html: str) -> int:
    text = html or ""
    n = len(re.findall(r"resultsboat\.php\?sn=", text, re.I))
    if n:
        return n
    return len(re.findall(r"<td>\s*Mirror\s*</td>", text, re.I))


def fetch_windsail_html(url: str, timeout: float = 6.0) -> str:
    req = Request(url, headers={"User-Agent": "SailingSA-card/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def windsail_boat_count(url: str, *, now: float | None = None) -> int:
    href = str(url or "").strip()
    if not is_windsail_url(href):
        return 0
    ts = time.time() if now is None else now
    cached = _CACHE.get(href)
    if cached and ts - cached[0] < _TTL_SEC:
        return cached[1]
    try:
        n = count_windsail_boats(fetch_windsail_html(href))
    except Exception:
        n = cached[1] if cached else 0
    if n:
        _CACHE[href] = (ts, n)
    return n


def apply_windsail_count(result: dict, regatta_id: str, results_url: str | None = None) -> dict:
    """Overwrite Mirror (or the only class) with the Windsail boat count when a URL exists."""
    out = dict(result or {})
    url = windsail_url_for_regatta(regatta_id, results_url)
    if not url:
        return out
    n = windsail_boat_count(url)
    if n <= 0:
        return out
    mirror_key = None
    for key, row in out.items():
        name = str((row or {}).get("name") or key or "")
        if "mirror" in name.lower():
            mirror_key = key
            break
    if mirror_key is None and len(out) == 1:
        mirror_key = next(iter(out))
    if mirror_key is None:
        out["mirror"] = {"name": "Mirror", "entries": n, "windsail_url": url}
        return out
    row = dict(out[mirror_key] or {})
    row["entries"] = n
    row["windsail_url"] = url
    if not row.get("name"):
        row["name"] = "Mirror"
    out[mirror_key] = row
    return out
