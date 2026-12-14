"""
Full DB-driven sitemap builder. No request context. No FastAPI dependency.
Writes sitemap.xml (index) + child urlsets: core, regattas, sailors, classes, clubs, boats.
Lastmod: regatta = COALESCE(end_date, start_date); sailor/class/club = MAX(regatta date).
No current_date. No parse timestamps.
"""
from __future__ import annotations

import glob
import html
import json
import os
import re
import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlsplit, urlunsplit
from typing import Any
from zoneinfo import ZoneInfo

import psycopg2.extras  # RealDictCursor for dict-like rows

LOG = logging.getLogger(__name__)

DEFAULT_STATIC_DIR = "/var/www/sailingsa/static"
SITEMAP_INDEX_FILENAME = "sitemap.xml"
BASE_URL_DEFAULT = "https://sailingsa.co.za"
# One-time truthful recrawl signal for the 2026-11 canonical/content template repair.
SEO_TEMPLATE_LASTMOD = "2026-11-22"


def _seo_lastmod(value: object) -> str:
    return max(str(value or "2000-01-01")[:10], SEO_TEMPLATE_LASTMOD)
# Protocol max URLs per urlset; larger sets are split into -partNNNNN.xml files.
SITEMAP_MAX_URLS_PER_FILE = int(os.environ.get("SITEMAP_MAX_URLS_PER_FILE", "50000"))

CHILD_STEMS = (
    "sitemap-core",
    "sitemap-regattas",
    "sitemap-sailors",
    "sitemap-classes",
    "sitemap-clubs",
    "sitemap-marketplace",
    "sitemap-roundups",
    "sitemap-news",
    "sitemap-boats",
)


def _slug_from_name(full_name: str) -> str:
    if not full_name or not isinstance(full_name, str):
        return ""
    s = full_name.strip().lower().replace("&", " and ")
    s = re.sub(r"[^\w\s\-]", "", s)
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"-+", "-", s).strip("-")
    return s


def _sailor_canonical_slug(full_name: str, sas_id: str, has_duplicate: bool) -> str:
    base = _slug_from_name(full_name)
    if not base:
        return f"sailor-{sas_id}" if sas_id else "sailor"
    if has_duplicate and sas_id:
        return f"{base}-{sas_id}"
    return base


def _class_canonical_slug(class_name: str) -> str:
    if not class_name or not isinstance(class_name, str):
        return ""
    s = class_name.strip().lower().replace(" ", "-")
    s = re.sub(r"[^a-z0-9.-]", "", s)
    return s.strip("-") or ""


def _class_public_path(class_name: str) -> str:
    """Public class URL is /class/{slug}. Never /class/{id}-{slug}."""
    s = _class_canonical_slug(class_name)
    if s and re.match(r"^\d+-", s):
        s = s.split("-", 1)[1]
    if not s:
        return ""
    return f"/class/{s}"


# Placeholder / junk slugs. A 200 here is a GSC Soft 404; a sitemap loc is a 404.
RESERVED_PUBLIC_SLUGS = frozenset(
    {
        "unknown",
        "unk",  # unresolved club placeholder, not an actual club
        "test-yogi",  # synthetic sailor profile, not a real sailor
        "none",
        "na",
        "n-a",
        "tbc",
        "tba",
        "tbd",
        "unnamed",
        "anonymous",
        "null",
        "undefined",
    }
)


def _is_reserved_public_slug(slug: str) -> bool:
    return (slug or "").strip().lower() in RESERVED_PUBLIC_SLUGS


# Old regatta_id rows that 301 to a different public /regatta/{id}.
# Sitemap must list the destination only; the alias is a GSC "Page with redirect".
REGATTA_ALIAS_IDS = frozenset(
    {
        "2026-02-15-hyc-cape-classic",
        "2025-09-28-sa-sailing-national-championships-finn-class",
        "2025-12-31-dabchick-wc-regionals",
        "2025-03-16-nr-interschools",
        "2025-12-31-wc-extra-regionals",
    }
)


def _is_regatta_alias_id(regatta_id: str) -> bool:
    return (regatta_id or "").strip().lower() in REGATTA_ALIAS_IDS


def _club_canonical_slug(name: str) -> str:
    if not name or not isinstance(name, str):
        return ""
    s = re.sub(r"[^\w\s\-]", "", name).strip().lower()
    return re.sub(r"\s+", "-", s).strip("-") or ""


