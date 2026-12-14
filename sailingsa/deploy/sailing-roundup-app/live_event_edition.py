"""Special Live Event roundup — spanning editions that update in place.

HYC / last week's Monday is never the current landing while a Live Event
Special overlaps today. Same URL stays up; the displayed date is the
Johannesburg update day. When Youth Nationals starts it joins this edition.
When Mirrors end they drop below. The larger live event (entries + media)
owns the hero. Leaderboards update per class as results land.
"""
from __future__ import annotations

import datetime as dt
import html as html_lib
import re
from typing import Any
from zoneinfo import ZoneInfo

JHB = ZoneInfo("Africa/Johannesburg")
LIVE_ENDS_HOUR = 18
LIVE_ENDS_MINUTE = 30

MIRROR_SLUG = "2026-12-13-ldyc-mirror-nationals"
YOUTH_SLUG = "2026-12-16-ldyc-sa-sailing-youth-national-championship"
LIVE_EVENT_SLUGS = frozenset({MIRROR_SLUG, YOUTH_SLUG})


def _as_day(value: Any) -> dt.date | None:
    if isinstance(value, dt.date) and not isinstance(value, dt.datetime):
        return value
    text = str(value or "")[:10]
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        return None


def today_jhb(now: dt.datetime | None = None) -> dt.date:
    return (now or dt.datetime.now(JHB)).date()


def format_update_date(day: dt.date | None = None) -> str:
    day = day or today_jhb()
    return f"{day.day} {day.strftime('%B %Y')}"


def is_live_event_edition(data: dict | None) -> bool:
    if not data:
        return False
    title = str(data.get("title") or "").strip().lower()
    label = str(data.get("edition_label") or "").strip().lower()
    cat = str(data.get("category") or data.get("category_label") or "").strip().lower()
    series = str(data.get("series") or "").strip().lower()
    if title == "live event" or series == "live event" or label == "special":
        return True
    if cat in {"live_event", "live event"}:
        return True
    return bool(data.get("span_start") and data.get("span_end") and title != "weekly roundup")


def live_event_overlaps(
    data: dict,
    today: dt.date | None = None,
) -> bool:
    today = today or today_jhb()
    start = _as_day(data.get("span_start"))
    end = _as_day(data.get("span_end"))
    if not start or not end:
        return is_live_event_edition(data)
    return start - dt.timedelta(days=1) <= today <= end + dt.timedelta(days=1)


def event_close_at(end: dt.date) -> dt.datetime:
    return dt.datetime(end.year, end.month, end.day, LIVE_ENDS_HOUR, LIVE_ENDS_MINUTE, tzinfo=JHB)


def report_has_ended(article: dict, now: dt.datetime | None = None) -> bool:
    now = now or dt.datetime.now(JHB)
    facts = article.get("week_fact") or {}
    end = _as_day(article.get("end_date") or facts.get("end"))
    if not end:
        return False
    status = str(article.get("result_status") or facts.get("status") or "").strip().lower()
    if now >= event_close_at(end):
        return True
    if status in {"final", "published final"} and now.date() > end:
        return True
    return False


def report_entries(article: dict) -> int:
    facts = article.get("week_fact") or {}
    try:
        return int(article.get("entries") or facts.get("entries") or 0)
    except (TypeError, ValueError):
        return 0


def report_has_media(article: dict) -> bool:
    hero = ((article.get("hero_image") or {}) or {}).get("url") or ""
    if hero:
        return True
    for block in article.get("blocks") or []:
        if block.get("type") == "image" and block.get("url"):
            return True
    return False


def sort_live_event_articles(
    articles: list[dict],
    now: dt.datetime | None = None,
) -> list[dict]:
    """Lead stays first. Live/upcoming reports by entries then media; ended drop lower."""
    now = now or dt.datetime.now(JHB)
    lead = [a for a in articles if a.get("type") == "feature"]
    reports = [a for a in articles if a.get("type") != "feature"]

    def key(article: dict) -> tuple:
        ended = 1 if report_has_ended(article, now) else 0
        media = 0 if report_has_media(article) else 1
        return (ended, -report_entries(article), media, str(article.get("id") or ""))

    reports.sort(key=key)
    return lead + reports


def looks_like_results_copy(text: str) -> bool:
    """True when the line is a sailing result, not a list of event names."""
    t = f" {(text or '').lower()} "
    return any(token in t for token in (" day ", "leads", " results", "won ", " winning ", " after "))


def looks_like_event_name_list(text: str) -> bool:
    raw = (text or "").strip()
    if not raw or looks_like_results_copy(raw):
        return False
    return ("," in raw) or (" and " in raw.lower())


