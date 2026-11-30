"""GSC 'Why pages aren't indexed' — snapshot + live family probes.

Official Search Console API has no Page Indexing report (no cohort
totals, example lists, or Validate Fix). Do not click Validate Fix.

The visible counts are the sc-domain:sailingsa.co.za snapshot Kevin pasted
2026-11-27 (GSC last update 27/11/2026). Rows 11–14 were not in that paste;
those four keep the 2026-11-16 counts. They are excluded/junk + selection,
not thousands of good pages waiting. Live probes check that the URL
families behind each reason still behave as we intend.

Do not click Validate Fix.
"""

from __future__ import annotations

import json
import re
import ssl
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from .config import SITE

SAST = ZoneInfo("Africa/Johannesburg")
UA = "SailingSA-GSC-Daily/1.0"
CTX = ssl.create_default_context()

SNAPSHOT_DATE = "2026-11-27"
GSC_PAGES = (
    "https://search.google.com/search-console/index"
    "?resource_id=sc-domain%3Asailingsa.co.za"
)

# Website-source rows can shrink as Google recrawls. Google-systems rows
# are selection. action=keep means the live response is correct.
SNAPSHOT = [
    {
        "key": "page_with_redirect",
        "label": "Page with redirect",
        "source": "website",
        "pages": 3821,
        "action": "keep",
        "meaning": (
            "Old aliases we 301: /sailor/{sas-id}, /sailor/{name}-{id}, "
            "/class/{id}-{slug}, uppercase /club/, old /regatta slugs, "
            "www/http, /home, /regatta → /events, "
            "/events-logos/{slug}/{year} → /events-logos/{slug}."
        ),
    },
    {
        "key": "not_found_404",
        "label": "Not found (404)",
        "source": "website",
        "pages": 1269,
        "action": "keep",
        "meaning": (
            "Dead or junk URLs: /sailor/unknown, boat-as-sailor slugs, "
            "gone events, scanner paths (.env, wp-config). Stay 404."
        ),
    },
    {
        "key": "excluded_noindex",
        "label": "Excluded by ‘noindex’ tag",
        "source": "website",
        "pages": 865,
        "action": "keep",
        "meaning": (
            "/dev-1, admin/page-directory, empty boats, PDF reports, "
            "soft-fail HTML, and 83 /events-logos/{slug} gold pages "
            "(thin vs /regatta hubs; noindex, follow on purpose). "
            "653→865 is Google finding those logo pages, not a new block."
        ),
    },
    {
        "key": "blocked_robots",
        "label": "Blocked by robots.txt",
        "source": "website",
        "pages": 617,
        "action": "keep",
        "meaning": (
            "/api/ (except /api/og/ and /api/club-logo/), /auth/, /admin/, "
            "/login, /test/, /profiles, roundup *.json. /dev-1 is noindex, "
            "not robots-blocked."
        ),
    },
    {
        "key": "duplicate_no_canonical",
        "label": "Duplicate without user-selected canonical",
        "source": "website",
        "pages": 427,
        "action": "wait",
        "meaning": (
            "Historical cohort awaiting recrawl (444→427). Boat routes now "
            "emit self-canonicals, and all 256 static marketplace detail "
            "pages were repaired on 2026-11-22."
        ),
    },
    {
        "key": "alternative_canonical",
        "label": "Alternative page with proper canonical tag",
        "source": "website",
        "pages": 128,
        "action": "keep",
        "meaning": "/index.html and /temp-landing 200 with canonical to /.",
    },
    {
        "key": "soft_404",
        "label": "Soft 404",
        "source": "website",
        "pages": 99,
        "action": "watch",
        "meaning": "Thin 200s Google treats as empty (e.g. /class/505).",
    },
    {
        "key": "server_error_5xx",
        "label": "Server error (5xx)",
        "source": "website",
        "pages": 43,
        "action": "watch",
        "meaning": (
            "Historical API restarts. Googlebot 29 Nov 2026: 3×502 during "
            "uvicorn boot (/boat-name/silphyde, /boat/hobie-tiger-2784, "
            "/api/og/regatta/2020-03-16-winter-2019.png). Not standing 5xx."
        ),
    },
    {
        "key": "forbidden_403",
        "label": "Blocked due to access forbidden (403)",
        "source": "website",
        "pages": 11,
        "action": "keep",
        "meaning": "/admin and similar. Stay 403.",
    },
    {
        "key": "other_4xx",
        "label": "Blocked due to other 4xx issue",
        "source": "website",
        "pages": 4,
        "action": "watch",
        "meaning": (
            "GET-only HTML answers 405 on HEAD. Googlebot logged HEAD 405 "
            "on /boats, /events-logos/tsc-cape-classic, /dev-1. GET is 200."
        ),
    },
    {
        "key": "redirect_error",
        "snapshot_date": "2026-11-16",
        "label": "Redirect error",
        "source": "website",
        "pages": 3,
        "action": "watch",
        "meaning": "Rare multi-hop old slugs. Chains now end 200. Not in the 27 Nov paste (row 11 of 14).",
    },
    {
        "key": "crawled_not_indexed",
        "snapshot_date": "2026-11-16",
        "label": "Crawled - currently not indexed",
        "source": "google",
        "pages": 829,
        "action": "wait",
        "meaning": (
            "Fetched and allowed, not selected. Mostly sailor profiles "
            "and some class/club hubs. Quality, not a crawl block. "
            "Not in the 27 Nov paste (row 12 of 14)."
        ),
    },
    {
        "key": "google_chose_canonical",
        "snapshot_date": "2026-11-16",
        "label": "Duplicate, Google chose different canonical than user",
        "source": "google",
        "pages": 484,
        "action": "wait",
        "meaning": (
            "We 301 + emit lowercase /club/{code}; Google still prefers "
            "an old uppercase URL until recrawl. Not in the 27 Nov paste "
            "(row 13 of 14)."
        ),
    },
    {
        "key": "discovered_not_indexed",
        "snapshot_date": "2026-11-16",
        "label": "Discovered – currently not indexed",
        "source": "google",
        "pages": 104,
        "action": "wait",
        "meaning": (
            "Validation already Passed. Queue is shrinking. Not in the "
            "27 Nov paste (row 14 of 14)."
        ),
    },
]