def _escape_loc(url: str) -> str:
    if not url:
        return ""
    return (
        url.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def _date_iso(d: Any) -> str:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if d is None:
        return "2000-01-01"
    if hasattr(d, "strftime"):
        out = d.strftime("%Y-%m-%d")
    else:
        s = str(d)
        out = s[:10] if s else "2000-01-01"
    if out > today:
        return today
    return out


def _w3c_lastmod(d: Any) -> str:
    """ISO-8601 lastmod so a same-day score upload is newer than the morning crawl."""
    sast = ZoneInfo("Africa/Johannesburg")
    now = datetime.now(sast)
    dt: datetime | None = None
    if d is None:
        dt = datetime(2000, 1, 1, tzinfo=sast)
    elif hasattr(d, "astimezone"):
        raw = d
        dt = raw.replace(tzinfo=timezone.utc) if raw.tzinfo is None else raw.astimezone(sast)
        if dt.tzinfo is not None and dt.tzinfo != sast:
            dt = dt.astimezone(sast)
    else:
        s = str(d).strip()
        try:
            if "T" in s:
                parsed = datetime.fromisoformat(s.replace("Z", "+00:00"))
                dt = parsed.replace(tzinfo=sast) if parsed.tzinfo is None else parsed.astimezone(sast)
            elif len(s) >= 10:
                dt = datetime.fromisoformat(s[:10] + "T12:00:00").replace(tzinfo=sast)
        except ValueError:
            dt = None
    if dt is None:
        dt = datetime(2000, 1, 1, tzinfo=sast)
    if dt > now:
        dt = now
    return dt.isoformat(timespec="seconds")


def _max_lastmod(entries: list[tuple[str, str]]) -> str:
    m = "2000-01-01T00:00:00+02:00"
    for _p, lm in entries:
        stamp = _w3c_lastmod(lm)
        if stamp > m:
            m = stamp
    return m


def _fetch_regattas(cur) -> list[tuple[str, str]]:
    cur.execute("""
        SELECT
            regatta_id,
            GREATEST(
                COALESCE(updated_at, created_at, '-infinity'::timestamptz),
                COALESCE((
                    SELECT MAX(r.created_at)
                    FROM results r WHERE r.regatta_id = regattas.regatta_id
                ), '-infinity'::timestamptz)
            ) AS lastmod
        FROM regattas
        WHERE regatta_id IS NOT NULL
          AND BTRIM(regatta_id::text) <> ''
          AND ((superseded_by_regatta_id IS NULL AND (
                COALESCE(end_date, start_date) >= CURRENT_DATE OR (
                  COALESCE(end_date, start_date) >= CURRENT_DATE - 30 AND EXISTS (
                    SELECT 1 FROM events e WHERE e.regatta_id = regattas.regatta_id
                      AND COALESCE(e.event_status, '') !~* 'cancel|postpon'
                  )
                )
              )) OR EXISTS (
              SELECT 1
              FROM results r
              WHERE r.regatta_id = regattas.regatta_id
          ))
    """)
    out = []
    for r in cur.fetchall() or []:
        regatta_id = (str(r.get("regatta_id") or "")).strip()
        if not regatta_id or _is_reserved_public_slug(regatta_id) or _is_regatta_alias_id(regatta_id):
            continue
        lastmod = r.get("lastmod")
        out.append((regatta_id, _w3c_lastmod(lastmod)))
    return out


def _fetch_sailors(cur) -> list[tuple[str, str]]:
    """Sailors with at least one event result only. NEVER all SAS ids."""
    cur.execute("""
        SELECT
            s.id,
            s.sa_sailing_id::text AS sas_id,
            COALESCE(NULLIF(TRIM(s.full_name), ''), TRIM(s.first_name || ' ' || COALESCE(s.last_name, ''))) AS full_name,
            (
                SELECT MAX(COALESCE(rg.end_date, rg.start_date))
                FROM results r
                JOIN regattas rg ON r.regatta_id = rg.regatta_id
                WHERE r.helm_sa_sailing_id::text = s.sa_sailing_id::text
                   OR r.crew_sa_sailing_id::text = s.sa_sailing_id::text
            ) AS lastmod
        FROM sas_id_personal s
        WHERE s.sa_sailing_id IS NOT NULL
          AND EXISTS (
              SELECT 1
              FROM results r
              WHERE r.helm_sa_sailing_id::text = s.sa_sailing_id::text
                 OR r.crew_sa_sailing_id::text = s.sa_sailing_id::text
          )
    """)
    rows = list(cur.fetchall() or [])
    by_name: dict[str, list[tuple[str, str, str]]] = {}
    for r in rows:
        sas_id = (r.get("sas_id") or "").strip()
        full_name = (r.get("full_name") or "").strip()
        if not sas_id:
            continue
        lastmod_iso = _date_iso(r.get("lastmod"))
        key = (full_name or "").lower()
        if key not in by_name:
            by_name[key] = []
        by_name[key].append((sas_id, full_name or "", lastmod_iso))
    out = []
    for _key, group in by_name.items():
        has_dup = len(group) > 1
        if has_dup:
            # Live /sailor/{name}-{sasid} 301s to /sailor/{name}. Publish the 200 URL once.
            full_name = group[0][1]
            slug = _sailor_canonical_slug(full_name, "", False)
            lastmod = max((lm for _sid, _n, lm in group if lm), default="2000-01-01")
            if slug:
                out.append((slug, lastmod))
            continue
        for sas_id, full_name, lastmod in group:
            slug = _sailor_canonical_slug(full_name, sas_id, False)
            if slug:
                out.append((slug, lastmod))
    return out


def _fetch_classes(cur) -> list[tuple[int, str, str]]:
    cur.execute("""
        SELECT
            c.class_id,
            c.class_name,
            COALESCE(
                (SELECT MAX(COALESCE(rg.end_date, rg.start_date))
                 FROM results r
                 JOIN regattas rg ON rg.regatta_id = r.regatta_id
                 WHERE r.class_id = c.class_id),
                DATE '2000-01-01'
            ) AS lastmod
        FROM classes c
        WHERE c.class_id IS NOT NULL
          AND EXISTS (
              SELECT 1
              FROM results r
              WHERE r.class_id = c.class_id
          )
    """)
    out = []
    for r in cur.fetchall() or []:
        cid = r.get("class_id")
        name = (r.get("class_name") or "").strip()
        lastmod = r.get("lastmod")
        if cid is None:
            continue
        out.append((int(cid), name, _date_iso(lastmod)))
    return out


def _fetch_clubs(cur) -> list[tuple[int, str, str]]:
    cur.execute("""
        SELECT
            c.club_id,
            COALESCE(NULLIF(TRIM(c.club_abbrev), ''), NULLIF(TRIM(c.club_fullname), ''), '') AS name,
            GREATEST(
                COALESCE(MAX(COALESCE(hosted.end_date, hosted.start_date)), DATE '2000-01-01'),
                COALESCE(MAX(COALESCE(rg.end_date, rg.start_date)), DATE '2000-01-01')
            ) AS lastmod
        FROM clubs c
        LEFT JOIN regattas hosted ON hosted.host_club_id = c.club_id
        LEFT JOIN results r ON r.club_id = c.club_id
        LEFT JOIN regattas rg ON rg.regatta_id = r.regatta_id
        WHERE c.club_id IS NOT NULL
          AND EXISTS (
              SELECT 1
              FROM results rr
              WHERE rr.club_id = c.club_id
          )
        GROUP BY c.club_id, c.club_fullname, c.club_abbrev
    """)
    out = []
    for r in cur.fetchall() or []:
        cid = r.get("club_id")
        name = (r.get("name") or "").strip()
        lastmod = r.get("lastmod")
        if cid is None:
            continue
        out.append((int(cid), name, _date_iso(lastmod)))
    return out


def _build_urlset_xml(base_url: str, entries: list[tuple[str, str]]) -> str:
    """path_suffix '/' = homepage loc exactly base (no trailing slash)."""
    base = (base_url or BASE_URL_DEFAULT).rstrip("/")
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for path_suffix, lastmod in entries:
        denied = (
            "/search.html",
            "/boat_pedigree.html",
            "/dev1",
            "/dev-1",
            "/temp-landing",
            "/event-ocr-scraper",
            "/login.html",
            "/login",
            "/signup.html",
            "/signup",
        )
        suffix = path_suffix if str(path_suffix).startswith("/") else "/" + str(path_suffix)
        if suffix in denied or suffix.startswith("/dev1/") or suffix.startswith("/dev-1/") or suffix.startswith("/blank"):
            continue
        if path_suffix == "/":
            loc = base
        elif path_suffix.startswith("/"):
            loc = f"{base}{path_suffix}"
        else:
            loc = f"{base}/{path_suffix}"
        esc = _escape_loc(loc)
        lines.append("  <url>")
        lines.append(f"    <loc>{esc}</loc>")
        lines.append(f"    <lastmod>{_w3c_lastmod(lastmod)}</lastmod>")
        lines.append("    <changefreq>weekly</changefreq>")
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines)


