"""Inspect REAL sitemap URLs. That is the index number that matters.

The Search Console 'Why pages aren't indexed' table is leftover old addresses.
This module does not read that table (Google has no API for it). It inspects
locs from sitemap.xml and reports indexed vs unknown.
"""

from __future__ import annotations

import json
import re
import sqlite3
import ssl
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .config import GSC_INSPECT_UI, ROOT_SITEMAP, SITE, SITEMAP_COVERAGE_BUDGET, server_data_root
from .manual_queue import enqueue

SAST = ZoneInfo("Africa/Johannesburg")
UA = "SailingSA-GSC-Daily/1.0"
CTX = ssl.create_default_context()
DB_NAME = "sitemap-coverage.sqlite"
REINSPECT_AFTER = timedelta(days=14)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(ts: datetime | None = None) -> str:
    return (ts or _utcnow()).isoformat()


def _bucket(coverage: str) -> str:
    c = (coverage or "").strip().lower()
    if c in ("submitted and indexed", "indexed") or "is on google" in c:
        return "indexed"
    if "crawled" in c and "not indexed" in c:
        return "crawled_not_indexed"
    if "discovered" in c:
        return "discovered"
    if "unknown" in c:
        return "unknown"
    if coverage.startswith("ERR"):
        return "error"
    return "other"


def fetch_sitemap_locs(index_url: str = ROOT_SITEMAP) -> list[str]:
    def _get(url: str) -> str:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, context=CTX, timeout=60) as resp:
            return resp.read().decode("utf-8", "replace")

    xml = _get(index_url)
    children = re.findall(r"<loc>(.*?)</loc>", xml)
    locs: list[str] = []
    if "sitemapindex" in xml:
        for child in children:
            if not child.startswith(SITE):
                continue
            try:
                locs.extend(re.findall(r"<loc>(.*?)</loc>", _get(child)))
            except Exception:
                continue
    else:
        locs = children
    out = []
    seen = set()
    for u in locs:
        if u.startswith(SITE) and u not in seen:
            seen.add(u)
            out.append(u)
    return out


def _connect(root: Path) -> sqlite3.Connection:
    path = root / DB_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path))
    db.row_factory = sqlite3.Row
    db.execute(
        """CREATE TABLE IF NOT EXISTS coverage (
            url TEXT PRIMARY KEY,
            in_sitemap INTEGER NOT NULL DEFAULT 1,
            last_inspect TEXT,
            coverage TEXT,
            bucket TEXT,
            last_crawl TEXT,
            verdict TEXT,
            inspect_link TEXT
        )"""
    )
    cols = {row[1] for row in db.execute("PRAGMA table_info(coverage)")}
    if "inspect_link" not in cols:
        db.execute("ALTER TABLE coverage ADD COLUMN inspect_link TEXT")
    return db


def sync_sitemap(root: Path, locs: list[str]) -> None:
    now = _iso()
    with _connect(root) as db:
        db.execute("UPDATE coverage SET in_sitemap=0")
        for url in locs:
            db.execute(
                "INSERT INTO coverage(url, in_sitemap) VALUES (?,1) "
                "ON CONFLICT(url) DO UPDATE SET in_sitemap=1",
                (url,),
            )
        db.execute(
            "INSERT INTO coverage(url, in_sitemap, last_inspect, coverage, bucket) "
            "VALUES ('_meta', 0, ?, ?, 'meta') "
            "ON CONFLICT(url) DO UPDATE SET last_inspect=excluded.last_inspect, coverage=excluded.coverage",
            (now, str(len(locs))),
        )


FAMILY_ORDER = (
    "roundup",
    "regatta",
    "sailor",
    "class",
    "club",
    "core",
    "marketplace",
    "boat",
)


def url_family(url: str) -> str:
    path = urlsplit(url).path
    if path.startswith("/sailing-roundup"):
        return "roundup"
    if path.startswith("/regatta"):
        return "regatta"
    if path.startswith("/sailor"):
        return "sailor"
    if path.startswith("/class"):
        return "class"
    if path.startswith("/club"):
        return "club"
    if path.startswith("/boat"):
        return "boat"
    if path.startswith("/marketplace") or path.startswith("/classified"):
        return "marketplace"
    return "core"


