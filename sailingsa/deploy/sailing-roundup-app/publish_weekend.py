#!/usr/bin/env python3
"""Weekend publisher: open the Monday URL when results exist, then merge."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

from event_rewrite import (
    facts_from_rows,
    layout_for,
    rewrite_event,
    rewrite_weekend_feature,
)
from events_weekend import saturday_sunday, slugs_for_weekend, weekend_events
from live_event_edition import (
    allowed_live_event_slug,
    apply_hero_from_lead_report,
    is_live_event_edition,
    sort_live_event_articles,
    stamp_update_date,
)
from live_update import (
    apply_html_guard,
    article_from_event_meta,
    copy_is_substantial,
    default_www_root,
    edition_html_is_kept,
    event_still_open,
    events_for_live_issue,
    fattest_issue,
    has_named_winner,
    issue_mondays_now,
    merge_article,
    merge_media_dir,
    promote_current_roundup,
    results_table_html,
    snapshot_last_good,
    sync_issue_dir,
    upsert_live_results,
    weekend_lead_article,
    _as_day,
)
from sailor_mentions import parse_day

WWW = default_www_root()

UA = {"User-Agent": "SailingRoundupResearch/1.0"}
EVENTS_PAGES = (
    "https://sailingsa.co.za/events",
    "https://sailingsa.co.za/yearly-events",
)
SKIP_NAME = re.compile(
    r"\b(course|workshop|training|meeting|seminar|clinic|agm|safety boat|instructor)\b",
    re.I,
)
STOP = {
    "the",
    "and",
    "for",
    "with",
    "from",
    "that",
    "this",
    "2026",
    "2025",
    "2024",
    "sailing",
    "event",
    "sa",
    "sas",
    "inc",
    "incorporating",
}


def fetch_text(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def fetch_json(url: str, timeout: int = 30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _notify_google_publication(*urls: str) -> None:
    """News24-style: tell Google now. Do not wait for the 6-hour sitemap cron."""
    import subprocess

    script = pathlib.Path("/var/www/sailingsa/deploy/notify_google_publication.py")
    py = pathlib.Path("/var/www/sailingsa/api/venv/bin/python3")
    if script.is_file():
        cmd = [str(py if py.is_file() else sys.executable), str(script)]
        cmd.extend(u for u in urls if u)
        if len(cmd) == 2:
            cmd.append("--auto-live")
        try:
            subprocess.run(cmd, timeout=180, check=False)
            return
        except Exception as exc:
            print(f"[publish] google notify failed: {exc}", file=sys.stderr)
    fallback = pathlib.Path("/var/www/sailingsa/deploy/refresh-sitemap-cron.sh")
    if fallback.is_file():
        try:
            subprocess.run(["/bin/bash", str(fallback), "--sitemap-only"], timeout=180, check=False)
        except Exception as exc:
            print(f"[publish] sitemap notify failed: {exc}", file=sys.stderr)


def last_monday(today: dt.date | None = None) -> dt.date:
    today = today or dt.date.today()
    return today - dt.timedelta(days=today.weekday())


def weekend_bounds(monday: dt.date) -> tuple[dt.date, dt.date]:
    return monday - dt.timedelta(days=4), monday - dt.timedelta(days=1)


def issue_mondays(today: dt.date | None = None, backfill: int = 4) -> list[dt.date]:
    monday = last_monday(today)
    return [monday - dt.timedelta(weeks=i) for i in range(backfill)]


def skip_event_name(name: str) -> bool:
    return bool(SKIP_NAME.search(name or ""))


def event_terms(*parts: str) -> list[str]:
    text = " ".join(p or "" for p in parts).lower()
    words = re.findall(r"[a-z0-9]+", text)
    out = []
    for word in words:
        if word in STOP or len(word) < 3 or word in out:
            continue
        out.append(word)
    return out[:16]


def scrape_slugs(html: str) -> set[str]:
    return set(re.findall(r"/regatta/(\d{4}-\d{2}-\d{2}-[a-z0-9-]+)", html or ""))


def discover_slugs(monday: dt.date) -> list[str]:
    """Primary source is the public events table. HTML slugs are a fallback."""
    slugs = slugs_for_weekend(monday)
    if slugs:
        return slugs
    sat, sun = saturday_sunday(monday)
    found: set[str] = set()
    for url in EVENTS_PAGES:
        try:
            found |= scrape_slugs(fetch_text(url))
        except Exception:
            continue
    chosen = []
    for slug in sorted(found):
        try:
            day = dt.date.fromisoformat(slug[:10])
        except ValueError:
            continue
        if sat - dt.timedelta(days=2) <= day <= sun and not skip_event_name(slug):
            chosen.append(slug)
    return chosen


def fetch_regatta(slug: str) -> list[dict]:
    data = fetch_json("https://sailingsa.co.za/api/regatta/" + slug)
    return data if isinstance(data, list) else []


def sailor_ids(rows: list[dict], limit: int = 8) -> list[str]:
    ids = []
    for row in rows:
        for key in (
            "helm_sa_sailing_id",
            "crew_sa_sailing_id",
            "crew2_sa_sailing_id",
            "crew3_sa_sailing_id",
        ):
            sid = row.get(key)
            if sid is None:
                continue
            sid = str(sid).strip()
            if sid.isdigit() and sid not in ids:
                ids.append(sid)
        if len(ids) >= limit:
            break
    return ids[:limit]


def article_from_regatta(issue: str, slug: str, rows: list[dict], layout: str = "classic") -> dict | None:
    if not rows:
        return None
    first = rows[0]
    title = (first.get("event_name") or slug).strip()
    if skip_event_name(title):
        return None
    facts = facts_from_rows(slug, rows)
    club = facts["club"]
    klass = facts["class_name"]
    start = parse_day(first.get("start_date")) or dt.date.fromisoformat(slug[:10])
    end = parse_day(first.get("end_date")) or start
    url = facts["url"]
    if not has_named_winner(facts):
        return article_from_event_meta(
            issue,
            {
                "regatta_id": slug,
                "event_name": title,
                "start_date": facts.get("start"),
                "end_date": facts.get("end"),
                "club": club,
                "club_name": facts.get("club_name"),
                "host_club_slug": facts.get("host_club_slug"),
                "entries": facts.get("entries") or 0,
                "races": facts.get("races") or 0,
            },
            layout=layout,
        )
    from social_collect import collect as collect_social

    terms = event_terms(title, club, klass, slug)
    pack = collect_social(
        issue,
        {
            "id": slug,
            "title": title,
            "club": club,
            "club_name": facts["club_name"],
            "class_name": klass,
            "host_club_slug": facts.get("host_club_slug") or "",
            "class_canonical": first.get("class_canonical") or "",
            "event_url": url,
            "start": facts["start"],
            "end": facts["end"],
            "result_names": [r for r in (
                [row.get("helm_name") for row in rows[:8]] + [row.get("crew_name") for row in rows[:8]]
            ) if r],
        },
        sailor_ids(rows),
        terms,
        start,
        end,
        rows=rows,
    )
    article = rewrite_event(issue, facts, pack=pack, layout=layout)
    dest = ROOT / "issues" / issue / "sources"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / f"{slug}-social.json").write_text(json.dumps(pack, indent=2, ensure_ascii=False))
    if article and str(article.get("review_status") or "").lower() == "rewritten":
        article["review_status"] = "live"
    return article


LOCKED_REVIEW = {"edited", "verified_external", "desk"}


def article_is_desk_locked(article: dict) -> bool:
    """Desk copy must not be regenerated. Auto 'rewritten' stubs are not desk copy."""
    if str(article.get("ai_writer") or "").strip().lower() == "desk":
        return True
    status = str(article.get("review_status") or "").strip().lower()
    return status in LOCKED_REVIEW


def issue_is_desk_locked(data: dict) -> bool:
    """Published weekly editions and Live Event Special HTML stay locked.

    Live Event JSON still merges results into existing Mirror/Youth stories.
    The weekly renderer must not rebuild that HTML as a Monday roundup.
    """
    if is_live_event_edition(data):
        return True
    return str(data.get("status") or "").strip().lower() == "published"


def enrich_existing(issue: str, article: dict) -> dict:
    """Merge new results/media into published copy. Never replace fat copy."""
    slug = article.get("id") or article.get("event_id")
    if not slug or str(slug).startswith("weekend-"):
        return article
    try:
        rows = fetch_regatta(slug)
    except Exception:
        rows = []
    if not rows:
        return article
    facts = facts_from_rows(slug, rows)
    start = _as_day(facts.get("start")) or _as_day(str(slug)[:10])
    end = _as_day(facts.get("end")) or start
    if start and end and not event_still_open(start, end, facts.get("status") or ""):
        return merge_article(article, {}, facts)
    incoming = {}
    if not has_named_winner(facts):
        return merge_article(article, {}, facts)
    if not article_is_desk_locked(article) and not copy_is_substantial(article):
        try:
            built = article_from_regatta(issue, slug, rows, layout=article.get("layout") or "classic")
            incoming = built or {}
        except Exception:
            incoming = {}
    else:
        incoming = _media_blocks_only(article, facts)
    return merge_article(article, incoming, facts)


def _media_blocks_only(article: dict, facts: dict) -> dict:
    """Keep existing copy; only offer extra image URLs already on the article."""
    return {"hero_image": article.get("hero_image") or {}, "blocks": []}


def append_new_weekend_events(issue: str, monday: dt.date, data: dict) -> list[str]:
    """Add weekend events that are not already in the edition. Never rewrite existing copy."""
    existing_ids = {
        str(a.get("id") or a.get("event_id") or "")
        for a in data.get("articles") or []
    }
    table_events, slugs = _live_slugs(monday)
    added: list[str] = []
    articles = list(data.get("articles") or [])
    by_slug = {str(e.get("regatta_id") or ""): e for e in table_events}
    for slug in slugs:
        if slug in existing_ids:
            continue
        try:
            rows = fetch_regatta(slug)
            article = None
            if rows:
                article = article_from_regatta(
                    issue, slug, rows, layout=layout_for(max(0, len(articles) - 1), "regatta_report")
                )
            if not article:
                ev = by_slug.get(slug) or {"regatta_id": slug}
                article = article_from_event_meta(
                    issue, ev, layout=layout_for(max(0, len(articles) - 1), "regatta_report")
                )
            if not article:
                continue
            articles.append(article)
            existing_ids.add(slug)
            added.append(slug)
        except Exception:
            continue
    if added:
        data["articles"] = articles
    return added


def merge_live_event_special(issue: str, data: dict) -> dict:
    """Keep the spanning Special. Enrich Mirror/Youth only. Date = today."""
    articles = []
    for article in data.get("articles") or []:
        slug = str(article.get("id") or article.get("event_id") or "")
        if article.get("type") == "feature":
            articles.append(article)
        elif article.get("type") == "regatta_report" and allowed_live_event_slug(slug, data):
            articles.append(enrich_existing(issue, article))
    data["articles"] = sort_live_event_articles(articles)
    data = apply_hero_from_lead_report(data)
    return stamp_update_date(data)


def weekend_feature(issue: str, monday: dt.date, events: list[dict], articles: list[dict]) -> dict:
    if any(has_named_winner(a.get("week_fact") or {}) for a in articles):
        try:
            return rewrite_weekend_feature(issue, monday, events, articles)
        except Exception:
            pass
    return weekend_lead_article(issue, events, articles)


def _issue_json_candidates(issue: str) -> list[pathlib.Path]:
    return [
        WWW / "issues" / issue / "issue.json",
        ROOT / "issues" / issue / "issue.json",
        ROOT / "public" / "issues" / issue / "issue.json",
    ]


def _write_issue(issue: str, data: dict) -> pathlib.Path:
    dest = ROOT / "issues" / issue / "issue.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    www_dest = WWW / "issues" / issue / "issue.json"
    if WWW.exists() or str(WWW).startswith("/var/www"):
        try:
            www_dest.parent.mkdir(parents=True, exist_ok=True)
            www_dest.write_text(json.dumps(data, indent=2, ensure_ascii=False))
        except OSError:
            pass
    return dest


def _inject_live_boards(issue: str, data: dict) -> None:
    paths = [
        WWW / "issues" / issue / "index.html",
        ROOT / "public" / "issues" / issue / "index.html",
    ]
    for path in paths:
        if not path.exists():
            continue
        page = path.read_text(encoding="utf-8", errors="replace")
        original = page
        for article in data.get("articles") or []:
            slug = str(article.get("id") or article.get("event_id") or "")
            if not slug or slug.startswith("weekend-"):
                continue
            facts = dict(article.get("week_fact") or {})
            if not facts.get("leaderboard"):
                continue
            facts["slug"] = facts.get("slug") or slug
            page = upsert_live_results(page, slug, results_table_html(facts))
        if page != original:
            path.write_text(page, encoding="utf-8")


def _render_and_publish(issue: str, data: dict | None = None) -> None:
    www_issue = WWW / "issues" / issue
    last_good_root = WWW / ".last-good" if WWW.exists() else ROOT / ".last-good"
    html_path = www_issue / "index.html"
    existing_html = (
        html_path.read_text(encoding="utf-8", errors="replace") if html_path.exists() else ""
    )
    desk_locked = (www_issue / ".desk-lock").exists() or (
        data is not None and issue_is_desk_locked(data)
    ) or (html_path.exists() and html_path.stat().st_size > 100_000) or edition_html_is_kept(
        existing_html
    )
    if www_issue.exists() and html_path.exists():
        snapshot_last_good(www_issue, last_good_root)
    if desk_locked and html_path.exists():
        if data:
            _inject_live_boards(issue, data)
        try:
            promote_current_roundup(WWW)
        except Exception:
            pass
        _notify_google_publication(f"https://sailingsa.co.za/sailing-roundup/issues/{issue}/")
        return
    from landing import write_public_index
    from roundup import render

    out = render(issue)
    write_public_index()
    if WWW.exists():
        sync_issue_dir(pathlib.Path(out), www_issue)
        landing = ROOT / "public" / "index.html"
        if landing.exists():
            try:
                (WWW / "index.html").write_bytes(landing.read_bytes())
            except OSError:
                pass
        kept = apply_html_guard(www_issue, last_good_root / issue)
        if data and not kept:
            _inject_live_boards(issue, data)
        try:
            promote_current_roundup(WWW)
        except Exception:
            pass
    _notify_google_publication(f"https://sailingsa.co.za/sailing-roundup/issues/{issue}/")


def _live_slugs(monday: dt.date) -> tuple[list[dict], list[str]]:
    table_events = weekend_events(monday)
    try:
        from events_weekend import _fetch_events

        live_events = events_for_live_issue(monday, _fetch_events())
        if live_events:
            table_events = live_events
    except Exception:
        pass
    slugs = [e["regatta_id"] for e in table_events if e.get("regatta_id")] or discover_slugs(monday)
    return table_events, slugs


def publish(monday: str | dt.date, rebuild: bool = False, enrich: bool = True) -> dict:
    if isinstance(monday, str):
        monday = dt.date.fromisoformat(monday)
    if monday.weekday() != 0:
        raise ValueError("Issue date must be a Monday")
    issue = monday.isoformat()
    dest = ROOT / "issues" / issue / "issue.json"
    logs = []
    data, source = fattest_issue(_issue_json_candidates(issue))
    if data and is_live_event_edition(data) and not rebuild:
        if enrich:
            data = merge_live_event_special(issue, data)
            _write_issue(issue, data)
        _render_and_publish(issue, data)
        return {
            "issue": issue,
            "action": "live-event-merged",
            "added": [],
            "articles": len(data.get("articles") or []),
            "source": str(source) if source else "",
        }
    if data and not rebuild:
        added: list[str] = []
        if enrich:
            data["articles"] = [enrich_existing(issue, a) for a in data.get("articles") or []]
            added = append_new_weekend_events(issue, monday, data)
            _write_issue(issue, data)
        _render_and_publish(issue, data)
        action = "merged" if (added or enrich) else "kept"
        if source and "sailing-roundup" in str(source):
            action = "merged"
        return {
            "issue": issue,
            "action": action,
            "added": added,
            "articles": len(data.get("articles") or []),
            "source": str(source) if source else "",
        }
    table_events, slugs = _live_slugs(monday)
    articles = []
    by_slug = {str(e.get("regatta_id") or ""): e for e in table_events}
    for slug in slugs:
        try:
            rows = fetch_regatta(slug)
            article = None
            if rows:
                article = article_from_regatta(issue, slug, rows, layout=layout_for(len(articles), "regatta_report"))
            if not article:
                ev = by_slug.get(slug) or {"regatta_id": slug}
                article = article_from_event_meta(
                    issue, ev, layout=layout_for(len(articles), "regatta_report")
                )
                logs.append({"event": slug, "status": "live_no_results"})
            else:
                logs.append({"event": slug, "status": "draft", "rows": len(rows)})
            if not article:
                logs.append({"event": slug, "status": "skipped"})
                continue
            articles.append(article)
        except Exception as exc:
            logs.append({"event": slug, "status": "error", "error": str(exc)[:180]})
    if not articles:
        return {"issue": issue, "action": "wait", "articles": 0, "events": logs}
    dest.parent.mkdir(parents=True, exist_ok=True)
    (dest.parent / "sources").mkdir(parents=True, exist_ok=True)
    (dest.parent / "sources" / "events-weekend.json").write_text(
        json.dumps({"monday": issue, "events": table_events}, indent=2, ensure_ascii=False)
    )
    feature = weekend_feature(issue, monday, table_events, articles)
    data = {
        "schema_version": "1.0",
        "issue_id": issue,
        "title": "Weekly Roundup",
        "edition_date": issue,
        "status": "live",
        "articles": [feature] + articles,
    }
    _write_issue(issue, data)
    (dest.parent / "sources" / "build-log.json").write_text(json.dumps(logs, indent=2))
    _render_and_publish(issue, data)
    return {"issue": issue, "action": "created", "articles": len(articles), "events": logs}


def publish_due(today: dt.date | None = None, backfill: int = 4, rebuild: bool = False) -> list:
    results = []
    for monday in issue_mondays(today, backfill):
        results.append(publish(monday, rebuild=rebuild, enrich=True))
    return results


def publish_live(today: dt.date | None = None) -> list:
    """Create or merge the current/coming Monday issue as results land."""
    results = []
    for monday in issue_mondays_now(today):
        results.append(publish(monday, rebuild=False, enrich=True))
    return results


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--monday")
    p.add_argument("--backfill", type=int, default=4)
    p.add_argument("--rebuild", action="store_true")
    p.add_argument("--due", action="store_true", help="Publish last Monday plus missing backfill weeks")
    p.add_argument("--live", action="store_true", help="Merge live results into the open issue URL")
    p.add_argument("--test-weekend", action="store_true", help="Rebuild the 26–27 Sep 2026 reference weekend")
    args = p.parse_args()
    if args.test_weekend:
        print(json.dumps(publish("2026-09-28", rebuild=True), indent=2))
        return
    if args.live:
        print(json.dumps(publish_live(), indent=2))
        return
    if args.due or not args.monday:
        print(json.dumps(publish_due(backfill=args.backfill, rebuild=args.rebuild), indent=2))
    else:
        print(json.dumps(publish(args.monday, rebuild=args.rebuild), indent=2))


if __name__ == "__main__":
    main()
