"""Server HTML Google needs for live results — not a JS empty shell.

Titles, crawlable roundup links, SportsEvent performers, SSR podium, and
short-lived cache headers. The 2026-12-14 slug stays the reporting Monday;
visible dates are the race day (13 Dec for Day 1).
"""
from __future__ import annotations

import html as html_module
import json
import re
from datetime import date, datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

SAST = ZoneInfo("Africa/Johannesburg")
SITE = "https://sailingsa.co.za"
MIRROR_RID = "2026-12-13-ldyc-mirror-nationals"
MIRROR_ROUNDUP = f"{SITE}/sailing-roundup/issues/2026-12-14/"

_WEB_CANDIDATES = (
    Path("/var/www/sailingsa"),
    Path(__file__).resolve().parents[2],
    Path(__file__).resolve().parents[2] / "sailingsa" / "frontend",
)


def _now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(SAST)
    if now.tzinfo is None:
        return now.replace(tzinfo=SAST)
    return now.astimezone(SAST)


def _as_date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raw = str(value)[:10]
    if len(raw) != 10:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _as_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=SAST)
        return value.astimezone(SAST)
    raw = str(value).strip()
    if not raw:
        return None
    try:
        if len(raw) >= 19 and ("T" in raw[:20] or raw[10] == " "):
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00").replace(" ", "T", 1))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=SAST)
            return parsed.astimezone(SAST)
        if len(raw) >= 10:
            return datetime.fromisoformat(raw[:10] + "T12:00:00").replace(tzinfo=SAST)
    except ValueError:
        return None
    return None


def live_day_number(start_date: Any, now: datetime | None = None, as_at_time: Any = None) -> int:
    """Day N follows the last published scores, not the wall clock after midnight."""
    start = _as_date(start_date)
    if start is None:
        return 1
    score_day = _as_date(as_at_time)
    clock_day = _now(now).date()
    day = score_day or clock_day
    if score_day is not None and clock_day > score_day:
        day = score_day
    return max(1, (day - start).days + 1)


def _results_day(start_date: Any, as_at_time: Any = None, now: datetime | None = None) -> date:
    return _as_date(as_at_time) or _as_date(start_date) or _now(now).date()


def _fmt_day(d: date) -> str:
    return f"{d.day} {d.strftime('%b %Y')}"


def _venue_bits(host_club: str, venue: str, province: str, regatta_id: str) -> tuple[str, str, str]:
    """club, place, locality for titles and JSON-LD. No repeated club names."""
    club = (host_club or "").strip()
    place = (venue or "").strip()
    locality = (province or "").strip()
    rid = str(regatta_id or "").lower()
    blob = f"{club} {place} {rid}".lower()
    if place and club and place.lower() in club.lower():
        place = ""
    if "ldyc" in rid or "deneys" in blob or "vaal" in blob:
        if "lake deneys" not in (club or "").lower():
            club = "Lake Deneys Yacht Club"
        elif club.lower().startswith("ldyc"):
            club = "Lake Deneys Yacht Club"
        if "vaal" not in f"{club} {place}".lower():
            place = "Vaal Dam"
        if "deneysville" not in locality.lower():
            locality = "Deneysville"
    return club, place, locality


def has_race_scores(fleets: Any) -> bool:
    for fleet in fleets or []:
        for row in (fleet or {}).get("rows") or []:
            scores = row.get("race_scores")
            if isinstance(scores, dict) and any(str(v).strip() for v in scores.values()):
                return True
            if isinstance(scores, str) and scores.strip() not in ("", "{}", "null"):
                return True
            if row.get("nett") not in (None, "", 0, "0"):
                try:
                    if float(row.get("nett")) > 0:
                        return True
                except (TypeError, ValueError):
                    if str(row.get("nett")).strip():
                        return True
    return False


def podium_rows(fleets: Any, limit: int = 3) -> list[dict]:
    found: list[dict] = []
    for fleet in fleets or []:
        for row in (fleet or {}).get("rows") or []:
            try:
                rank = int(row.get("rank"))
            except (TypeError, ValueError):
                continue
            if rank < 1 or rank > limit:
                continue
            scores = row.get("race_scores")
            scored = bool(scores) or row.get("nett") not in (None, "", 0, "0")
            if not scored:
                continue
            found.append(row)
    found.sort(key=lambda r: int(r.get("rank") or 99))
    seen: set[int] = set()
    out: list[dict] = []
    for row in found:
        rank = int(row.get("rank") or 0)
        if rank in seen:
            continue
        seen.add(rank)
        out.append(row)
        if len(out) >= limit:
            break
    return out


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").strip().lower()).strip("-")
    return s


def _sailor_href(row: dict) -> str:
    slug = str(row.get("helm_slug") or "").strip()
    if slug:
        return f"/sailor/{slug}"
    name = str(row.get("helm_name") or "").strip()
    if name:
        return f"/sailor/{_slug(name)}"
    return ""


