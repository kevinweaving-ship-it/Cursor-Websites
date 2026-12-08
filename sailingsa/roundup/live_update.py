#!/usr/bin/env python3
"""Incremental weekly roundup: open the issue URL when an event is live
with results, then merge new results and media until the event closes.

Never replace published copy. Add facts, tables, and photos in place.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

JHB = ZoneInfo("Africa/Johannesburg")
LIVE_ENDS_HOUR = 18
LIVE_ENDS_MINUTE = 30
BRIEF_MARKERS = (
    "published fleet leaders",
    "published standings",
    "provisional fleet leaders",
)
MIN_COPY_CHARS = 280


def reporting_monday(start: dt.date, end: dt.date) -> dt.date:
    """Monday issue for the weekend the event overlaps (Sat–Sun → that Monday)."""
    day = end
    while day >= start and day.weekday() != 5:
        day -= dt.timedelta(days=1)
    if day < start:
        days = (7 - end.weekday()) % 7
        return end + dt.timedelta(days=days or 7)
    return day + dt.timedelta(days=2)


def issue_mondays_now(today: dt.date | None = None) -> list[dt.date]:
    """Last Monday always; the coming Monday once Thursday–Sunday racing starts."""
    today = today or dt.datetime.now(JHB).date()
    last = today - dt.timedelta(days=today.weekday())
    mondays = [last]
    if today.weekday() in {3, 4, 5, 6}:  # Thu–Sun
        coming = last + dt.timedelta(days=7)
        if coming not in mondays:
            mondays.append(coming)
    return mondays


def event_close_at(end: dt.date) -> dt.datetime:
    return dt.datetime(end.year, end.month, end.day, LIVE_ENDS_HOUR, LIVE_ENDS_MINUTE, tzinfo=JHB)


def event_still_open(
    start: dt.date,
    end: dt.date,
    result_status: str = "",
    now: dt.datetime | None = None,
    late_days: int = 14,
) -> bool:
    """Keep updating while racing, then while results stay provisional.

    Stops at Final after 18:30 Johannesburg on the last day, or 14 days
    after the event even if the sheet is still marked provisional.
    """
    now = now or dt.datetime.now(JHB)
    status = (result_status or "").strip().lower()
    if now.date() > end + dt.timedelta(days=late_days):
        return False
    if status in {"final", "published final"}:
        return now < event_close_at(end)
    return True


def _paragraph_text(article: dict) -> str:
    parts = []
    for block in article.get("blocks") or []:
        if (block.get("type") or "") == "paragraph" and block.get("text"):
            parts.append(str(block["text"]))
    return "\n".join(parts)


def copy_is_substantial(article: dict) -> bool:
    text = _paragraph_text(article).strip()
    if len(text) >= MIN_COPY_CHARS:
        return True
    low = text.lower()
    if any(low.startswith(m) or m in low[:80] for m in BRIEF_MARKERS) and len(text) < MIN_COPY_CHARS:
        return False
    return len(text) >= 120 and "http" in json.dumps(article.get("sources") or [])


def would_thin_copy(existing: dict, incoming: dict) -> bool:
    old = _paragraph_text(existing)
    new = _paragraph_text(incoming)
    if copy_is_substantial(existing) and len(new) < max(MIN_COPY_CHARS, int(len(old) * 0.6)):
        return True
    old_imgs = {b.get("url") for b in (existing.get("blocks") or []) if b.get("type") == "image" and b.get("url")}
    new_imgs = {b.get("url") for b in (incoming.get("blocks") or []) if b.get("type") == "image" and b.get("url")}
    hero = ((existing.get("hero_image") or {}) or {}).get("url")
    if hero:
        old_imgs.add(hero)
    if old_imgs and not (old_imgs & new_imgs) and len(new_imgs) <= 1 and copy_is_substantial(existing):
        return True
    return False


def _results_block(facts: dict) -> dict:
    cols, rows = facts.get("leaderboard") or ([], [])
    return {
        "type": "results",
        "source_event_url": facts.get("url") or "",
        "columns": cols,
        "rows": rows,
        "as_of": facts.get("end") or "",
        "status": facts.get("status") or "",
    }


def merge_article(existing: dict, incoming: dict | None = None, facts: dict | None = None) -> dict:
    """Keep published prose and photos; fold in new results/media only."""
    out = json.loads(json.dumps(existing))
    incoming = incoming or {}
    facts = facts or incoming.get("week_fact") or {}
    media_in = incoming

    if incoming and would_thin_copy(existing, incoming):
        incoming = {}

    if facts:
        out["week_fact"] = {**(out.get("week_fact") or {}), **facts}
        if facts.get("entries"):
            out["entries"] = facts["entries"]
        if facts.get("status"):
            out["result_status"] = facts["status"]

    keep_hero = out.get("hero_image") or {}
    new_hero = incoming.get("hero_image") or {}
    if keep_hero.get("url"):
        out["hero_image"] = keep_hero
    elif new_hero.get("url"):
        out["hero_image"] = new_hero

    old_blocks = list(out.get("blocks") or [])
    para = [b for b in old_blocks if b.get("type") not in {"results"}]
    if copy_is_substantial(existing):
        blocks = para
    else:
        in_para = [b for b in (incoming.get("blocks") or []) if b.get("type") == "paragraph"]
        blocks = para if para else in_para

    seen_img = {b.get("url") for b in blocks if b.get("type") == "image" and b.get("url")}
    hero_url = ((out.get("hero_image") or {}) or {}).get("url")
    if hero_url:
        seen_img.add(hero_url)
    for block in media_in.get("blocks") or []:
        if block.get("type") == "image" and block.get("url") and block["url"] not in seen_img:
            blocks.append(block)
            seen_img.add(block["url"])

    if facts.get("leaderboard"):
        blocks = [b for b in blocks if b.get("type") != "results"]
        blocks.append(_results_block(facts))
    else:
        blocks.extend(b for b in old_blocks if b.get("type") == "results" and b not in blocks)

    out["blocks"] = blocks
    if copy_is_substantial(existing):
        for key in ("headline", "deck", "kicker", "editorial_headline"):
            if existing.get(key):
                out[key] = existing[key]
        out["review_status"] = existing.get("review_status") or out.get("review_status")
        out["ai_writer"] = existing.get("ai_writer") or out.get("ai_writer")
    return out


def merge_media_dir(dest: Path, incoming: Path) -> list[str]:
    """Copy new or larger image files; never delete existing media."""
    added: list[str] = []
    if not incoming.is_dir():
        return added
    dest.mkdir(parents=True, exist_ok=True)
    for src in incoming.iterdir():
        if not src.is_file():
            continue
        target = dest / src.name
        if not target.exists() or src.stat().st_size > target.stat().st_size:
            shutil.copy2(src, target)
            added.append(src.name)
    return added


def snapshot_last_good(issue_dir: Path, last_good_root: Path) -> Path:
    dest = last_good_root / issue_dir.name
    dest.mkdir(parents=True, exist_ok=True)
    if (issue_dir / "index.html").exists():
        shutil.copy2(issue_dir / "index.html", dest / "index.html")
    if (issue_dir / "issue.json").exists():
        shutil.copy2(issue_dir / "issue.json", dest / "issue.json")
    media = issue_dir / "media"
    if media.is_dir():
        (dest / "media").mkdir(exist_ok=True)
        for img in media.iterdir():
            if img.is_file():
                shutil.copy2(img, dest / "media" / img.name)
    return dest


def html_is_thinner(old_html: str, new_html: str) -> bool:
    old_links = old_html.count("href=")
    new_links = new_html.count("href=")
    if old_links >= 40 and new_links < max(20, int(old_links * 0.5)):
        return True
    if len(old_html) >= 200_000 and len(new_html) < int(len(old_html) * 0.7):
        return True
    return False


def restore_last_good(issue_dir: Path, last_good: Path) -> None:
    for name in ("index.html", "issue.json", "cards.json", "edition.pdf"):
        src = last_good / name
        if src.exists():
            shutil.copy2(src, issue_dir / name)
    media = last_good / "media"
    if media.is_dir():
        merge_media_dir(issue_dir / "media", media)


def default_www_root() -> Path:
    return Path(os.environ.get("SAILINGSA_ROUNDUP_ROOT", "/var/www/sailingsa/sailing-roundup"))


def live_window(monday: dt.date) -> tuple[dt.date, dt.date]:
    """Thursday–Sunday programme that reports on this Monday."""
    return monday - dt.timedelta(days=4), monday - dt.timedelta(days=1)


def _as_day(value: Any) -> dt.date | None:
    if isinstance(value, dt.date) and not isinstance(value, dt.datetime):
        return value
    text = str(value or "")[:10]
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        return None


def events_for_live_issue(monday: dt.date, events: list[dict]) -> list[dict]:
    win_s, win_e = live_window(monday)
    out: list[dict] = []
    seen: set[Any] = set()
    for ev in events:
        start = _as_day(ev.get("start_date"))
        end = _as_day(ev.get("end_date")) or start
        if not start or not end:
            continue
        if start > win_e or end < win_s:
            continue
        key = ev.get("regatta_id") or (str(ev.get("event_name") or "").lower(), start.isoformat())
        if key in seen:
            continue
        seen.add(key)
        out.append(ev)
    return out


def copy_score(data: dict) -> int:
    articles = data.get("articles") or []
    text = 0
    imgs = 0
    for article in articles:
        text += len(_paragraph_text(article))
        imgs += sum(1 for b in (article.get("blocks") or []) if b.get("type") == "image")
        if (article.get("hero_image") or {}).get("url"):
            imgs += 1
    return text + imgs * 400


def fattest_issue(paths: list[Path]) -> tuple[dict | None, Path | None]:
    best: dict | None = None
    best_path: Path | None = None
    best_score = -1
    for path in paths:
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        score = copy_score(data)
        if score > best_score:
            best, best_path, best_score = data, path, score
    return best, best_path


def sync_issue_dir(src: Path, dest: Path) -> None:
    """Copy generated HTML/JSON/PDF onto the public issue without deleting media."""
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("index.html", "issue.json", "cards.json", "edition.pdf"):
        file = src / name
        if file.exists():
            shutil.copy2(file, dest / name)
    merge_media_dir(dest / "media", src / "media")


def apply_html_guard(issue_dir: Path, last_good: Path) -> bool:
    """Restore last-good if the new HTML dropped copy or links. True if kept."""
    new = issue_dir / "index.html"
    old = last_good / "index.html"
    if not new.exists() or not old.exists():
        return True
    if html_is_thinner(old.read_text(errors="replace"), new.read_text(errors="replace")):
        restore_last_good(issue_dir, last_good)
        return False
    return True


def results_table_html(facts: dict) -> str:
    cols, rows = facts.get("leaderboard") or ([], [])
    if not cols or not rows:
        return ""
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in cols)
    body = []
    for row in rows:
        body.append("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in row) + "</tr>")
    status = html.escape(str(facts.get("status") or ""))
    label = f"Live standings — {status}" if status else "Live standings"
    return (
        f"<div class='board' id='live-results-{html.escape(str(facts.get('slug') or ''))}'>"
        f"<h3 class='board-label'>{label}</h3>"
        f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"
    )


def upsert_live_results(page: str, article_id: str, table_html: str) -> str:
    """Insert or replace the live standings board without touching desk copy."""
    if not page or not article_id or not table_html:
        return page
    marker = f"live-results-{article_id}"
    existing = re.search(
        rf"<div class='board' id='{re.escape(marker)}'>.*?</div>",
        page,
        flags=re.S,
    )
    if existing:
        return page[: existing.start()] + table_html + page[existing.end() :]
    article = re.search(
        rf"(<article[^>]*\bid=['\"]{re.escape(article_id)}['\"][\s\S]*?)(</article>)",
        page,
    )
    if not article:
        return page
    return page[: article.end(1)] + table_html + page[article.start(2) :]