def next_batch(root: Path, budget: int) -> list[str]:
    cutoff = (_utcnow() - REINSPECT_AFTER).isoformat()
    with _connect(root) as db:
        rows = db.execute(
            """SELECT url FROM coverage
               WHERE url != '_meta' AND in_sitemap=1
                 AND (last_inspect IS NULL OR last_inspect < ?)
               ORDER BY last_inspect IS NOT NULL, last_inspect ASC""",
            (cutoff,),
        ).fetchall()
    by_fam: dict[str, list[str]] = {name: [] for name in FAMILY_ORDER}
    extra: list[str] = []
    for r in rows:
        fam = url_family(r["url"])
        if fam in by_fam:
            by_fam[fam].append(r["url"])
        else:
            extra.append(r["url"])
    by_fam["core"].extend(extra)
    out: list[str] = []
    while len(out) < budget:
        progressed = False
        for fam in FAMILY_ORDER:
            bucket = by_fam[fam]
            if bucket:
                out.append(bucket.pop(0))
                progressed = True
                if len(out) >= budget:
                    break
        if not progressed:
            break
    return out


def record(
    root: Path,
    url: str,
    coverage: str,
    last_crawl: str,
    verdict: str,
    inspect_link: str = "",
) -> None:
    bucket = _bucket(coverage)
    with _connect(root) as db:
        db.execute(
            """UPDATE coverage SET last_inspect=?, coverage=?, bucket=?, last_crawl=?, verdict=?, inspect_link=?
               WHERE url=?""",
            (_iso(), coverage, bucket, last_crawl, verdict, inspect_link or "", url),
        )


def summary(root: Path) -> dict:
    with _connect(root) as db:
        sitemap_n = db.execute(
            "SELECT COUNT(*) FROM coverage WHERE url!='_meta' AND in_sitemap=1"
        ).fetchone()[0]
        sampled = db.execute(
            "SELECT COUNT(*) FROM coverage WHERE url!='_meta' AND in_sitemap=1 AND last_inspect IS NOT NULL"
        ).fetchone()[0]
        buckets = Counter(
            r["bucket"]
            for r in db.execute(
                "SELECT bucket FROM coverage WHERE url!='_meta' AND in_sitemap=1 AND last_inspect IS NOT NULL"
            )
        )
        unknown_rows = list(
            db.execute(
                "SELECT url, inspect_link FROM coverage WHERE in_sitemap=1 AND bucket IN ('unknown','discovered') "
                "ORDER BY last_inspect DESC LIMIT 20"
            )
        )
        unknown = [r["url"] for r in unknown_rows]
        unknown_links = {
            r["url"]: r["inspect_link"] for r in unknown_rows if r["inspect_link"]
        }
    return {
        "sitemap_urls": sitemap_n,
        "sampled": sampled,
        "indexed": int(buckets.get("indexed") or 0),
        "unknown": int(buckets.get("unknown") or 0),
        "discovered": int(buckets.get("discovered") or 0),
        "crawled_not_indexed": int(buckets.get("crawled_not_indexed") or 0),
        "other": int(buckets.get("other") or 0) + int(buckets.get("error") or 0),
        "unknown_examples": unknown,
        "unknown_links": unknown_links,
    }


def inspect_ui_url(inspect_link: str | None = None) -> str:
    """Real Search Console inspect URL. Never put the page URL in id= — that 404s."""
    link = (inspect_link or "").strip()
    if link.startswith("https://search.google.com/search-console/inspect"):
        return link
    return GSC_INSPECT_UI


PHONE_FAMILIES = ("roundup", "regatta", "sailor", "class", "club", "core")