def page_title(
    display_name: str,
    start_date: Any,
    host_club: str,
    venue: str,
    province: str,
    regatta_id: str,
    now: datetime | None = None,
    as_at_time: Any = None,
) -> str:
    name = (display_name or "Regatta").strip()
    day_n = live_day_number(start_date, now, as_at_time)
    shown = _results_day(start_date, as_at_time, now)
    club, place, _loc = _venue_bits(host_club, venue, province, regatta_id)
    loc = ", ".join(p for p in (club, place) if p)
    return f"{name} Day {day_n} Results ({_fmt_day(shown)}) – {loc} | SailingSA"


def visible_h1(
    display_name: str,
    start_date: Any,
    now: datetime | None = None,
    as_at_time: Any = None,
) -> str:
    name = (display_name or "Regatta").strip()
    return f"{name} Day {live_day_number(start_date, now, as_at_time)} Results"


def page_description(
    display_name: str,
    start_date: Any,
    host_club: str,
    venue: str,
    province: str,
    regatta_id: str,
    fleets: Any,
    as_at_time: Any = None,
    now: datetime | None = None,
) -> str:
    name = (display_name or "Regatta").strip()
    day_n = live_day_number(start_date, now, as_at_time)
    shown = _results_day(start_date, as_at_time, now)
    club, place, loc = _venue_bits(host_club, venue, province, regatta_id)
    board = podium_rows(fleets)
    names = ", ".join(str(r.get("helm_name") or "").strip() for r in board if r.get("helm_name"))
    as_at = ""
    dt = _as_dt(as_at_time)
    if dt:
        as_at = dt.strftime(" Results as at %d %b %Y at %H:%M SAST.")
    loc_txt = ", ".join(p for p in (club, loc, place) if p)
    lead = f"{name} Day {day_n} results ({_fmt_day(shown)}) at {loc_txt}."
    if names:
        lead += f" Podium: {names}."
    return (lead + as_at).strip()


def _person_ld(row: dict) -> dict:
    name = str(row.get("helm_name") or "").strip()
    href = _sailor_href(row)
    person: dict[str, Any] = {"@type": "Person", "name": name or "Sailor"}
    if href:
        person["url"] = SITE + href
    return person


def enrich_sports_event(
    json_ld: dict,
    *,
    display_name: str,
    start_date: Any,
    end_date: Any,
    host_club: str,
    venue: str,
    province: str,
    regatta_id: str,
    fleets: Any,
    as_at_time: Any = None,
    canonical_url: str = "",
) -> dict:
    out = dict(json_ld or {})
    out["@context"] = "https://schema.org"
    out["@type"] = "SportsEvent"
    out["name"] = display_name or out.get("name") or "Regatta"
    out["sport"] = "Sailing"
    club, place, locality = _venue_bits(host_club, venue, province, regatta_id)
    start = _as_date(start_date)
    end = _as_date(end_date) or start
    if start:
        out["startDate"] = start.isoformat()
    if end:
        out["endDate"] = end.isoformat()
    as_dt = _as_dt(as_at_time)
    if as_dt:
        out["dateModified"] = as_dt.isoformat(timespec="seconds")
    if canonical_url:
        out["url"] = canonical_url
    address = {"@type": "PostalAddress", "addressCountry": "ZA"}
    if locality:
        address["addressLocality"] = locality
    if "free state" in (province or "").lower() or locality == "Deneysville":
        address["addressRegion"] = "Free State"
    loc_name = club
    if place and place.lower() not in loc_name.lower():
        loc_name = f"{club}, {place}"
    out["location"] = {"@type": "Place", "name": loc_name, "address": address}
    board = podium_rows(fleets)
    if board:
        out["performer"] = [_person_ld(row) for row in board if row.get("helm_name")]
        out["description"] = page_description(
            display_name, start_date, host_club, venue, province, regatta_id, fleets, as_at_time
        )
    out.setdefault("offers", {"@type": "Offer", "url": canonical_url or out.get("url") or SITE, "availability": "https://schema.org/InStock"})
    return out


def overlay_pass_b(
    bits: dict | None,
    *,
    display_name: str,
    start_date: Any,
    end_date: Any,
    as_at_time: Any,
    fleets: Any,
    host_club: str,
    venue: str,
    province: str,
    canonical_url: str,
    regatta_id: str,
) -> dict:
    out = dict(bits or {})
    if not has_race_scores(fleets):
        return out
    out["title"] = page_title(
        display_name, start_date, host_club, venue, province, regatta_id, as_at_time=as_at_time
    )
    out["h1"] = visible_h1(display_name, start_date, as_at_time=as_at_time)
    out["description"] = page_description(
        display_name, start_date, host_club, venue, province, regatta_id, fleets, as_at_time
    )
    ld = {}
    raw = out.get("json_ld_html") or ""
    m = re.search(r"<script type=\"application/ld\+json\">(.*?)</script>", raw, re.S)
    if m:
        try:
            ld = json.loads(m.group(1))
        except json.JSONDecodeError:
            ld = {}
    ld = enrich_sports_event(
        ld,
        display_name=display_name,
        start_date=start_date,
        end_date=end_date,
        host_club=host_club,
        venue=venue,
        province=province,
        regatta_id=regatta_id,
        fleets=fleets,
        as_at_time=as_at_time,
        canonical_url=canonical_url,
    )
    out["json_ld_html"] = f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>'
    return out


