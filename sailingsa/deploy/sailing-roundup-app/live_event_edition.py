"""Special Live Event roundup — spanning editions that update in place.

HYC / last week's Monday is never the current landing while a Live Event
Special overlaps today. Same URL stays up; the displayed date is the
Johannesburg update day. When Youth Nationals starts it joins this edition.
When Mirrors end they drop below. The larger live event (entries + media)
owns the hero. Leaderboards update per class as results land.
"""
from __future__ import annotations

import datetime as dt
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


def apply_hero_from_lead_report(data: dict) -> dict:
    """Hero follows the first live report with media (larger event once YN is racing)."""
    reports = [a for a in (data.get("articles") or []) if a.get("type") == "regatta_report"]
    live_reports = [a for a in reports if not report_has_ended(a)]
    pick = next((a for a in live_reports if report_has_media(a)), None)
    if pick is None:
        pick = next((a for a in reports if report_has_media(a)), None)
    if pick is None:
        return data
    hero = pick.get("hero_image") or {}
    for article in data.get("articles") or []:
        if article.get("type") == "feature" and hero.get("url"):
            article["hero_image"] = hero
            names = []
            for report in live_reports or reports:
                title = str((report.get("week_fact") or {}).get("title") or "")
                if not title:
                    title = str(report.get("headline") or "").split(":")[0].strip()
                if title and title not in names:
                    names.append(title)
            if names:
                article["editorial_headline"] = ", ".join(names[:6])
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
    slug = str(slug or "").strip()
    if slug in LIVE_EVENT_SLUGS:
        return True
    if not data:
        return False
    existing = {
        str(a.get("id") or a.get("event_id") or "")
        for a in data.get("articles") or []
    }
    return slug in existing and not slug.startswith("weekend-") and not slug.startswith("sailing-")


def feed_fields_for_live_event(data: dict, issue: str) -> dict:
    updated = str(data.get("updated_at") or today_jhb().isoformat())[:10]
    articles = data.get("articles") or []
    lead = next((a for a in articles if a.get("type") == "feature"), articles[0] if articles else {})
    headline = str(lead.get("editorial_headline") or lead.get("headline") or "Live Event").strip()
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