def phone_request_lines(payload: dict, limit: int = 6) -> list[str]:
    s = payload.get("summary") or payload
    examples = list(s.get("unknown_examples") or [])
    links = dict(s.get("unknown_links") or {})
    picked = [u for u in examples if url_family(u) in PHONE_FAMILIES]
    picked.sort(
        key=lambda u: PHONE_FAMILIES.index(url_family(u))
        if url_family(u) in PHONE_FAMILIES
        else 99
    )
    picked = picked[:limit]
    if not picked:
        return []
    lines = ["Phone: tap each, then Request indexing"]
    for u in picked:
        lines.append(u.replace(SITE, "") or "/")
        lines.append(inspect_ui_url(links.get(u)))
    return lines


def render_lines(payload: dict) -> list[str]:
    s = payload.get("summary") or payload
    return [
        "REAL SITEMAP (ignore Page Indexing leftover totals)",
        "sitemap {n} | sampled {s} | indexed {i} | unknown {u} | discovered {d} | crawled-not-indexed {c}".format(
            n=s.get("sitemap_urls", 0),
            s=s.get("sampled", 0),
            i=s.get("indexed", 0),
            u=s.get("unknown", 0),
            d=s.get("discovered", 0),
            c=s.get("crawled_not_indexed", 0),
        ),
    ]


def run(
    *,
    token: str | None,
    root: Path | None = None,
    budget: int = SITEMAP_COVERAGE_BUDGET,
    inspect: Callable[[str, str], dict] | None = None,
    locs: list[str] | None = None,
) -> dict:
    root = root or server_data_root()
    dest = root / datetime.now(SAST).date().isoformat()
    dest.mkdir(parents=True, exist_ok=True)
    if locs is None:
        locs = fetch_sitemap_locs()
    sync_sitemap(root, locs)
    out = {
        "as_of": datetime.now(SAST).isoformat(),
        "inspected_now": [],
        "enqueued": 0,
        "summary": summary(root),
    }
    if not token or budget <= 0:
        write(dest, out)
        return out
    from .server_api import inspect_url as _inspect_api

    def _hit(url: str) -> dict:
        if inspect is not None:
            return inspect(url)
        return _inspect_api(token, url)

    batch = next_batch(root, budget)
    waiting = []
    for url in batch:
        try:
            raw = _hit(url)
            st = raw.get("indexStatusResult") or {}
            coverage = st.get("coverageState") or raw.get("error") or ""
            last_crawl = st.get("lastCrawlTime") or ""
            verdict = st.get("verdict") or ""
            inspect_link = raw.get("inspectionResultLink") or ""
        except Exception as exc:
            coverage = f"ERR {type(exc).__name__}: {exc}"[:180]
            last_crawl = ""
            verdict = ""
            inspect_link = ""
        record(root, url, coverage, last_crawl, verdict, inspect_link)
        rec = {
            "url": url,
            "coverage": coverage,
            "bucket": _bucket(coverage),
            "last_crawl": last_crawl,
            "inspect_link": inspect_link,
        }
        out["inspected_now"].append(rec)
        if rec["bucket"] in ("unknown", "discovered"):
            waiting.append(url)
    if waiting:
        out["enqueued"] = enqueue(root, waiting)
    out["summary"] = summary(root)
    write(dest, out)
    return out


def write(dest: Path, payload: dict) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / "sitemap_coverage.json"
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    (dest / "sitemap_coverage.txt").write_text(
        "\n".join(render_lines(payload)) + "\n", encoding="utf-8"
    )
    return path


def main(argv: list[str] | None = None) -> int:
    import argparse

    from .server_auth import access_token

    ap = argparse.ArgumentParser(description="Inspect real sitemap URLs in Google")
    ap.add_argument("--budget", type=int, default=SITEMAP_COVERAGE_BUDGET)
    ap.add_argument("--data-root", default="")
    args = ap.parse_args(argv)
    token = access_token()
    root = Path(args.data_root) if args.data_root else server_data_root()
    out = run(token=token, root=root, budget=args.budget)
    print("\n".join(render_lines(out)))
    print(
        json.dumps(
            {
                "inspected_now": len(out.get("inspected_now") or []),
                "enqueued": out.get("enqueued") or 0,
                "summary": out.get("summary") or {},
                "unknown_now": [
                    r["url"]
                    for r in (out.get("inspected_now") or [])
                    if r.get("bucket") in ("unknown", "discovered")
                ][:20],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