def _build_sitemap_index_xml(base_url: str, child_locs_lastmod: list[tuple[str, str]]) -> str:
    """child_locs_lastmod: (full https URL to child sitemap, lastmod YYYY-MM-DD)."""
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for loc, lastmod in child_locs_lastmod:
        lines.append("  <sitemap>")
        lines.append(f"    <loc>{_escape_loc(loc)}</loc>")
        lines.append(f"    <lastmod>{_w3c_lastmod(lastmod)}</lastmod>")
        lines.append("  </sitemap>")
    lines.append("</sitemapindex>")
    return "\n".join(lines)


def _atomic_write(path: str, content: str) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(content)
    os.replace(tmp, path)


def _chunk_filenames(stem: str, n: int, max_per: int) -> list[str]:
    if n == 0:
        return []
    if n <= max_per:
        return [f"{stem}.xml"]
    n_parts = (n + max_per - 1) // max_per
    return [f"{stem}-part{i + 1:05d}.xml" for i in range(n_parts)]


def _roundup_issue_roots(out_dir: str) -> list[str]:
    return [
        os.path.join(os.path.abspath(out_dir or "."), "sailing-roundup", "issues"),
        os.path.join(os.path.dirname(os.path.abspath(out_dir or ".")), "sailing-roundup", "issues"),
        "/var/www/sailingsa/sailing-roundup/issues",
        os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "..",
            "..",
            "gowifi",
            "rea",
            "sailing-roundup",
            "public",
            "issues",
        ),
    ]