# Separate GSC "Improve page appearance" table, not a Why-pages row.
APPEARANCE = [
    {
        "key": "indexed_blocked_robots",
        "label": "Indexed, though blocked by robots.txt",
        "source": "website",
        "pages": 0,
        "action": "keep",
        "meaning": "Zero. Indexed public pages are not robots-blocked.",
    },
]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _hit(url: str) -> dict:
    opener = urllib.request.build_opener(
        NoRedirect, urllib.request.HTTPSHandler(context=CTX)
    )
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with opener.open(req, timeout=20) as resp:
            body = resp.read(8000)
            return {
                "status": resp.status,
                "location": resp.headers.get("Location") or "",
                "body": body,
                "xrobots": resp.headers.get("X-Robots-Tag") or "",
            }
    except urllib.error.HTTPError as e:
        body = e.read(4000) if e.fp else b""
        return {
            "status": e.code,
            "location": e.headers.get("Location") or "",
            "body": body,
            "xrobots": e.headers.get("X-Robots-Tag") or "",
        }
    except Exception as e:
        return {"status": 0, "location": "", "body": b"", "xrobots": "", "error": f"{type(e).__name__}: {e}"}


def _has_canonical(body: bytes) -> str:
    html = body.decode("utf-8", "replace")
    m = re.search(r'rel=["\']canonical["\'][^>]*href=["\']([^"\']+)', html, re.I)
    if not m:
        m = re.search(r'href=["\']([^"\']+)["\'][^>]*rel=["\']canonical["\']', html, re.I)
    return m.group(1) if m else ""


def _has_robots_meta(body: bytes) -> str:
    html = body.decode("utf-8", "replace")
    m = re.search(r'name=["\']robots["\'][^>]*content=["\']([^"\']+)', html, re.I)
    if not m:
        m = re.search(r'content=["\']([^"\']+)["\'][^>]*name=["\']robots["\']', html, re.I)
    return m.group(1) if m else ""


def _loc_path(location: str) -> str:
    if not location:
        return ""
    if location.startswith("/"):
        return location.split("?", 1)[0]
    return urlparse(location).path or ""


