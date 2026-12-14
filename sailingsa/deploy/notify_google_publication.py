#!/usr/bin/env python3
"""Tell Google immediately when a public SailingSA URL is created or updated.

News24-style publish hook. Call this from live SSH after any public page
goes live or its content changes. GitHub merge is not a ping.

Does not use the Indexing API (JobPosting / BroadcastEvent only).
Path: RSS + News sitemap + GSC PUT of the sitemap index + URL Inspection.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

SAST = ZoneInfo("Africa/Johannesburg")
WEB = Path("/var/www/sailingsa")
LOCK = Path("/var/lib/sailingsa/gsc-daily/notify-publication.lock")
SITE = "https://sailingsa.co.za"
NEWS_FEED = f"{SITE}/sitemap-news.xml"
INDEX_FEED = f"{SITE}/sitemap.xml"
RSS_FEEDS = (f"{SITE}/roundups.rss", f"{SITE}/regattas.rss")
HUB = "https://pubsubhubbub.appspot.com/"


def _dsn() -> str:
    env = subprocess.check_output(
        ["systemctl", "show", "sailingsa-api", "-p", "Environment", "--value"],
        text=True,
    )
    return next(item[7:] for item in env.split() if item.startswith("DB_URL="))


def live_public_urls(web: Path = WEB) -> list[str]:
    urls: list[str] = []
    issues = sorted(
        p.parent.name
        for p in (web / "sailing-roundup/issues").glob("????-??-??/index.html")
        if p.is_file()
    )
    if issues:
        urls.append(f"{SITE}/sailing-roundup/issues/{issues[-1]}/")
    try:
        import psycopg2

        with psycopg2.connect(_dsn()) as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT regatta_id
                FROM regattas
                WHERE start_date <= CURRENT_DATE
                  AND COALESCE(end_date, start_date) >= CURRENT_DATE
                  AND COALESCE(result_status, '') !~* 'cancel'
                ORDER BY start_date DESC
                LIMIT 20
                """
            )
            urls.extend(f"{SITE}/regatta/{rid}" for (rid,) in cur.fetchall() if rid)
    except Exception as exc:
        print(f"[notify] live regatta lookup skipped: {exc}", file=sys.stderr)
    return list(dict.fromkeys(urls))


def _refresh_news_and_rss() -> dict:
    sys.path.insert(0, str(WEB))
    os.environ.setdefault("PYTHONPATH", str(WEB))
    import psycopg2
    from utils.sitemap_builder import publish_news_and_rss

    with psycopg2.connect(_dsn()) as conn:
        return publish_news_and_rss(conn, str(WEB), SITE)


def _websub(feed: str) -> None:
    from urllib.parse import urlencode
    from urllib.request import Request, urlopen

    body = urlencode({"hub.mode": "publish", "hub.url": feed}).encode()
    req = Request(
        HUB,
        data=body,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        urlopen(req, timeout=10).read(64)
    except Exception as exc:
        print(f"[notify] WebSub {feed}: {exc}", file=sys.stderr)


def _gsc_put_and_inspect(urls: list[str]) -> dict:
    sys.path.insert(0, "/opt/sailingsa-gsc")
    from sailingsa.tools.gsc_daily.server_api import inspect_url, submit_sitemap
    from sailingsa.tools.gsc_daily.server_auth import access_token

    token = access_token()
    out = {"submitted": [], "inspected": []}
    for feed in (INDEX_FEED, NEWS_FEED):
        try:
            submit_sitemap(token, feed)
            out["submitted"].append(feed)
        except Exception as exc:
            out.setdefault("submit_errors", []).append(f"{feed}: {exc}"[:300])
    for url in urls[:8]:
        try:
            ins = inspect_url(token, url)
            st = ins.get("indexStatusResult") or {}
            out["inspected"].append(
                {
                    "url": url,
                    "coverage": st.get("coverageState") or "",
                    "verdict": st.get("verdict") or "",
                    "lastCrawl": st.get("lastCrawlTime") or "",
                }
            )
        except Exception as exc:
            out["inspected"].append({"url": url, "error": f"{type(exc).__name__}: {exc}"[:240]})
    return out


def _url_in_sitemaps(url: str, web: Path = WEB) -> bool:
    needle = f"<loc>{url.rstrip('/')}"
    for path in web.glob("sitemap-*.xml"):
        try:
            if needle in path.read_text(encoding="utf-8"):
                return True
        except OSError:
            continue
    return False


def notify(urls: list[str], *, full_if_new: bool = True) -> dict:
    urls = [u.strip() for u in urls if u.strip().startswith("https://sailingsa.co.za/")]
    payload: dict = {
        "as_of": datetime.now(SAST).isoformat(),
        "urls": urls,
        "news": None,
        "gsc": None,
    }
    missing = [u for u in urls if not _url_in_sitemaps(u)]
    if full_if_new and missing:
        script = WEB / "deploy" / "refresh-sitemap-cron.sh"
        if script.is_file():
            subprocess.run(["/bin/bash", str(script), "--sitemap-only"], timeout=240, check=False)
            payload["full_sitemap"] = True
            payload["new_urls"] = missing
    try:
        payload["news"] = _refresh_news_and_rss()
    except Exception as exc:
        payload["news_error"] = f"{type(exc).__name__}: {exc}"[:400]
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import google_news_publisher as gnp

        payload["section"] = gnp.build_hub(WEB)
        gnp.ensure_robots(WEB / "robots.txt")
        gnp.patch_homepage_jsonld(WEB / "index.html")
        gnp.patch_homepage_live_news(WEB / "index.html")
        gnp.patch_homepage_live_news(WEB / "blank.html")
    except Exception as exc:
        payload["section_error"] = f"{type(exc).__name__}: {exc}"[:400]
    for feed in RSS_FEEDS:
        _websub(feed)
    try:
        payload["gsc"] = _gsc_put_and_inspect(urls)
    except Exception as exc:
        payload["gsc_error"] = f"{type(exc).__name__}: {exc}"[:400]
    dest = Path("/var/lib/sailingsa/gsc-daily") / datetime.now(SAST).date().isoformat()
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "notify_publication.json").write_text(json.dumps(payload, indent=2) + "\n")
    return payload


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Notify Google of new or updated public URLs")
    ap.add_argument("urls", nargs="*", help="https://sailingsa.co.za/... URLs")
    ap.add_argument("--auto-live", action="store_true", help="Current roundup + live events")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("notify already running")
            return 0
        urls = list(args.urls)
        if args.auto_live or not urls:
            urls = list(dict.fromkeys(urls + live_public_urls()))
        if args.dry_run:
            print("DRY", *urls, sep="\n")
            return 0
        payload = notify(urls)
        print(
            "NOTIFY {n} urls | news {c} | gsc {s}".format(
                n=len(payload.get("urls") or []),
                c=(payload.get("news") or {}).get("news_count"),
                s=bool((payload.get("gsc") or {}).get("submitted")),
            )
        )
        for url in payload.get("urls") or []:
            print(" *", urlparse(url).path)
        if payload.get("news_error") or payload.get("gsc_error"):
            print(payload.get("news_error") or payload.get("gsc_error"), file=sys.stderr)
            return 1
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