def _fetch_roundup_issue_items(out_dir: str) -> list[dict]:
    """Published Monday issues: {monday, path, lastmod, title}."""
    items: list[dict] = []
    seen: set[str] = set()
    for root in _roundup_issue_roots(out_dir):
        root = os.path.abspath(root)
        if not os.path.isdir(root):
            continue
        try:
            names = sorted(os.listdir(root), reverse=True)
        except OSError:
            continue
        for name in names:
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", name):
                continue
            json_path = os.path.join(root, name, "issue.json")
            html_path = os.path.join(root, name, "index.html")
            if not os.path.isfile(html_path):
                continue
            if name in seen:
                continue
            seen.add(name)
            title = "South African Sailing — The Weekend Roundup"
            lastmod = datetime.fromtimestamp(os.path.getmtime(html_path), ZoneInfo("Africa/Johannesburg")).isoformat(timespec="seconds")
            if os.path.isfile(json_path):
                try:
                    with open(json_path, encoding="utf-8") as fh:
                        data = json.load(fh)
                    title = (data.get("title") or title).strip()
                    json_mod = str(data.get("updated_at") or "").strip()
                    if "T" in json_mod:
                        lastmod = json_mod
                except Exception:
                    pass
            items.append(
                {
                    "monday": name,
                    "path": f"/sailing-roundup/issues/{name}/",
                    "lastmod": lastmod,
                    "title": f"{title} — {name}",
                }
            )
        for item in items:
            if item["monday"] >= (datetime.now(timezone.utc) - timedelta(days=7)).date().isoformat():
                _news_article_metadata(root, item)
        if items:
            break
    return items


def _fetch_roundup_entries(out_dir: str, base_url: str) -> list[tuple[str, str]]:
    """Canonical hub and published issue URLs (exclude /latest/ alias)."""
    del base_url
    items = _fetch_roundup_issue_items(out_dir)
    last = _max_lastmod([(i["path"], i["lastmod"]) for i in items]) if items else datetime.now(timezone.utc).strftime("%Y-%m-%d")
    entries = [("/sailing-roundup/", last)]
    entries.extend((i["path"], i["lastmod"]) for i in items)
    return entries


_EDITION_HEADLINE_RE = re.compile(
    r"<h2\b[^>]*\bclass=['\"][^'\"]*\bedition-headline\b[^'\"]*['\"][^>]*>(.*?)</h2>",
    re.I | re.S,
)
_GENERIC_ROUNDUP_TITLES = frozenset({"weekly roundup", "weekend sailing roundup", "weekend roundup"})


def _visible_text(fragment: str) -> str:
    text = re.sub(r"<[^>]+>", " ", fragment or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _join_event_names(names: list[str]) -> str:
    out: list[str] = []
    seen: set[str] = set()
    for raw in names:
        name = (raw or "").strip()
        key = name.lower()
        if not name or key in seen or key in _GENERIC_ROUNDUP_TITLES:
            continue
        seen.add(key)
        out.append(name)
    if not out:
        return ""
    if len(out) == 1:
        return out[0]
    if len(out) == 2:
        return f"{out[0]} and {out[1]}"
    return f"{', '.join(out[:-1])} and {out[-1]}"


def _news_roundup_date_label(monday: str) -> str:
    try:
        dt = datetime.strptime(str(monday or "")[:10], "%Y-%m-%d")
    except ValueError:
        return ""
    return f"{dt.day} {dt.strftime('%b')} {dt.year}"


def _event_names_from_issue_data(data: dict | None) -> str:
    if not isinstance(data, dict):
        return ""
    records = [data]
    records.extend(art for art in (data.get("articles") or []) if isinstance(art, dict))
    names: list[str] = []
    for rec in records:
        for card in rec.get("week_cards") or []:
            if isinstance(card, dict):
                names.append(str(card.get("name") or ""))
    for rec in records:
        for extra in rec.get("unlisted_events") or []:
            names.append(str(extra or ""))
    return _join_event_names(names)


def _format_news_roundup_title(events: str, monday: str) -> str:
    events = (events or "").strip()
    date_label = _news_roundup_date_label(monday)
    if events and date_label:
        return f"{events} — Weekly Roundup, {date_label}"
    if events:
        return f"{events} — Weekly Roundup"
    return ""


def _derive_news_roundup_title(source_html: str, item: dict, issue_root: str | None = None) -> str:
    monday = str(item.get("monday") or "")
    match = _EDITION_HEADLINE_RE.search(source_html or "")
    events = _visible_text(match.group(1)) if match else ""
    if not events and issue_root and monday:
        json_path = os.path.join(issue_root, monday, "issue.json")
        try:
            with open(json_path, encoding="utf-8") as fh:
                data = json.load(fh)
            events = _event_names_from_issue_data(data)
        except (OSError, ValueError, TypeError):
            events = ""
    return _format_news_roundup_title(events, monday)


def _news_article_metadata(root, item):
    path = os.path.join(root, item["monday"], "index.html")
    try:
        with open(path, encoding="utf-8") as source:
            source_html = source.read()
    except OSError:
        source_html = ""
    derived = _derive_news_roundup_title(source_html, item, root)
    if derived:
        item["news_title"] = derived
    if not source_html:
        return
    for script in re.findall(r'<script\b[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', source_html, re.I | re.S):
        try:
            obj = json.loads(script)
        except ValueError:
            continue
        if isinstance(obj, dict) and obj.get("@type") == "NewsArticle":
            item["published"] = obj.get("datePublished")
            item["date_modified"] = obj.get("dateModified")
            if not item.get("news_title"):
                item["news_title"] = obj.get("headline")
            return


_SAST = ZoneInfo("Africa/Johannesburg")


def _parse_news_dt(value: object) -> datetime | None:
    """Parse News sitemap stamps. Date-only values are midnight Africa/Johannesburg."""
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        try:
            dt = datetime.strptime(raw[:10], "%Y-%m-%d")
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_SAST)
    return dt