def expect_redirect(row: dict, want_path: str | None = None) -> bool:
    if int(row.get("status") or 0) not in (301, 302, 307, 308):
        return False
    if not want_path:
        return True
    return _loc_path(row.get("location") or "") == want_path or (
        _loc_path(row.get("location") or "").rstrip("/") == want_path.rstrip("/")
    )


def expect_status(code: int) -> Callable[[dict], bool]:
    def _ok(row: dict) -> bool:
        return int(row.get("status") or 0) == code

    return _ok


def expect_200_canonical_to(url_or_path: str) -> Callable[[dict], bool]:
    want = url_or_path

    def _ok(row: dict) -> bool:
        if int(row.get("status") or 0) != 200:
            return False
        canon = row.get("canonical") or ""
        return canon.rstrip("/") == want.rstrip("/") or canon.endswith(want)

    return _ok


def expect_200_noindex() -> Callable[[dict], bool]:
    def _ok(row: dict) -> bool:
        if int(row.get("status") or 0) != 200:
            return False
        blob = f"{row.get('xrobots') or ''} {row.get('robots_meta') or ''}".lower()
        return "noindex" in blob

    return _ok


FAMILY_PROBES = [
    {
        "path": "/sailor/15515",
        "bucket": "page_with_redirect",
        "ok": lambda r: expect_redirect(r, "/sailor/ethan-kruger"),
        "note": "SAS-id sailor → name slug",
    },
    {
        "path": "/sailor/ethan-kruger-15515",
        "bucket": "page_with_redirect",
        "ok": lambda r: expect_redirect(r, "/sailor/ethan-kruger"),
        "note": "legacy name-id sailor → name slug",
    },
    {
        "path": "/class/35-formula-1",
        "bucket": "page_with_redirect",
        "ok": lambda r: expect_redirect(r, "/class/formula-1"),
        "note": "id-prefixed class → slug",
    },
    {
        "path": "/club/FBYC",
        "bucket": "page_with_redirect",
        "ok": lambda r: expect_redirect(r, "/club/fbyc"),
        "note": "uppercase club → lowercase",
    },
    {
        "path": "/home",
        "bucket": "page_with_redirect",
        "ok": lambda r: expect_redirect(r, "/"),
        "note": "/home → /",
    },
    {
        "path": "/regatta",
        "bucket": "page_with_redirect",
        "ok": lambda r: expect_redirect(r, "/events"),
        "note": "/regatta directory → /events",
    },
    {
        "path": "/events-logos/ilca-nationals/2025",
        "bucket": "page_with_redirect",
        "ok": lambda r: expect_redirect(r, "/events-logos/ilca-nationals"),
        "note": "event-logo year child → named-event parent",
    },
    {
        "path": "/sailor/unknown",
        "bucket": "not_found_404",
        "ok": expect_status(404),
        "note": "reserved sailor slug stays 404",
    },
    {
        "path": "/boats",
        "bucket": "duplicate_no_canonical",
        "ok": expect_200_canonical_to("https://sailingsa.co.za/boats"),
        "note": "boats directory must be 200 with self-canonical",
    },
    {
        "path": "/boat/extra-906",
        "bucket": "duplicate_no_canonical",
        "ok": expect_200_canonical_to("https://sailingsa.co.za/boat/extra-906"),
        "note": "boat detail must be 200 with self-canonical",
    },
    {
        "path": "/marketplace/l/0161f13c0315/",
        "bucket": "duplicate_no_canonical",
        "ok": expect_200_canonical_to("https://sailingsa.co.za/marketplace/l/0161f13c0315/"),
        "note": "marketplace detail must be 200 with self-canonical",
    },
    {
        "path": "/events-logos/tsc-cape-classic",
        "bucket": "excluded_noindex",
        "ok": expect_200_noindex(),
        "note": "named-event logo page stays noindex vs /regatta hub",
    },
    {
        "path": "/dev-1",
        "bucket": "excluded_noindex",
        "ok": expect_200_noindex(),
        "note": "/dev-1 stays noindex (not robots-blocked)",
    },
    {
        "path": "/admin/",
        "bucket": "forbidden_403",
        "ok": expect_status(403),
        "note": "/admin/ stays 403 (slash form after 301)",
    },
    {
        "path": "/index.html",
        "bucket": "alternative_canonical",
        "ok": expect_200_canonical_to("https://sailingsa.co.za"),
        "note": "/index.html canonical → /",
    },
    {
        "path": "/temp-landing",
        "bucket": "alternative_canonical",
        "ok": expect_200_canonical_to("https://sailingsa.co.za"),
        "note": "/temp-landing canonical → /",
    },
    {
        "path": "/class/505",
        "bucket": "soft_404",
        "ok": expect_status(200),
        "note": "thin class Google called Soft 404",
        "gap_if_no_canonical": False,
    },
    {
        "path": "/api/og/sailor/ethan-kruger.png",
        "bucket": "blocked_robots",
        "ok": expect_status(200),
        "note": "OG image must stay 200 (robots Allow)",
    },
    {
        "path": "/api/club-logo/fbyc",
        "bucket": "blocked_robots",
        "ok": expect_status(200),
        "note": "club logo must stay 200 (robots Allow)",
    },
    {
        "path": "/club/abyc",
        "bucket": "google_chose_canonical",
        "ok": expect_200_canonical_to("https://sailingsa.co.za/club/abyc"),
        "note": "lowercase club canonical; Google may still prefer ABYC",
    },
]


