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
    """Last Monday always. Coming Monday as soon as this week's events exist.

    Do not wait until Monday morning — a live event or published result for
    that reporting week opens the URL the same day.
    """
    today = today or dt.datetime.now(JHB).date()
    last = today - dt.timedelta(days=today.weekday())
    mondays = [last]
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


_LAUNDRY_MARKERS = (
    "covers more than a week",
    "stays on this url",
    "special live event edition",
    "monday-to-sunday",
    "expands in place",
    "does not invent",
)
_EDITION_HEADLINE_RE = re.compile(
    r'(<h2 class="edition-headline">)([\s\S]*?)(</h2>)',
    re.I,
)


def _paragraph_text(article: dict) -> str:
    parts = []
    for block in article.get("blocks") or []:
        if (block.get("type") or "") == "paragraph" and block.get("text"):
            parts.append(str(block["text"]))
    return "\n".join(parts)


def public_excerpt(text: str) -> str:
    """Drop systems/laundry sentences from feed and latest.json lead copy."""
    chunks = [p.strip() for p in re.split(r"\n+", text or "") if p.strip()]
    kept = []
    for chunk in chunks:
        if any(marker in chunk.lower() for marker in _LAUNDRY_MARKERS):
            sentences = re.split(r"(?<=[.!?])\s+", chunk)
            chunk = " ".join(
                s for s in sentences if not any(marker in s.lower() for marker in _LAUNDRY_MARKERS)
            ).strip()
        if chunk:
            kept.append(chunk)
    return "\n".join(kept)


def unlock_write_text(path: Path, text: str) -> None:
    """Write JSON/HTML even if the live file was `chattr +i` (feed.json was)."""
    try:
        path.write_text(text, encoding="utf-8")
        return
    except PermissionError:
        pass
    try:
        import subprocess
        subprocess.run(["chattr", "-i", str(path)], check=False)
    except OSError:
        pass
    path.write_text(text, encoding="utf-8")


def patch_edition_headline_html(page: str, inner: str) -> str:
    """Replace gold h2 inner HTML only. Never swap the rest of the edition."""
    if not (page or "").strip() or not (inner or "").strip():
        return page
    if not _EDITION_HEADLINE_RE.search(page):
        return page

    def _repl(match: re.Match[str]) -> str:
        if match.group(2) == inner:
            return match.group(0)
        return match.group(1) + inner + match.group(3)

    return _EDITION_HEADLINE_RE.sub(_repl, page, count=1)