def _news_publication_dt(item: dict, now: datetime, cutoff: datetime) -> datetime | None:
    """Prefer a stamp in the last 48h. Live specials dated next Monday still qualify via lastmod."""
    stamps = [
        _parse_news_dt(item.get("published")),
        _parse_news_dt(item.get("date_modified")),
        _parse_news_dt(item.get("lastmod")),
    ]
    in_window = [dt for dt in stamps if dt is not None and cutoff <= dt <= now]
    if in_window:
        return max(in_window)
    return None


def _build_news_urlset_xml(base_url: str, items: list[dict], now: datetime | None = None) -> tuple[str, int]:
    """Google News sitemap: issue URLs from the last 48 hours only."""
    base = (base_url or BASE_URL_DEFAULT).rstrip("/")
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=48)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">',
    ]
    count = 0
    for item in items:
        pub_dt = _news_publication_dt(item, now, cutoff)
        if pub_dt is None:
            continue
        loc = f"{base}{item['path']}"
        pub = pub_dt.isoformat()
        lines.append("  <url>")
        lines.append(f"    <loc>{_escape_loc(loc)}</loc>")
        lines.append("    <news:news>")
        lines.append("      <news:publication>")
        lines.append("        <news:name>SailingSA</news:name>")
        lines.append("        <news:language>en</news:language>")
        lines.append("      </news:publication>")
        lines.append(f"      <news:publication_date>{pub}</news:publication_date>")
        news_title = (item.get("news_title") or "").strip()
        if not news_title or news_title.lower() in _GENERIC_ROUNDUP_TITLES:
            news_title = _derive_news_roundup_title("", item) or item.get("title") or "Weekend Sailing Roundup"
        lines.append(f"      <news:title>{_escape_loc(news_title)}</news:title>")
        lines.append("    </news:news>")
        lines.append("  </url>")
        count += 1
    lines.append("</urlset>")
    return "\n".join(lines) + "\n", count


def _entries_from_urlset(path: str) -> list[tuple[str, str]]:
    """Child urlset → [(site path, lastmod)]."""
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return []
    out: list[tuple[str, str]] = []
    for block in re.findall(r"<url>(.*?)</url>", text, flags=re.I | re.S):
        loc_m = re.search(r"<loc>\s*([^<\s]+)\s*</loc>", block, flags=re.I)
        if not loc_m:
            continue
        loc = loc_m.group(1).strip()
        path_part = urlsplit(loc).path or "/"
        last_m = re.search(r"<lastmod>\s*([^<\s]+)\s*</lastmod>", block, flags=re.I)
        lastmod = (last_m.group(1).strip()[:10] if last_m else datetime.now(timezone.utc).strftime("%Y-%m-%d"))
        out.append((path_part, lastmod))
    return out


def publish_news_and_rss(db, out_dir: str, base_url: str | None = None) -> dict:
    """Refresh News sitemap + RSS only. Used on every publish/update (News24-style)."""
    base = (base_url or BASE_URL_DEFAULT).rstrip("/")
    roundup_items = _fetch_roundup_issue_items(out_dir)
    reg_path = os.path.join(out_dir, "sitemap-regattas.xml")
    reg_entries = _entries_from_urlset(reg_path)
    from utils.syndication_feeds import publish_feeds
    try:
        publish_feeds(db, out_dir, base, reg_entries, roundup_items, _atomic_write)
        rss_ok = True
    except Exception:
        LOG.exception("sitemap_builder: RSS publish failed")
        rss_ok = False
    news_xml, news_count = _build_news_urlset_xml(base_url or base, roundup_items)
    _atomic_write(os.path.join(out_dir, "sitemap-news.xml"), news_xml)
    if os.environ.get("SITEMAP_PING_GOOGLE", "1") not in ("0", "false", "no"):
        _ping_google(f"{base}/sitemap-news.xml")
        _ping_google(f"{base}/sitemap.xml")
    return {"ok": True, "news_count": news_count, "rss_ok": rss_ok, "roundups": len(roundup_items)}


def _ping_google(sitemap_url: str) -> None:
    try:
        from urllib.request import Request, urlopen

        url = "https://www.google.com/ping?sitemap=" + quote(sitemap_url, safe="")
        req = Request(url, headers={"User-Agent": "SailingSA-Sitemap/1.0"})
        urlopen(req, timeout=10).read(64)
    except Exception as exc:
        LOG.info("sitemap_builder: google ping skipped: %s", exc)


def _remove_stale_sitemaps(out_dir: str, keep_basenames: set[str]) -> None:
    pattern = os.path.join(out_dir, "sitemap*.xml")
    for path in glob.glob(pattern):
        base = os.path.basename(path)
        if base not in keep_basenames:
            try:
                os.remove(path)
                LOG.info("sitemap_builder: removed stale %s", path)
            except OSError as e:
                LOG.warning("sitemap_builder: could not remove stale %s: %s", path, e)