def snapshot_total() -> int:
    return sum(int(row.get("pages") or 0) for row in SNAPSHOT)


def snapshot_by_action() -> dict[str, int]:
    out: dict[str, int] = {}
    for row in SNAPSHOT:
        out[row["action"]] = out.get(row["action"], 0) + int(row.get("pages") or 0)
    return out


def probe_families(hit: Callable[[str], dict] | None = None) -> dict:
    do_hit = hit or _hit
    rows = []
    broken = []
    known = []
    for spec in FAMILY_PROBES:
        url = SITE.rstrip("/") + spec["path"]
        raw = do_hit(url)
        raw["canonical"] = _has_canonical(raw.get("body") or b"")
        raw["robots_meta"] = _has_robots_meta(raw.get("body") or b"")
        raw.pop("body", None)
        ok = False
        try:
            ok = bool(spec["ok"](raw))
        except Exception:
            ok = False
        rec = {
            "path": spec["path"],
            "bucket": spec["bucket"],
            "note": spec["note"],
            "status": raw.get("status"),
            "location": raw.get("location") or "",
            "canonical": raw.get("canonical") or "",
            "robots_meta": raw.get("robots_meta") or "",
            "xrobots": raw.get("xrobots") or "",
            "ok": ok,
            "known": bool(spec.get("known")),
            "error": raw.get("error") or "",
        }
        rows.append(rec)
        if spec.get("gap_if_no_canonical") and not (raw.get("canonical") or ""):
            known.append(rec["path"])
        if not ok:
            broken.append(
                f"{spec['path']} {raw.get('status')} {raw.get('location') or raw.get('error') or ''}".strip()
            )
    return {
        "as_of": datetime.now(SAST).isoformat(),
        "snapshot_date": SNAPSHOT_DATE,
        "gsc_pages": GSC_PAGES,
        "note": (
            "Official API has no Page Indexing report. Counts are the "
            f"{SNAPSHOT_DATE} GSC UI snapshot. Do not click Validate Fix."
        ),
        "snapshot": SNAPSHOT,
        "snapshot_total": snapshot_total(),
        "by_action": snapshot_by_action(),
        "appearance": APPEARANCE,
        "families": rows,
        "broken": broken,
        "known_gaps": known,
    }


def render_lines(payload: dict) -> list[str]:
    """Daily output: report live probes, never repeat archival GSC counts as current."""
    families = payload.get("families") or []
    passed = sum(1 for row in families if row.get("ok"))
    failed = [row for row in families if not row.get("ok")]
    lines = [
        f"Live Page Indexing family checks: {passed}/{len(families)} passed",
        f"Historical GSC UI snapshot dated {payload.get('snapshot_date')}: archived reference only; NOT current coverage.",
        "Current coverage must be derived from fresh Google index inspections, not archival counts.",
    ]
    if failed:
        lines.append("  FAMILY BROKEN: " + "; ".join(
            f"{r.get('path')} {r.get('status')}" for r in failed[:8]
        ))
    else:
        lines.append("  families OK")
    return lines


def write_page_indexing(dest: Path, payload: dict) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / "page_indexing.json"
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    (dest / "page_indexing.txt").write_text(
        "\n".join(render_lines(payload)) + "\n", encoding="utf-8"
    )
    return path