def _row_html(row: dict) -> str:
    rank = int(row.get("rank") or 0)
    name = html_module.escape(str(row.get("helm_name") or "").strip())
    href = _sailor_href(row)
    people = f'<a class="class-link-valid" href="{html_module.escape(href, quote=True)}">{name}</a>' if href else name
    boat = html_module.escape(str(row.get("boat_name") or "").strip())
    sail = html_module.escape(str(row.get("sail_number") or "").strip())
    club = html_module.escape(str(row.get("club") or "").strip())
    nett = html_module.escape(str(row.get("nett") or "").strip())
    parts = [f'<span class="midmar-lb-rank">{rank}{"st" if rank == 1 else "nd" if rank == 2 else "rd"}</span>']
    if nett:
        parts.append(f'<span class="midmar-lb-nett">{nett}</span>')
    if boat:
        parts.append(f'<span class="midmar-lb-boat">{boat}</span>')
    if sail:
        parts.append(f'<span class="midmar-lb-sail">{sail}</span>')
    if club:
        parts.append(f'<span class="midmar-lb-club">{club}</span>')
    parts.append(f'<span class="midmar-lb-people">{people}</span>')
    inner = "".join(parts)
    return f'<div class="midmar-lb-row" data-rank="{rank}">{inner}</div>'


def ssr_leaderboard_html(regatta_id: str, fleets: Any, as_at_time: Any = None) -> str:
    rid = html_module.escape(str(regatta_id or ""), quote=True)
    board = podium_rows(fleets)
    if board:
        inner = "".join(_row_html(row) for row in board)
        note = "Full Results sheet below on page"
        dt = _as_dt(as_at_time)
        if dt:
            note = f"Results as at {dt.strftime('%d %b %Y at %H:%M')} · full sheet below"
    else:
        inner = '<p class="midmar-lb-empty">Waiting for race scores</p>'
        note = "Full Results sheet below on page"
    return (
        f'<section id="midmar-leaderboard" class="card midmar-lb" aria-label="Leader Board" data-regatta-id="{rid}">'
        f'<h2 class="section-title">Leader Board</h2>'
        f'<p class="midmar-lb-sheet-note">{html_module.escape(note)}</p>'
        f'<div class="midmar-lb-list" data-mm-lb-list>{inner}</div></section>'
    )


def find_roundup_href(regatta_id: str, web_root: Path | None = None) -> str:
    rid = str(regatta_id or "").strip()
    if rid == MIRROR_RID:
        return "/sailing-roundup/issues/2026-12-14/"
    roots = [web_root] if web_root else list(_WEB_CANDIDATES)
    needle = rid.encode("utf-8") if rid else b""
    for root in roots:
        if not root:
            continue
        issues = root / "sailing-roundup" / "issues"
        if not issues.is_dir():
            continue
        for path in sorted(issues.glob("????-??-??/index.html"), reverse=True):
            try:
                if needle and needle in path.read_bytes():
                    return f"/sailing-roundup/issues/{path.parent.name}/"
            except OSError:
                continue
    return ""


def roundup_link_html(regatta_id: str, *, label: str = "", web_root: Path | None = None) -> str:
    href = find_roundup_href(regatta_id, web_root)
    if not href:
        return ""
    text = label or "Live Event Special — Day 1 results"
    return (
        f'<p class="card" id="ssa-live-roundup-link">'
        f'<a href="{html_module.escape(href, quote=True)}">{html_module.escape(text)}</a></p>'
    )


def homepage_live_news_html(items: list[dict]) -> str:
    if not items:
        return ""
    links = []
    for item in items[:4]:
        href = html_module.escape(str(item.get("url") or ""), quote=True)
        headline = html_module.escape(str(item.get("headline") or item.get("title") or "Sailing news"))
        if not href:
            continue
        links.append(f'<a href="{href}">{headline}</a>')
    if not links:
        return ""
    joined = " · ".join(links)
    return f'<!-- SSA_HOME_LIVE_NEWS --><p id="ssa-home-live-news">{joined}</p><!-- /SSA_HOME_LIVE_NEWS -->'


def html_cache_headers(as_at_time: Any = None) -> dict[str, str]:
    dt = _as_dt(as_at_time) or _now()
    utc = dt.astimezone(timezone.utc)
    return {
        "Cache-Control": "public, max-age=60, must-revalidate",
        "Last-Modified": format_datetime(utc, usegmt=True),
    }


def w3c_lastmod(value: Any, now: datetime | None = None) -> str:
    now_sast = _now(now)
    dt = _as_dt(value) or now_sast
    if dt > now_sast:
        dt = now_sast
    return dt.isoformat(timespec="seconds")