def _boat_public_path(class_name: str = "", sail: str = "") -> str:
    """Public boat URL: /boat/{class}-{sail}. Never append fleet labels (NOVICE/GOLD/…)."""
    _fleet = frozenset({
        "novice", "gold", "silver", "bronze", "open", "fleet", "junior", "youth",
        "master", "masters", "ladies", "women", "men", "classic", "sport", "racing",
    })

    def _sail_is_fleet_label(sail_val: str) -> bool:
        s = re.sub(r"[^a-z0-9]+", "", (sail_val or "").strip().lower())
        return s in _fleet

    def _class_slug_without_fleet(name: str) -> str:
        s = _class_canonical_slug(name)
        parts = [p for p in s.split("-") if p]
        while parts and parts[-1] in _fleet:
            parts.pop()
        return "-".join(parts)

    if str(class_name or "").strip().casefold() in ("rs tera sport", "rs tera pro"):
        cslug = _class_canonical_slug(class_name)
    else:
        cslug = _class_slug_without_fleet(class_name)
    sail_s = (sail or "").strip()
    if _sail_is_fleet_label(sail_s):
        sail_s = ""
    if cslug and sail_s:
        return f"/boat/{quote(cslug, safe='')}-{quote(sail_s, safe='')}"
    if cslug:
        return f"/boat/{quote(cslug, safe='')}"
    return ""


def _fetch_boats_with_results(cur) -> list[tuple[str, str]]:
    """Canonical /boat/{class}-{sail} paths worth indexing.

    Keep boats with two or more results, or with a recorded boat name
    (boat_names row or results.boat_name). One-result unnamed boats are
    thin/soft-404s; named one-result boats stay in the sitemap.
    """
    cur.execute("""
        SELECT DISTINCT ON (b.boat_id)
            b.boat_id,
            c.class_name,
            bi.identifier_value AS sail_number,
            (
                SELECT MAX(COALESCE(rg.end_date, rg.start_date))
                FROM results r
                JOIN regattas rg ON r.regatta_id = rg.regatta_id
                WHERE r.boat_id = b.boat_id
            ) AS lastmod
        FROM boats b
        LEFT JOIN boat_identifiers bi ON bi.boat_id = b.boat_id AND bi.is_current = TRUE
        LEFT JOIN classes c ON c.class_id = bi.class_id
        WHERE EXISTS (
            SELECT 1 FROM results r WHERE r.boat_id = b.boat_id
        )
        AND (
            (
                SELECT COUNT(*) FROM results r WHERE r.boat_id = b.boat_id
            ) >= 2
            OR EXISTS (
                SELECT 1
                FROM boat_names bn
                WHERE bn.boat_id = b.boat_id
                  AND NULLIF(BTRIM(bn.boat_name::text), '') IS NOT NULL
            )
            OR EXISTS (
                SELECT 1
                FROM results r
                WHERE r.boat_id = b.boat_id
                  AND NULLIF(BTRIM(r.boat_name::text), '') IS NOT NULL
            )
        )
        ORDER BY b.boat_id, bi.is_current DESC NULLS LAST
    """)
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for r in cur.fetchall() or []:
        path = _boat_public_path(r.get("class_name") or "", r.get("sail_number") or "")
        if not path or path in seen or _is_reserved_public_slug(path.rsplit("/", 1)[-1]):
            continue
        seen.add(path)
        out.append((path, _date_iso(r.get("lastmod"))))
    return out