def _live_event_edition():
    try:
        import live_event_edition as mod
        return mod
    except ImportError:
        pass
    try:
        from sailingsa.roundup import live_event_edition as mod
        return mod
    except ImportError:
        pass
    import importlib.util
    path = Path(__file__).resolve().parent / "live_event_edition.py"
    spec = importlib.util.spec_from_file_location("sailing_roundup_live_event_edition", path)
    if spec is None or spec.loader is None:
        raise ImportError(str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def patch_kept_edition_copy(issue_dir: Path) -> None:
    """Update editorial_headline + gold h2 on a locked edition. Do not replace the file."""
    json_path = issue_dir / "issue.json"
    html_path = issue_dir / "index.html"
    if not json_path.exists():
        return
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    lee = _live_event_edition()
    edition_headline_html = lee.edition_headline_html
    is_live_event_edition = lee.is_live_event_edition
    results_editorial_headline = lee.results_editorial_headline
    if not is_live_event_edition(data):
        return
    headline = results_editorial_headline(data)
    changed = False
    if headline:
        for article in data.get("articles") or []:
            if article.get("type") == "feature" and article.get("editorial_headline") != headline:
                article["editorial_headline"] = headline
                changed = True
    if changed:
        json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if not html_path.exists():
        return
    inner = edition_headline_html(data)
    page = html_path.read_text(encoding="utf-8", errors="replace")
    patched = patch_edition_headline_html(page, inner)
    if patched != page:
        html_path.write_text(patched, encoding="utf-8")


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


def edition_html_is_kept(html: str) -> bool:
    """True when the page is real published copy and must not be replaced."""
    if not html or len(html) < 2_000:
        return False
    if "Day 1 Results" in html or "Day 2 Results" in html or "Day 3 Results" in html:
        return True
    if html.count('href="/sailor/') >= 3:
        return True
    if len(html) >= 80_000:
        return True
    return False


def incoming_html_may_replace(old_html: str, new_html: str) -> bool:
    """Existing edition HTML is never replaced. Only empty/missing pages may be written.

    New scores and photos are patched in place via upsert_live_results and
    merge_media_dir. A weekly stub, .stage render, or thinner clone cannot
    overwrite a Live Event Special or any other published page.
    """
    if not (old_html or "").strip():
        return bool((new_html or "").strip())
    return False


def snapshot_last_good(issue_dir: Path, last_good_root: Path) -> Path:
    dest = last_good_root / issue_dir.name
    dest.mkdir(parents=True, exist_ok=True)
    src_html = issue_dir / "index.html"
    dest_html = dest / "index.html"
    if src_html.exists():
        old = dest_html.read_text(encoding="utf-8", errors="replace") if dest_html.exists() else ""
        new = src_html.read_text(encoding="utf-8", errors="replace")
        if not dest_html.exists() or not html_is_thinner(old, new):
            shutil.copy2(src_html, dest_html)
    if (issue_dir / "issue.json").exists():
        src_json = issue_dir / "issue.json"
        dest_json = dest / "issue.json"
        if incoming_issue_json_may_replace(dest_json, src_json):
            shutil.copy2(src_json, dest_json)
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
    old_sailors = old_html.count('href="/sailor/')
    new_sailors = new_html.count('href="/sailor/')
    if old_sailors >= 3 and new_sailors < old_sailors:
        return True
    if edition_html_is_kept(old_html) and "Weekly Roundup —" in (new_html or "") and "Day " not in _html_title(new_html):
        return True
    return False


def _html_title(html: str) -> str:
    match = re.search(r"<title>(.*?)</title>", html or "", flags=re.I | re.S)
    return match.group(1) if match else ""


def _json_is_live_event(data: dict) -> bool:
    title = str(data.get("title") or "").strip().lower()
    label = str(data.get("edition_label") or "").strip().lower()
    series = str(data.get("series") or "").strip().lower()
    cat = str(data.get("category") or "").strip().lower()
    if title == "live event" or series == "live event" or label == "special":
        return True
    return cat in {"live_event", "live event"}


def incoming_issue_json_may_replace(dest: Path, src: Path) -> bool:
    """Live Event JSON is never replaced by a weekly/draft rebuild."""
    if not src.exists():
        return False
    if not dest.exists():
        return True
    try:
        current = json.loads(dest.read_text(encoding="utf-8"))
        incoming = json.loads(src.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return False
    if _json_is_live_event(current) and not _json_is_live_event(incoming):
        return False
    return True


def restore_last_good(issue_dir: Path, last_good: Path) -> None:
    for name in ("index.html", "issue.json", "cards.json", "edition.pdf"):
        src = last_good / name
        if src.exists():
            shutil.copy2(src, issue_dir / name)
    media = last_good / "media"
    if media.is_dir():
        merge_media_dir(issue_dir / "media", media)


def restore_missing_media(issue_dir: Path, www: Path | None = None) -> int:
    """If the live issue media folder was wiped, copy photos back from last-good.

    Never replace HTML. Never delete remaining files.
    """
    dest = issue_dir / "media"
    if dest.is_dir() and any(p.is_file() for p in dest.iterdir()):
        return 0
    www = www or default_www_root()
    name = issue_dir.name
    added = 0
    for src in (
        www / ".last-good" / "issues" / name / "media",
        www / ".last-good" / name / "media",
    ):
        if src.is_dir() and any(p.is_file() for p in src.iterdir()):
            added += len(merge_media_dir(dest, src))
            if added:
                break
    return added


def default_www_root() -> Path:
    return Path(os.environ.get("SAILINGSA_ROUNDUP_ROOT", "/var/www/sailingsa/sailing-roundup"))


def live_window(monday: dt.date) -> tuple[dt.date, dt.date]:
    """Week that reports on this Monday: Tuesday through Sunday before it.

    Midweek events (Wednesday USSA, Friday club racing) belong on the coming
    Monday as soon as they start, not only Thu–Sun.
    """
    return monday - dt.timedelta(days=6), monday - dt.timedelta(days=1)


def _as_day(value: Any) -> dt.date | None:
    if isinstance(value, dt.date) and not isinstance(value, dt.datetime):
        return value
    text = str(value or "")[:10]
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        return None


FAKE_WINNERS = {"", "the leader", "leader", "unknown", "n/a", "tba"}


def has_named_winner(facts: dict | None) -> bool:
    """True only when a real helm/crew sits on a published card."""
    facts = facts or {}
    winner = str(facts.get("winner") or facts.get("winner_helm") or "").strip()
    if winner.lower() in FAKE_WINNERS:
        return False
    return True


def _short_venue(name: str) -> str:
    text = (name or "").strip()
    for suffix in (" Yacht Club", " Sports Club", " Aquatic Club", " Club"):
        if text.endswith(suffix):
            return text[: -len(suffix)]
    return text


def club_slug_from_regatta_id(rid: str) -> str:
    parts = str(rid or "").split("-")
    if len(parts) >= 4 and parts[0].isdigit() and len(parts[0]) == 4:
        return parts[3]
    return ""


def live_or_upcoming_headline(ev: dict, today: dt.date | None = None) -> str:
    """Honest live/upcoming title — never 'The leader wins'."""
    today = today or dt.datetime.now(JHB).date()
    title = str(ev.get("event_name") or ev.get("title") or "Regatta").strip()
    venue = _short_venue(
        str(ev.get("club_name") or ev.get("club") or ev.get("host_club") or "").strip()
    )
    start = _as_day(ev.get("start_date") or ev.get("start"))
    end = _as_day(ev.get("end_date") or ev.get("end")) or start
    at = f" at {venue}" if venue else ""
    if start and today < start:
        return f"{title} starts{at}"
    if end and today > end:
        return f"{title}{at}".strip()
    return f"{title} is live{at}"


def article_from_event_meta(issue: str, ev: dict, layout: str = "classic") -> dict:
    """Initial roundup story for a live or upcoming event with no results yet."""
    slug = str(ev.get("regatta_id") or ev.get("id") or "").strip()
    title = str(ev.get("event_name") or ev.get("title") or "Regatta").strip()
    start = str(ev.get("start_date") or ev.get("start") or "")[:10]
    end = str(ev.get("end_date") or ev.get("end") or start)[:10]
    club_slug = str(ev.get("host_club_slug") or club_slug_from_regatta_id(slug) or "").strip()
    club = str(ev.get("club") or ev.get("host_club") or club_slug.upper() or "").strip()
    club_name = str(ev.get("club_name") or club).strip()
    url = f"https://sailingsa.co.za/regatta/{slug}" if slug else "https://sailingsa.co.za/events"
    club_url = f"/club/{club_slug}" if club_slug else ""
    today = dt.datetime.now(JHB).date()
    start_d = _as_day(start)
    started = bool(start_d and today >= start_d)
    headline = live_or_upcoming_headline(
        {"event_name": title, "club_name": club_name, "start_date": start, "end_date": end},
        today,
    )
    if started:
        body = (
            f"The {title} is live at {club_name or 'the host club'} from {start} to {end}."
        )
    else:
        body = (
            f"{title} starts at {club_name or 'the host club'} on {start}."
        )
    return {
        "id": slug or f"event-{issue}",
        "type": "regatta_report",
        "headline": headline,
        "deck": f"{title} @ {club_name}" + (f" · {start}–{end}" if start else ""),
        "byline": "SailingSA",
        "kicker": f"REGATTA  ·  {club}",
        "published_at": issue,
        "event_id": slug,
        "layout": layout,
        "hero_image": ev.get("hero_image") or None,
        "blocks": [{"type": "paragraph", "text": body}],
        "sources": [url],
        "review_status": "live",
        "club": club,
        "club_name": club_name,
        "host_club_slug": club_slug,
        "start_date": start,
        "end_date": end,
        "entries": int(ev.get("entries") or 0),
        "result_status": "Live" if started else "Upcoming",
        "week_fact": {
            "slug": slug,
            "title": title,
            "club": club,
            "club_name": club_name,
            "host_club_slug": club_slug,
            "start": start,
            "end": end,
            "entries": int(ev.get("entries") or 0),
            "races": int(ev.get("races_sailed") or ev.get("races") or 0),
            "status": "Live" if started else "Upcoming",
            "winner": "",
            "url": url,
        },
        "club_url": club_url,
    }


def weekend_lead_article(issue: str, events: list[dict], articles: list[dict]) -> dict:
    """Lead for an in-progress week. Names every event; no fake winners."""
    names = []
    for ev in events:
        title = str(ev.get("event_name") or ev.get("title") or "").strip()
        if title and title not in names:
            names.append(title)
    for article in articles:
        if article.get("type") == "regatta_report" and article.get("headline"):
            title = str((article.get("week_fact") or {}).get("title") or "")
            if title and title not in names:
                names.append(title)
    if len(names) >= 2:
        headline = ", ".join(names[:6])
    elif names:
        headline = names[0]
    else:
        headline = "Weekly Roundup"
    bits = []
    for article in articles:
        if article.get("type") != "regatta_report":
            continue
        text = _paragraph_text(article).split(". ")[0].strip()
        if text:
            bits.append(text.rstrip(".") + ".")
    dates = sorted(
        {str(ev.get("start_date") or "")[:10] for ev in events if ev.get("start_date")}
        | {str(ev.get("end_date") or "")[:10] for ev in events if ev.get("end_date")}
    )
    deck = ""
    if dates:
        start_d = _as_day(dates[0])
        end_d = _as_day(dates[-1])
        if start_d and end_d:
            if start_d.month == end_d.month:
                deck = f"{start_d.day}–{end_d.day} {end_d.strftime('%B %Y')}"
            else:
                deck = f"{start_d.strftime('%-d %B')}–{end_d.strftime('%-d %B %Y')}"
    hero = None
    for article in articles:
        if (article.get("hero_image") or {}).get("url"):
            hero = article.get("hero_image")
            break
    return {
        "id": f"sailing-{issue}",
        "type": "feature",
        "headline": "Weekly Roundup",
        "editorial_headline": headline,
        "deck": deck or issue,
        "byline": "SailingSA",
        "kicker": "",
        "published_at": issue,
        "event_id": f"sailing-{issue}",
        "layout": "lead",
        "hero_image": hero,
        "blocks": [{"type": "paragraph", "text": p} for p in bits[:6]],
        "sources": ["https://sailingsa.co.za/api/events"],
        "review_status": "live",
    }


PUBLIC_BASE = "https://sailingsa.co.za/sailing-roundup"


def current_issue_id(today: dt.date | None = None, www: Path | None = None) -> str | None:
    """Coming Monday if that folder exists, else last Monday."""
    www = www or default_www_root()
    for monday in reversed(issue_mondays_now(today)):
        folder = www / "issues" / monday.isoformat()
        if (folder / "index.html").exists() and (folder / "issue.json").exists():
            return monday.isoformat()
    return None


def edition_ready_for_landing(data: dict, issue_dir: Path | None = None) -> bool:
    """Landing only. Live Event Special is current while it spans today.

    Weekly editions still need a named result. Last week's HYC card is never
    current while a spanning Live Event is open.
    """
    try:
        from live_event_edition import is_live_event_edition, live_event_overlaps
    except ImportError:
        from sailingsa.roundup.live_event_edition import is_live_event_edition, live_event_overlaps
    if is_live_event_edition(data) and live_event_overlaps(data):
        return True
    for article in data.get("articles") or []:
        if has_named_winner(article.get("week_fact") or {}):
            return True
    return False


def _scan_live_event_issue(today: dt.date | None, www: Path) -> str | None:
    try:
        from live_event_edition import is_live_event_edition, live_event_overlaps
    except ImportError:
        from sailingsa.roundup.live_event_edition import is_live_event_edition, live_event_overlaps
    issues = www / "issues"
    if not issues.is_dir():
        return None
    marked: list[Path] = []
    mondays: list[Path] = []
    for monday in reversed(issue_mondays_now(today)):
        mondays.append(issues / monday.isoformat())
    try:
        for folder in issues.iterdir():
            if not folder.is_dir():
                continue
            if (folder / ".live-event").exists() or (folder / ".desk-lock").exists():
                marked.append(folder)
    except OSError:
        pass
    seen: set[str] = set()
    for folder in marked + mondays:
        name = folder.name
        if name in seen:
            continue
        seen.add(name)
        path = folder / "issue.json"
        if not path.exists() or not (folder / "index.html").exists():
            continue
        try:
            data = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if is_live_event_edition(data) and live_event_overlaps(data, today):
            return name
    return None


def landing_issue_id(today: dt.date | None = None, www: Path | None = None) -> str | None:
    """Landing shows the Live Event Special while it is current, else newest weekly with results."""
    www = www or default_www_root()
    live = _scan_live_event_issue(today, www)
    if live:
        return live
    for monday in reversed(issue_mondays_now(today)):
        folder = www / "issues" / monday.isoformat()
        path = folder / "issue.json"
        if not path.exists() or not (folder / "index.html").exists():
            continue
        try:
            data = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if edition_ready_for_landing(data, folder):
            return monday.isoformat()
    return None


def media_file_exists(issue_dir: Path | None, url: str) -> bool:
    """True when the hero/media file is actually on disk next to the issue."""
    url = (url or "").strip()
    if not url or issue_dir is None:
        return False
    rel = url
    marker = "/sailing-roundup/issues/"
    if marker in url:
        rest = url.split(marker, 1)[1]
        parts = rest.split("/", 1)
        rel = parts[1] if len(parts) > 1 else rest
    elif url.startswith("http"):
        rel = url.rsplit("/", 1)[-1]
    path = Path(rel)
    if path.is_absolute():
        return path.exists()
    return (issue_dir / rel).exists()


def point_latest_dir(www: Path, issue: str) -> None:
    """Make /sailing-roundup/latest/ the landing edition, not the coming Monday stub."""
    src = www / "issues" / issue
    dest = www / "latest"
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("index.html", "edition.pdf"):
        file = src / name
        if file.exists():
            shutil.copy2(file, dest / name)
    if (src / "media").is_dir():
        merge_media_dir(dest / "media", src / "media")


def _feed_item_from_issue(issue: str, data: dict, www: Path) -> dict:
    articles = data.get("articles") or []
    lead = next((a for a in articles if a.get("type") == "feature"), articles[0] if articles else {})
    reports = [a for a in articles if a.get("type") == "regatta_report"]
    names = []
    for article in reports:
        title = str((article.get("week_fact") or {}).get("title") or "").strip()
        if not title:
            title = str(article.get("headline") or "").strip()
        if title and title not in names:
            names.append(title)
    headline = (lead.get("editorial_headline") or "").strip()
    if not headline:
        headline = ", ".join(names) if names else str(data.get("title") or "Weekly Roundup")
    excerpt = public_excerpt(
        _paragraph_text(lead) or _paragraph_text(reports[0] if reports else {})
    )
    hero = ""
    caption = ""
    issue_dir = www / "issues" / issue
    for article in reports + [lead]:
        img = (article.get("hero_image") or {}) or {}
        url = img.get("url") or ""
        if url and media_file_exists(issue_dir, url):
            hero = url if url.startswith("http") else f"{PUBLIC_BASE}/issues/{issue}/{url}"
            caption = img.get("caption") or ""
            break
        for block in article.get("blocks") or []:
            if block.get("type") == "image" and block.get("url"):
                url = block["url"]
                if not media_file_exists(issue_dir, url):
                    continue
                hero = url if url.startswith("http") else f"{PUBLIC_BASE}/issues/{issue}/{url}"
                caption = block.get("caption") or ""
                break
        if hero:
            break
    item = {
        "title": f"{data.get('title') or 'Weekly Roundup'} — {issue}",
        "headline": headline,
        "url": f"{PUBLIC_BASE}/issues/{issue}/",
        "excerpt": excerpt,
        "published_at": issue,
        "image": hero,
        "image_caption": caption,
        "source": "Weekly Roundup",
        "category": "weekend_roundup",
        "pdf": f"{PUBLIC_BASE}/issues/{issue}/edition.pdf",
    }
    try:
        from live_event_edition import feed_fields_for_live_event, is_live_event_edition
    except ImportError:
        from sailingsa.roundup.live_event_edition import feed_fields_for_live_event, is_live_event_edition
    if is_live_event_edition(data):
        item.update(feed_fields_for_live_event(data, issue))
        if hero:
            item["image"] = hero
        if caption:
            item["image_caption"] = caption
        item["excerpt"] = excerpt
        item["url"] = f"{PUBLIC_BASE}/issues/{issue}/"
        item["pdf"] = f"{PUBLIC_BASE}/issues/{issue}/edition.pdf"
    return item


def latest_payload(issue: str, data: dict, www: Path) -> dict:
    feed = _feed_item_from_issue(issue, data, www)
    articles = data.get("articles") or []
    issue_dir = www / "issues" / issue
    cards = []
    for article in articles:
        if article.get("type") != "regatta_report":
            continue
        hero = ((article.get("hero_image") or {}) or {}).get("url") or ""
        if hero and not media_file_exists(issue_dir, hero):
            hero = ""
        if hero and not hero.startswith("http"):
            hero = f"{PUBLIC_BASE}/issues/{issue}/{hero}"
        cards.append(
            {
                "id": article.get("id"),
                "headline": article.get("headline") or "",
                "deck": article.get("deck") or "",
                "kicker": article.get("kicker") or "",
                "image": hero,
                "url": f"issues/{issue}/#{article.get('id')}",
            }
        )
    payload = {
        "issue_id": issue,
        "title": data.get("title") or "Weekly Roundup",
        "headline": feed["headline"],
        "edition_date": issue,
        "date_line": (articles[0].get("deck") if articles else issue),
        "articles": len(articles),
        "lead": feed["excerpt"],
        "html": f"issues/{issue}/",
        "pdf": f"issues/{issue}/edition.pdf",
        "json": f"issues/{issue}/issue.json",
        "hero": feed["image"],
        "image_caption": feed.get("image_caption") or "",
        "cards": cards,
    }
    if feed.get("series") == "Live Event":
        payload["title"] = "Live Event"
        payload["edition_label"] = feed.get("edition_label") or "Special"
        payload["edition_date"] = feed.get("published_at") or issue
        payload["date_line"] = feed.get("date_line") or payload["date_line"]
        payload["series"] = "Live Event"
        payload["category"] = "live_event"
    return payload


def promote_current_roundup(www: Path | None = None, today: dt.date | None = None) -> dict | None:
    """Point latest.json and feed.json[0] at a landing-ready edition.

    An in-progress Monday URL can exist with no photos and no results.
    Do not put that empty card on the homepage. Keep last week's roundup
    there until this week has that event's own photo or published results.
    """
    www = Path(www or default_www_root())
    issue = landing_issue_id(today=today, www=www)
    if not issue:
        return None
    data = json.loads((www / "issues" / issue / "issue.json").read_text())
    restore_missing_media(www / "issues" / issue, www)
    patch_kept_edition_copy(www / "issues" / issue)
    try:
        data = json.loads((www / "issues" / issue / "issue.json").read_text())
    except (OSError, json.JSONDecodeError):
        pass
    latest = latest_payload(issue, data, www)
    (www / "latest.json").write_text(json.dumps(latest, indent=2, ensure_ascii=False))
    point_latest_dir(www, issue)
    feed_path = www / "feed.json"
    try:
        feed = json.loads(feed_path.read_text()) if feed_path.exists() else []
        if not isinstance(feed, list):
            feed = []
    except (OSError, json.JSONDecodeError):
        feed = []
    item = _feed_item_from_issue(issue, data, www)
    url = item["url"]
    drop = {url}
    mondays = issue_mondays_now(today)
    try:
        from live_event_edition import is_live_event_edition
    except ImportError:
        from sailingsa.roundup.live_event_edition import is_live_event_edition
    live_now = is_live_event_edition(data)
    if len(mondays) > 1:
        coming = mondays[-1].isoformat()
        if coming != issue and not live_now:
            drop.add(f"{PUBLIC_BASE}/issues/{coming}/")
    feed = [row for row in feed if (row or {}).get("url") not in drop]
    feed.insert(0, item)
    unlock_write_text(feed_path, json.dumps(feed, indent=2, ensure_ascii=False) + "\n")
    cards_path = www / "cards.json"
    try:
        cards = json.loads(cards_path.read_text()) if cards_path.exists() else {}
    except (OSError, json.JSONDecodeError):
        cards = {}
    if isinstance(cards, dict) and isinstance(cards.get("issues"), list):
        drop_ids = set()
        if len(mondays) > 1:
            coming = mondays[-1].isoformat()
            if coming != issue:
                drop_ids.add(coming)
        cards["issues"] = [
            row for row in cards["issues"]
            if (row or {}).get("issue_id") not in drop_ids
        ]
        cards_path.write_text(json.dumps(cards, indent=2, ensure_ascii=False))
    return latest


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


def copy_score(data: dict, issue_dir: Path | None = None) -> int:
    articles = data.get("articles") or []
    text = 0
    imgs = 0
    for article in articles:
        text += len(_paragraph_text(article))
        for block in article.get("blocks") or []:
            if block.get("type") == "image" and block.get("url"):
                if issue_dir is None or media_file_exists(issue_dir, block.get("url") or ""):
                    imgs += 1
        hero_url = ((article.get("hero_image") or {}) or {}).get("url") or ""
        if hero_url and (issue_dir is None or media_file_exists(issue_dir, hero_url)):
            imgs += 1
    return text + imgs * 400


def fattest_issue(paths: list[Path]) -> tuple[dict | None, Path | None]:
    try:
        from live_event_edition import is_live_event_edition
    except ImportError:
        from sailingsa.roundup.live_event_edition import is_live_event_edition
    best: dict | None = None
    best_path: Path | None = None
    best_score = -1
    live_best: dict | None = None
    live_path: Path | None = None
    live_score = -1
    for path in paths:
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        score = copy_score(data, path.parent)
        if is_live_event_edition(data) and score > live_score:
            live_best, live_path, live_score = data, path, score
        if score > best_score:
            best, best_path, best_score = data, path, score
    if live_best is not None:
        return live_best, live_path
    return best, best_path


def sync_issue_dir(src: Path, dest: Path) -> None:
    """Copy new files onto the public issue. Never replace existing edition HTML.

    Media is merged (new or larger files only). JSON/PDF/cards may update.
    Live Event issue.json cannot be replaced by a weekly draft.
    """
    dest.mkdir(parents=True, exist_ok=True)
    src_html = src / "index.html"
    dest_html = dest / "index.html"
    if src_html.exists() and incoming_html_may_replace(
        dest_html.read_text(encoding="utf-8", errors="replace") if dest_html.exists() else "",
        src_html.read_text(encoding="utf-8", errors="replace"),
    ):
        shutil.copy2(src_html, dest_html)
    src_json = src / "issue.json"
    dest_json = dest / "issue.json"
    if src_json.exists() and incoming_issue_json_may_replace(dest_json, src_json):
        shutil.copy2(src_json, dest_json)
    for name in ("cards.json", "edition.pdf"):
        file = src / name
        if file.exists():
            shutil.copy2(file, dest / name)
    merge_media_dir(dest / "media", src / "media")
    patch_kept_edition_copy(dest)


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


def _leaderboard_rows(facts: dict) -> tuple[list, list]:
    raw = facts.get("leaderboard") or ([], [])
    if isinstance(raw, dict):
        cols = list(raw.get("columns") or raw.get("cols") or [])
        rows = list(raw.get("rows") or [])
    elif isinstance(raw, (list, tuple)) and len(raw) == 2 and isinstance(raw[0], (list, tuple)):
        cols, rows = list(raw[0] or []), list(raw[1] or [])
    else:
        return [], []
    filled = [row for row in rows if any(str(c).strip() for c in (row or []))]
    return cols, filled


def results_table_html(facts: dict) -> str:
    cols, rows = _leaderboard_rows(facts)
    if not cols or not rows:
        return ""
    status = str(facts.get("status") or "").strip().lower()
    if status in {"upcoming", "scheduled"}:
        return ""
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in cols)
    body = []
    for row in rows:
        body.append("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in row) + "</tr>")
    klass = str(facts.get("class_name") or facts.get("class") or facts.get("title") or "").strip()
    entries = facts.get("entries")
    if klass and entries:
        label = html.escape(f"{klass} · {entries} entries")
    elif klass:
        label = html.escape(klass)
    else:
        label = "Results"
    return (
        f"<div class='board' id='live-results-{html.escape(str(facts.get('slug') or ''))}'>"
        f"<h3 class='board-label'>{label}</h3>"
        f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"
    )


def upsert_live_results(page: str, article_id: str, table_html: str) -> str:
    """Insert or replace the live standings board without duplicating a class board."""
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
    chunk = article.group(1)
    if re.search(r"<div class=['\"]board['\"]", chunk):
        return page
    return page[: article.end(1)] + table_html + page[article.start(2) :]