def results_editorial_headline(data: dict) -> str:
    """Landing and gold h2: leader + event + day. Never 'Event A, Event B'."""
    articles = data.get("articles") or []
    lead = next((a for a in articles if a.get("type") == "feature"), {})
    existing = str((lead or {}).get("editorial_headline") or "").strip()
    reports = [a for a in articles if a.get("type") == "regatta_report"]
    live_reports = [a for a in reports if not report_has_ended(a)]
    for article in live_reports or reports:
        facts = article.get("week_fact") or {}
        headline = str(article.get("headline") or "").strip()
        winner = str(facts.get("winner") or "").strip()
        title = str(facts.get("title") or headline).strip()
        status = str(article.get("result_status") or facts.get("status") or "")
        if winner and looks_like_results_copy(headline or status):
            day = ""
            match = re.search(r"Day\s+(\d+)", status, re.I)
            if match:
                day = f" after Day {match.group(1)}"
            event = "2026 Mirror Nationals" if "mirror" in title.lower() else title.split(":")[0].strip()
            if event:
                return f"{winner} leads the {event}{day}".strip()
        if looks_like_results_copy(headline):
            return headline
    if existing and not looks_like_event_name_list(existing):
        return existing
    return existing


def edition_headline_html(data: dict) -> str:
    """Linked gold h2 inner HTML for the kept edition page."""
    text = results_editorial_headline(data)
    if not text:
        return ""
    escaped = html_lib.escape(text)
    reports = [a for a in (data.get("articles") or []) if a.get("type") == "regatta_report"]
    pick = next((a for a in reports if str((a.get("week_fact") or {}).get("winner") or "") in text), None)
    winner = str(((pick or {}).get("week_fact") or {}).get("winner") or "").strip()
    slug = str(((pick or {}).get("week_fact") or {}).get("slug") or (pick or {}).get("id") or "").strip()
    if winner:
        sailor = re.sub(r"[^a-z0-9]+", "-", winner.lower()).strip("-")
        escaped = escaped.replace(
            html_lib.escape(winner),
            f'<a href="/sailor/{sailor}">{html_lib.escape(winner)}</a>',
            1,
        )
    if "2026 Mirror Nationals" in text:
        href = f"/regatta/{slug}" if slug.startswith("20") else "/regatta/2026-12-13-ldyc-mirror-nationals"
        escaped = escaped.replace(
            html_lib.escape("2026 Mirror Nationals"),
            f'<a href="{href}">2026 Mirror Nationals</a>',
            1,
        )
    return escaped


def apply_hero_from_lead_report(data: dict) -> dict:
    """Hero follows the first live report with media (larger event once YN is racing).

    Do not overwrite a results headline with a comma-joined event-name list.
    """
    reports = [a for a in (data.get("articles") or []) if a.get("type") == "regatta_report"]
    live_reports = [a for a in reports if not report_has_ended(a)]
    pick = next((a for a in live_reports if report_has_media(a)), None)
    if pick is None:
        pick = next((a for a in reports if report_has_media(a)), None)
    if pick is None:
        return data
    hero = pick.get("hero_image") or {}
    headline = results_editorial_headline(data)
    for article in data.get("articles") or []:
        if article.get("type") == "feature" and hero.get("url"):
            article["hero_image"] = hero
            if headline:
                article["editorial_headline"] = headline
            break
    return data


def stamp_update_date(data: dict, today: dt.date | None = None) -> dict:
    today = today or today_jhb()
    iso = today.isoformat()
    data["updated_at"] = iso
    data["status"] = data.get("status") or "live"
    data["title"] = "Live Event"
    data["edition_label"] = data.get("edition_label") or "Special"
    data["category"] = "live_event"
    data["series"] = "Live Event"
    date_line = format_update_date(today)
    for article in data.get("articles") or []:
        if article.get("type") == "feature":
            article["deck"] = date_line
            article["published_at"] = iso
    return data


def allowed_live_event_slug(slug: str, data: dict | None = None) -> bool:
    return str(slug or "").strip() in LIVE_EVENT_SLUGS


def feed_fields_for_live_event(data: dict, issue: str) -> dict:
    updated = str(data.get("updated_at") or today_jhb().isoformat())[:10]
    articles = data.get("articles") or []
    lead = next((a for a in articles if a.get("type") == "feature"), articles[0] if articles else {})
    headline = results_editorial_headline(data) or str(
        lead.get("editorial_headline") or lead.get("headline") or "Live Event"
    ).strip()
    return {
        "title": "Live Event — Special",
        "headline": headline,
        "source": "Live Event",
        "series": "Live Event",
        "edition_label": data.get("edition_label") or "Special",
        "category": "live_event",
        "category_label": "Live Event",
        "published_at": updated,
        "date_line": (lead.get("deck") if lead else None) or format_update_date(_as_day(updated)),
    }