def _fetch_marketplace_entries(out_dir: str) -> list[tuple[str, str]]:
    """Index + shown (non-hidden) advert detail URLs from the live marketplace snapshot."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    entries: list[tuple[str, str]] = [("/marketplace/", today)]
    root = os.path.abspath(out_dir or ".")
    path = os.path.join(root, "marketplace", "listings.json")
    try:
        with open(path, encoding="utf-8") as fh:
            import json as _json
            rows = _json.load(fh)
    except (OSError, ValueError) as err:
        LOG.warning("sitemap_builder: marketplace listings unavailable: %s", err)
        return entries
    if isinstance(rows, dict):
        rows = rows.get("listings") or rows.get("items") or []
    seen: set[str] = set()
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        hidden = row.get("hidden_default")
        if hidden is True or str(hidden).lower() == "true":
            continue
        lid = str(row.get("id") or "").strip()
        if not lid or lid in seen:
            continue
        seen.add(lid)
        last = str(row.get("sort_date") or row.get("posted_on") or today)[:10]
        if len(last) < 10 or last[0] not in "12":
            last = today
        entries.append((f"/marketplace/l/{lid}/", last))
    return entries


def build_sitemap(
    db,
    *,
    output_path: str | None = None,
    base_url: str | None = None,
) -> dict[str, Any] | None:
    """
    Build sitemap index at output_path (default .../sitemap.xml) and child urlsets alongside it.
    Returns stats dict on success, None on failure.
    """
    output_path = output_path or os.path.join(
        os.getenv("SITEMAP_STATIC_DIR", DEFAULT_STATIC_DIR),
        SITEMAP_INDEX_FILENAME,
    )
    base_url = base_url or os.getenv("BASE_URL", BASE_URL_DEFAULT)
    if "localhost" in base_url or "127.0.0.1" in base_url:
        base_url = BASE_URL_DEFAULT
    # Canonical sitemap base is always HTTPS and non-www.
    try:
        p = urlsplit(base_url)
        host = (p.netloc or "").lower()
        if host.startswith("www."):
            host = host[4:]
        if not host:
            host = "sailingsa.co.za"
        base_url = urlunsplit(("https", host, "", "", ""))
    except Exception:
        base_url = BASE_URL_DEFAULT
    base = base_url.rstrip("/")
    out_dir = os.path.dirname(os.path.abspath(output_path))
    index_basename = os.path.basename(output_path)
    if not index_basename.endswith(".xml"):
        index_basename = SITEMAP_INDEX_FILENAME

    max_per = max(1, min(SITEMAP_MAX_URLS_PER_FILE, 50000))

    try:
        cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    except Exception as e:
        LOG.warning("sitemap_builder: no cursor from db: %s", e)
        return None

    try:
        regattas = _fetch_regattas(cur)
        sailors = _fetch_sailors(cur)
        classes = _fetch_classes(cur)
        clubs = _fetch_clubs(cur)
        boats = _fetch_boats_with_results(cur)
    except Exception as e:
        LOG.warning("sitemap_builder: fetch failed: %s", e)
        return None
    finally:
        try:
            cur.close()
        except Exception:
            pass

    reg_entries: list[tuple[str, str]] = []
    seen_reg: set[str] = set()
    for regatta_id, lastmod in sorted(regattas, key=lambda x: x[1], reverse=True):
        path = f"/regatta/{regatta_id}"
        if path in seen_reg or _is_reserved_public_slug(regatta_id) or _is_regatta_alias_id(regatta_id):
            continue
        seen_reg.add(path)
        reg_entries.append((path, lastmod))

    class_entries: list[tuple[str, str]] = []
    seen_c: set[str] = set()
    for cid, class_name, lastmod in sorted(classes, key=lambda x: x[2], reverse=True):
        path = _class_public_path(class_name)
        if not path or path in seen_c:
            continue
        seen_c.add(path)
        class_entries.append((path, _seo_lastmod(lastmod)))

    club_entries: list[tuple[str, str]] = []
    seen_cl: set[str] = set()
    for cid, name, lastmod in sorted(clubs, key=lambda x: x[2], reverse=True):
        slug = _club_canonical_slug(name)
        if slug and _is_reserved_public_slug(slug):
            continue
        path = f"/club/{slug}" if slug else f"/club/club-{cid}"
        if path in seen_cl or _is_reserved_public_slug(path.rsplit("/", 1)[-1]):
            continue
        seen_cl.add(path)
        club_entries.append((path, _seo_lastmod(lastmod)))

    sailor_entries: list[tuple[str, str]] = []
    seen_s: set[str] = set()
    sailor_noncanonical_exclusions: set[str] = set()
    try:
        with open(os.path.join(os.path.dirname(__file__), "sitemap_sailor_noncanonical_exclusions.json"), encoding="utf-8") as _fh:
            sailor_noncanonical_exclusions = set(json.load(_fh).get("paths", []))
    except (OSError, ValueError) as _err:
        LOG.warning("sitemap_builder: sailor exclusions unavailable: %s", _err)
    for slug, lastmod in sorted(sailors, key=lambda x: x[1], reverse=True):
        path = f"/sailor/{slug}"
        if path in seen_s or path in sailor_noncanonical_exclusions or _is_reserved_public_slug(slug):
            continue
        seen_s.add(path)
        sailor_entries.append((path, _seo_lastmod(lastmod)))

    # Re-include sailors dropped in the Sep 2026 sitemap shrink that are still
    # live (HTTP 200) and indexable. Allow-list only; do not add 301/404/noindex URLs.
    try:
        with open(os.path.join(os.path.dirname(__file__), "sitemap_sailor_sep_reinclude.json"), encoding="utf-8") as _fh:
            _reinc = json.load(_fh)
        _reinc_lastmod = _reinc.get("lastmod") or {}
        for _path in _reinc.get("paths") or []:
            _path = str(_path or "").strip()
            if not _path.startswith("/sailor/"):
                continue
            _slug = _path.rsplit("/", 1)[-1]
            if _path in seen_s or _path in sailor_noncanonical_exclusions or _is_reserved_public_slug(_slug):
                continue
            seen_s.add(_path)
            sailor_entries.append((_path, _seo_lastmod(_reinc_lastmod.get(_path))))
    except (OSError, ValueError) as _err:
        LOG.warning("sitemap_builder: sailor sep reinclude unavailable: %s", _err)

    # The boat registry can still expose historic sail numbers and aliases.
    # Publish verified redirect destinations only, never aliases or dead paths.
    try:
        with open(os.path.join(os.path.dirname(__file__), "sitemap_boat_overrides.json"),
                  encoding="utf-8") as fh:
            boat_overrides = json.load(fh)
        if not isinstance(boat_overrides, dict):
            raise ValueError("expected an object")
        for original, target in boat_overrides.items():
            for path in (original,) if target is None else (original, target):
                if (not isinstance(path, str)
                        or not re.fullmatch(r"/boat/[^/?#%]+(?:%[0-9A-Fa-f]{2}[^/?#%]*)*", path)
                        or not path.isascii() or any(ch.isspace() for ch in path)):
                    raise ValueError(f"invalid boat path: {path!r}")
            if target is not None and target in boat_overrides:
                raise ValueError(f"non-final boat destination: {target}")
    except (OSError, ValueError) as exc:
        LOG.error("sitemap_builder: invalid boat overrides; not publishing: %s", exc)
        return None

    boat_dates: dict[str, str] = {}
    for path, lastmod in boats:
        path = boat_overrides.get(path, path)
        if path:
            boat_dates[path] = max(boat_dates.get(path, ""), _seo_lastmod(lastmod))
    boat_entries = sorted(boat_dates.items(), key=lambda x: x[1], reverse=True)

    if out_dir and not os.path.isdir(out_dir):
        try:
            os.makedirs(out_dir, exist_ok=True)
        except OSError as e:
            LOG.warning("sitemap_builder: mkdir %s: %s", out_dir, e)
            return None

    by_file: dict[str, int] = {}
    index_rows: list[tuple[str, str]] = []
    written_names: set[str] = {index_basename}

    def write_chunked(stem: str, entries: list[tuple[str, str]]) -> None:
        nonlocal index_rows, by_file, written_names
        names = _chunk_filenames(stem, len(entries), max_per)
        if not names:
            return
        if len(names) == 1:
            xml = _build_urlset_xml(base_url, entries)
            fn = names[0]
            path = os.path.join(out_dir, fn)
            _atomic_write(path, xml)
            by_file[fn] = len(entries)
            written_names.add(fn)
            index_rows.append((f"{base}/{fn}", _max_lastmod(entries)))
            return
        offset = 0
        for fn in names:
            chunk = entries[offset : offset + max_per]
            offset += max_per
            xml = _build_urlset_xml(base_url, chunk)
            path = os.path.join(out_dir, fn)
            _atomic_write(path, xml)
            by_file[fn] = len(chunk)
            written_names.add(fn)
            index_rows.append((f"{base}/{fn}", _max_lastmod(chunk)))

    core_paths = ["/", "/about", "/events", "/sailors", "/clubs", "/classes", "/yearly-events", "/stats", "/boats", "/guides/", "/sailing-calendar-2027"]
    core_lm = _max_lastmod(reg_entries + class_entries + club_entries + sailor_entries + boat_entries)
    home_html = os.path.join(out_dir, "index.html")
    home_lm = (
        _w3c_lastmod(datetime.fromtimestamp(os.path.getmtime(home_html), timezone.utc))
        if os.path.isfile(home_html)
        else core_lm
    )
    core_entries = [("/", home_lm)] + [(path, core_lm) for path in core_paths if path != "/"]
    for guide in sorted(glob.glob(os.path.join(out_dir, "guides", "*", "index.html"))):
        slug = os.path.basename(os.path.dirname(guide))
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            continue
        if os.path.isfile(guide):
            modified = datetime.fromtimestamp(os.path.getmtime(guide), timezone.utc).date().isoformat()
            core_entries.append((f"/guides/{slug}/", modified))
    write_chunked("sitemap-core", core_entries)
    write_chunked("sitemap-regattas", reg_entries)
    write_chunked("sitemap-classes", class_entries)
    for path in (
        "/clubs/western-cape",
        "/clubs/gauteng",
        "/clubs/kwazulu-natal",
        "/clubs/eastern-cape",
        "/clubs/garden-route",
        "/clubs/west-coast",
        "/clubs/free-state",
        "/clubs/north-west",
        "/clubs/mpumalanga",
        "/clubs/northern-cape",
    ):
        club_entries.append((path, core_lm))
    write_chunked("sitemap-clubs", club_entries)
    write_chunked("sitemap-sailors", sailor_entries)
    write_chunked("sitemap-boats", boat_entries)
    write_chunked("sitemap-marketplace", _fetch_marketplace_entries(out_dir))
    write_chunked("sitemap-roundups", _fetch_roundup_entries(out_dir, base_url))
    news_stats = publish_news_and_rss(db, out_dir, base_url)
    news_count = int(news_stats.get("news_count") or 0)
    written_names.add("sitemap-news.xml")
    if news_count:
        by_file["sitemap-news.xml"] = news_count
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        index_rows.append((f"{base}/sitemap-news.xml", today))
    written_names.add("sitemap-core.xml")

    index_rows.sort(key=lambda x: x[0])

    index_xml = _build_sitemap_index_xml(base_url, index_rows)
    if "<sitemapindex" not in index_xml or not index_rows:
        LOG.warning("sitemap_builder: invalid index (children=%s)", len(index_rows))
        return None

    index_full = os.path.join(out_dir, index_basename)
    _atomic_write(index_full, index_xml)

    _remove_stale_sitemaps(out_dir, written_names)

    total_urls = sum(by_file.values())
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    LOG.info(
        "Sitemap index rebuilt at %s — files=%s total_urls=%s",
        ts,
        len(by_file),
        total_urls,
    )
    if os.environ.get("SITEMAP_PING_GOOGLE", "1") not in ("0", "false", "no"):
        # Index only. Pinging children made GSC list extra feeds.
        _ping_google(f"{base}/sitemap.xml")

    return {
        "ok": True,
        "index_path": index_full,
        "by_file": dict(sorted(by_file.items())),
        "total_urls": total_urls,
        "child_sitemaps": len(index_rows),
    }


# Back-compat alias
SITEMAP_FILENAME = SITEMAP_INDEX_FILENAME
