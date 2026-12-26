#!/usr/bin/env python3
"""Harvest GLYC Sailwave HTM from glyc.org.za, match missing events, ingest scores.

Discovery only unless --apply. Never invents scores. Participation goes through
apply_participation_on_insert. PY mixed fleets stay one Fast/Slow block with
per-boat class_id (clone 2024 GLYC Interclub).

Windsail catalogue stays discovery-only. This script is Sailwave/club HTM only.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import ssl
import sys
import urllib.request
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
LIVE_ROOT = Path("/var/www/sailingsa")
if str(LIVE_ROOT) not in sys.path and LIVE_ROOT.is_dir():
    sys.path.insert(0, str(LIVE_ROOT))

import club_sailwave_ingest as sailwave  # noqa: E402
from sailingsa.backend.participation import apply_participation_on_insert, raced_decision_for_write  # noqa: E402

TZ = ZoneInfo("Africa/Johannesburg")
UA = {"User-Agent": "SailingSA-glyc-harvest/1.0"}
SSL = ssl._create_unverified_context()
HOST_CLUB_ID = 97
HOST_CLUB_CODE = "GLYC"
HOST_CLUB_NAME = "George Lakes Yacht Club"
FAST_CLASS_ID = 33
ENTRY_SOURCE = "glyc_sailwave_harvest"
CATALOG_PATH = Path(__file__).resolve().parent / "data" / "glyc_sailwave_catalog.json"

SEASON_INDEXES = [
    "https://www.glyc.org.za/results07_08.htm",
    "https://www.glyc.org.za/results_08_09.html",
    "https://www.glyc.org.za/results_09_10.html",
    "https://www.glyc.org.za/results_10_11.html",
    "https://www.glyc.org.za/results_11_12.html",
    "https://www.glyc.org.za/results_12_13.html",
    "https://www.glyc.org.za/results_13_14.html",
    "https://www.glyc.org.za/results_14_15.html",
    "https://www.glyc.org.za/results_15_16.html",
    "https://www.glyc.org.za/results_16_17.html",
    "https://www.glyc.org.za/results_17_18.html",
    "https://www.glyc.org.za/results_18_19.html",
    "https://www.glyc.org.za/results_19_20.html",
    "https://www.glyc.org.za/results_20_21.html",
    "https://www.glyc.org.za/results_21_22.html",
    "https://www.glyc.org.za/results_22_23.html",
    "https://www.glyc.org.za/results_23_24.html",
    "https://www.glyc.org.za/results_24_25.html",
    "https://www.glyc.org.za/results_25_26.html",
    "https://www.glyc.org.za/racing.htm",
]

SKIP_HREF = (
    "index.htm",
    "about.htm",
    "contacts.htm",
    "membership.htm",
    "gallery.htm",
    "newsletter",
    "racing.htm",
    "archive.htm",
    "links.htm",
    "sailing_school.htm",
    "results07_08",
    "results_0",
    "results_1",
    "results_2",
)

# Calendar events with no results import, matched to club HTM when found.
CALENDAR_KEYS = (
    ("interclub", 2019, date(2019, 10, 5), date(2019, 10, 6), 103),
    ("interclub", 2021, date(2021, 10, 9), date(2021, 10, 10), 322),
    ("interclub", 2022, date(2022, 10, 8), date(2022, 10, 9), 462),
    ("interclub", 2023, date(2023, 10, 7), date(2023, 10, 8), 650),
    ("interclub", 2025, date(2025, 10, 1), date(2025, 10, 31), None),  # dates from sheet
    ("interclub", 2026, date(2026, 10, 1), date(2026, 12, 6), None),
    ("eden", 2022, date(2022, 3, 26), date(2022, 3, 27), 390),
    ("eden", 2023, date(2023, 4, 1), date(2023, 4, 2), 566),
    ("eden", 2024, date(2024, 3, 16), date(2024, 3, 17), 720),
    ("mbsc", 2025, date(2025, 4, 5), date(2025, 4, 6), 873),
)


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, context=SSL, timeout=30) as resp:
        return resp.read()


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower())
    return s.strip("-")[:48] or "event"


def norm_name(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", " ", (text or "").lower())
    for w in ("glyc", "george", "lakes", "yacht", "club", "the", "series", "trophy", "results"):
        s = re.sub(r"\b" + w + r"\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def fleet_tail(label: str, url: str) -> str:
    blob = f"{label} {url}".lower()
    if "slow" in blob:
        return "slow"
    if "fast" in blob:
        return "fast"
    if "junior" in blob:
        return "junior"
    if "primary" in blob:
        return "primary"
    if "high" in blob:
        return "high"
    if "novice" in blob:
        return "novice"
    return slugify(label or "overall")[:24] or "overall"


def harvest_links() -> list[dict]:
    found = {}
    for index in SEASON_INDEXES:
        try:
            body = fetch(index).decode("latin-1", "replace")
        except Exception as exc:
            print("INDEX_FAIL", index, type(exc).__name__, exc)
            continue
        for href, text in re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', body, re.I | re.S):
            href = href.strip()
            text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text)).strip()
            if not re.search(r"\.(htm|html)$", href, re.I):
                continue
            absu = urljoin(index, href)
            low = absu.lower()
            if "glyc.org.za" not in low:
                continue
            if any(s in low for s in SKIP_HREF):
                continue
            if absu not in found:
                found[absu] = {"url": absu, "label": text, "season_index": index}
    return sorted(found.values(), key=lambda r: r["url"])


def parse_meta(html: str) -> dict:
    title = ""
    m = re.search(r"<title>(.*?)</title>", html, re.I | re.S)
    if m:
        title = re.sub(r"\s+", " ", m.group(1)).strip()
    sailed = discards = to_count = None
    sm = re.search(
        r"Sailed:\s*(\d+)\s*,\s*Discards:\s*(\d+)\s*,\s*To count:\s*(\d+)",
        html,
        re.I,
    )
    if sm:
        sailed, discards, to_count = int(sm.group(1)), int(sm.group(2)), int(sm.group(3))
    py = bool(re.search(r"Rating system:\s*(PY|Portsmouth)", html, re.I))
    entries = None
    em = re.search(r"Entries:\s*(\d+)", html, re.I)
    if em:
        entries = int(em.group(1))
    as_at = sailwave.sheet_as_at(html)
    year = None
    ym = re.search(r"\b(20\d{2})\b", title)
    if ym:
        year = int(ym.group(1))
    return {
        "title": title,
        "sailed": sailed,
        "discards": discards,
        "to_count": to_count,
        "py": py,
        "entries": entries,
        "as_at": as_at,
        "year": year,
    }


def calendar_match(item: dict, meta: dict) -> dict | None:
    blob = f"{item.get('label','')} {item.get('url','')} {meta.get('title','')}".lower()
    blob = blob.replace("-", " ").replace("_", " ")
    year = meta.get("year")
    um = re.search(r"(20\d{2})", item["url"])
    if year is None and um:
        year = int(um.group(1))
    # KYC / MBSC sheets live on glyc.org.za but are not GLYC-hosted calendar events.
    if re.search(r"\bkyc\b", blob) and "glyc" not in blob.split("kyc")[0][-20:]:
        if "interclub" in blob.replace(" ", "") or "inter club" in blob:
            return None
    if "mossel bay" in blob or re.search(r"\bmbsc\b", blob):
        if "school" in blob:
            kind = "mbsc"
        else:
            return None
        if not year:
            return None
        for k, y, start, end, event_id in CALENDAR_KEYS:
            if k == kind and y == year:
                return {
                    "kind": kind,
                    "year": year,
                    "start": start.isoformat(),
                    "end": end.isoformat(),
                    "event_id": event_id,
                }
        return None
    kind = None
    if "glyc" in blob and ("interclub" in blob.replace(" ", "") or "inter club" in blob or "inter club" in blob):
        kind = "interclub"
    elif "eden" in blob and "school" in blob:
        kind = "eden"
    if not kind or not year:
        return None
    for k, y, start, end, event_id in CALENDAR_KEYS:
        if k == kind and y == year:
            return {
                "kind": kind,
                "year": year,
                "start": start.isoformat(),
                "end": end.isoformat(),
                "event_id": event_id,
            }
    return None


def is_glyc_hosted_sheet(item: dict, meta: dict) -> bool:
    blob = f"{item.get('label','')} {item.get('url','')} {meta.get('title','')}".lower()
    if re.search(r"\bkyc\b", blob) and "glyc inter" not in blob:
        return False
    if "mossel bay" in blob or re.search(r"\bmbsc\b", blob):
        return "school" in blob
    return True


def has_real_scores(rows: list[dict]) -> bool:
    for row in rows:
        for raw in (row.get("race_scores") or {}).values():
            text = str(raw or "").strip().strip("()").upper()
            if not text:
                continue
            if text in ("ENT", "0.0 ENT", "0 ENT"):
                continue
            if text in ("DNC", "DNS"):
                continue
            return True
        if row.get("nett") not in (None, 0, 0.0) or row.get("total") not in (None, 0, 0.0):
            if any(str(v).upper().find("ENT") < 0 for v in (row.get("race_scores") or {}).values()):
                return True
    return False


def db_url() -> str:
    url = os.environ.get("DATABASE_URL") or os.environ.get("DB_URL")
    if url:
        return url
    raise SystemExit("Set DB_URL or DATABASE_URL")


def resolve_row_class(cur, row: dict, py: bool, fleet: str):
    label = (row.get("class_label") or "").strip()
    cid, cname, used = sailwave.resolve_label(cur, label)
    if cid is not None:
        return cid, cname or used
    if py and fleet == "fast":
        return FAST_CLASS_ID, "Fast Fleet"
    return None, label


def existing_rid(cur, event_name: str, year: int, cal: dict | None, fleet: str) -> str | None:
    if cal and cal.get("kind") == "interclub" and year == 2024:
        return "2024-10-06-glyc-interclubregatta"
    if cal and cal.get("kind") == "eden" and year == 2026:
        return "2026-03-29-eden-district-inter-schools"
    key = norm_name(event_name)
    if not key:
        return None
    tokens = [t for t in key.split() if len(t) > 2][:4]
    if not tokens:
        return None
    like = "%" + "%".join(tokens) + "%"
    cur.execute(
        """
        SELECT r.regatta_id,
               (SELECT count(*) FROM public.results x WHERE x.regatta_id=r.regatta_id) AS n
        FROM public.regattas r
        WHERE r.host_club_id=%s AND r.year=%s
          AND lower(r.event_name) LIKE %s
        ORDER BY n DESC
        LIMIT 3
        """,
        (HOST_CLUB_ID, year, like),
    )
    rows = cur.fetchall() or []
    for row in rows:
        rid = row["regatta_id"]
        n = int(row["n"] or 0)
        if n <= 0:
            return rid
        cur.execute(
            "SELECT count(*) AS n FROM public.results WHERE regatta_id=%s AND block_id=%s",
            (rid, f"{rid}:{fleet}"),
        )
        fleet_n = int((cur.fetchone() or {}).get("n") or 0)
        if fleet_n == 0 and fleet in ("fast", "slow", "high", "primary", "junior"):
            return rid
        if n > 0:
            return rid
    return None


def ensure_regatta(cur, rid: str, event_name: str, start: date, end: date, source_url: str, as_at, year: int):
    cur.execute("SELECT regatta_id, start_date, end_date FROM public.regattas WHERE regatta_id=%s", (rid,))
    existing = cur.fetchone()
    if existing:
        cur.execute(
            """
            UPDATE public.regattas SET
              source_url=COALESCE(NULLIF(source_url,''), %s),
              source_platform='sailwave',
              import_status='parsed',
              origin=COALESCE(origin, 'club'),
              result_status=COALESCE(NULLIF(result_status,''), 'Provisional'),
              as_at_time=COALESCE(as_at_time, %s),
              scoring_system=COALESCE(scoring_system, 'Appendix A'),
              host_club_id=COALESCE(host_club_id, %s),
              host_club_code=COALESCE(host_club_code, %s),
              host_club_name=COALESCE(host_club_name, %s),
              updated_at=NOW()
            WHERE regatta_id=%s
            """,
            (source_url, as_at, HOST_CLUB_ID, HOST_CLUB_CODE, HOST_CLUB_NAME, rid),
        )
        return False
    cur.execute(
        """
        INSERT INTO public.regattas (
          regatta_id, event_name, year, regatta_type,
          host_club_id, host_club_code, host_club_name,
          start_date, end_date, result_status, as_at_time,
          scoring_system, source_platform, source_url, origin, import_status,
          ranking_eligible
        ) VALUES (
          %s,%s,%s,'Club',
          %s,%s,%s,
          %s,%s,'Provisional',%s,
          'Appendix A','sailwave',%s,'club','parsed',
          false
        )
        """,
        (
            rid, event_name, year,
            HOST_CLUB_ID, HOST_CLUB_CODE, HOST_CLUB_NAME,
            start, end, as_at, source_url,
        ),
    )
    return True


def link_event(cur, event_id, rid: str, event_name: str, start: date, end: date, year: int):
    if event_id:
        cur.execute(
            """
            UPDATE public.events SET
              regatta_id=%s, results_url=%s, host_club_id=COALESCE(host_club_id, %s)
            WHERE event_id=%s AND (regatta_id IS NULL OR regatta_id=%s)
            """,
            (rid, "https://sailingsa.co.za/regatta/" + rid, HOST_CLUB_ID, int(event_id), rid),
        )
        return
    cur.execute("SELECT event_id FROM public.events WHERE regatta_id=%s", (rid,))
    if cur.fetchone():
        return
    cur.execute(
        """
        INSERT INTO public.events (
          source, source_event_id, event_name, start_date, end_date, event_year,
          venue_raw, host_club_id, host_club_name_raw, event_status, regatta_id,
          origin, category, entry_open, results_url
        ) VALUES (
          'club',%s,%s,%s,%s,%s,
          %s,%s,%s,'unknown',%s,
          'club','Club',false,%s
        )
        """,
        (
            "glyc-" + rid, event_name, start, end, year,
            HOST_CLUB_NAME, HOST_CLUB_ID, HOST_CLUB_CODE, rid,
            "https://sailingsa.co.za/regatta/" + rid,
        ),
    )


def ingest_sheet(cur, item: dict, html: str, rows: list[dict], meta: dict, cal: dict | None) -> dict:
    from results_ingestion_common import record_ingestion_issue

    year = (cal or {}).get("year") or meta.get("year") or datetime.now(TZ).year
    if cal and cal.get("start") and not str(cal["start"]).endswith("-01-01"):
        start = date.fromisoformat(cal["start"])
        end = date.fromisoformat(cal["end"])
        if cal.get("kind") == "interclub" and cal.get("year") in (2025, 2026) and cal.get("event_id") is None:
            # Prefer sheet as-at / title year; keep month window unless as_at exists.
            if meta.get("as_at"):
                try:
                    end = datetime.strptime(meta["as_at"][:10], "%Y-%m-%d").date()
                    start = end
                except ValueError:
                    pass
    else:
        if meta.get("as_at"):
            try:
                end = datetime.strptime(meta["as_at"][:10], "%Y-%m-%d").date()
            except ValueError:
                end = date(int(year), 12, 31)
        else:
            end = date(int(year), 12, 31)
        start = end
        if cal:
            start = date.fromisoformat(cal["start"])
            end = date.fromisoformat(cal["end"])
    event_name = item.get("label") or meta.get("title") or "GLYC results"
    event_name = re.sub(r"^Sailwave results for\s+", "", event_name, flags=re.I)
    event_name = re.sub(r"\s+at\s+George Lakes.*$", "", event_name, flags=re.I).strip()
    fleet = fleet_tail(item.get("label") or "", item["url"])
    if cal and cal.get("kind") == "interclub":
        event_name = f"{year} GLYC Interclub Regatta"
        if "slow" in item["url"].lower() or "slow" in (item.get("label") or "").lower():
            fleet = "slow"
        else:
            fleet = "fast"
        rid = f"{end.isoformat()}-glyc-interclubregatta"
        if cal.get("year") == 2024:
            rid = "2024-10-06-glyc-interclubregatta"
    elif cal and cal.get("kind") == "eden":
        event_name = f"{year} Eden District Inter Schools Regatta"
        rid = f"{end.isoformat()}-glyc-eden-interschools"
        if year == 2026:
            rid = "2026-03-29-eden-district-inter-schools"
    elif cal and cal.get("kind") == "mbsc":
        event_name = f"{year} MBSC Interschools"
        rid = f"{start.isoformat()}-mbsc-interschools"
    else:
        rid = f"{end.isoformat()}-glyc-{slugify(event_name)}"
    matched = existing_rid(cur, event_name, int(year), cal, fleet)
    if matched:
        rid = matched
    as_at = meta.get("as_at") or datetime.now(TZ).replace(microsecond=0).strftime("%Y-%m-%d %H:%M:%S")
    created = ensure_regatta(cur, rid, event_name, start, end, item["url"], as_at, int(year))
    link_event(cur, (cal or {}).get("event_id"), rid, event_name, start, end, int(year))

    bid = f"{rid}:{fleet}"
    cur.execute("SELECT count(*) AS n FROM public.results WHERE regatta_id=%s", (rid,))
    already = int((cur.fetchone() or {}).get("n") or 0)
    cur.execute("SELECT count(*) AS n FROM public.results WHERE regatta_id=%s AND block_id=%s", (rid, bid))
    fleet_already = int((cur.fetchone() or {}).get("n") or 0)
    if fleet_already:
        return {"rid": rid, "skipped": "fleet_already_has_results", "already": fleet_already}
    if already and fleet not in ("fast", "slow", "high", "primary", "junior") and not created:
        return {"rid": rid, "skipped": "already_has_results", "already": already}
    fleet_label = {"fast": "Fast Fleet", "slow": "Slow Fleet"}.get(fleet, (item.get("label") or "Overall")[:40])
    block_class_id = FAST_CLASS_ID if fleet == "fast" else None
    block_class_name = "Fast Fleet" if fleet == "fast" else fleet_label
    races_sailed = meta.get("sailed") or 0
    discard_count = meta.get("discards") or 0
    to_count = meta.get("to_count") or max(races_sailed - discard_count, 0)
    cur.execute(
        """
        INSERT INTO public.regatta_blocks (
          block_id, regatta_id, class_original, class_canonical, fleet_label,
          class_id, races_sailed, discard_count, to_count, scoring_system,
          rating_system, block_label_raw, entries_raced, entries_closed
        ) VALUES (
          %s,%s,%s,%s,%s,
          %s,%s,%s,%s,'Appendix A',
          %s,%s,%s,false
        )
        ON CONFLICT (block_id) DO UPDATE SET
          races_sailed=EXCLUDED.races_sailed,
          discard_count=EXCLUDED.discard_count,
          to_count=EXCLUDED.to_count,
          entries_raced=EXCLUDED.entries_raced,
          rating_system=EXCLUDED.rating_system
        """,
        (
            bid, rid, block_class_name, block_class_name, fleet_label,
            block_class_id, races_sailed, discard_count, to_count,
            "PY" if meta.get("py") else None, item.get("label") or fleet_label, len(rows),
        ),
    )
    added = 0
    skipped_class = 0
    for row in rows:
        cid, cname = resolve_row_class(cur, row, bool(meta.get("py")), fleet)
        if cid is None:
            record_ingestion_issue(cur, rid, item["url"], row.get("class_label") or "(blank)", {"helm": row.get("helm_name")}, "OPEN")
            skipped_class += 1
            continue
        cur.execute("SELECT is_race_class FROM public.classes WHERE class_id=%s", (cid,))
        race_row = cur.fetchone()
        is_race = True if race_row is None else race_row["is_race_class"]
        if is_race is False:
            record_ingestion_issue(
                cur, rid, item["url"], row.get("class_label") or cname or "(family)",
                {"helm": row.get("helm_name"), "class_id": cid}, "OPEN",
            )
            skipped_class += 1
            continue
        payload = {
            "regatta_id": rid,
            "race_scores": row.get("race_scores") or {},
            "rank": row.get("rank"),
            "total_points_raw": row.get("total"),
            "nett_points_raw": row.get("nett"),
        }
        stored = raced_decision_for_write(payload)["stored_raced"]
        cur.execute(
            """
            SELECT result_id FROM public.results
            WHERE regatta_id=%s AND block_id=%s
              AND LOWER(TRIM(COALESCE(sail_number,''))) = LOWER(TRIM(%s))
              AND LOWER(TRIM(COALESCE(helm_name,''))) = LOWER(TRIM(%s))
            LIMIT 1
            """,
            (rid, bid, row.get("sail_number") or "", row.get("helm_name") or ""),
        )
        found = cur.fetchone()
        if found:
            continue
        cur.execute(
            """
            INSERT INTO public.results (
              regatta_id, block_id, rank, fleet_label, class_original, class_canonical,
              class_id, sail_number, helm_name, crew_name, club_raw,
              races_sailed, discard_count, ranks_sailed, raced,
              race_scores, total_points_raw, nett_points_raw,
              result_status, as_at_time, event_name, start_date, end_date,
              host_club_name, entry_source
            ) VALUES (
              %s,%s,%s,%s,%s,%s,
              %s,%s,%s,%s,%s,
              %s,%s,%s,%s,
              %s::jsonb,%s,%s,
              'Provisional',%s,%s,%s,%s,
              %s,%s
            )
            RETURNING result_id
            """,
            (
                rid, bid, row.get("rank"), fleet_label, cname, cname,
                cid, row.get("sail_number") or "", row.get("helm_name") or "",
                row.get("crew_name") or "", row.get("club_raw") or HOST_CLUB_CODE,
                races_sailed, discard_count, races_sailed, stored,
                json.dumps(row.get("race_scores") or {}), row.get("total"), row.get("nett"),
                as_at, event_name, start, end, HOST_CLUB_NAME, ENTRY_SOURCE,
            ),
        )
        new_id = (cur.fetchone() or {}).get("result_id")
        if new_id:
            apply_participation_on_insert(cur, int(new_id), rid, payload)
            added += 1
    return {"rid": rid, "fleet": fleet, "added": added, "skipped_class": skipped_class, "rows": len(rows), "created": created}


def want_item(item: dict, meta: dict, cal: dict | None, mode: str, since: int) -> bool:
    year = (cal or {}).get("year") or meta.get("year")
    um = re.search(r"(20\d{2})", item["url"])
    if year is None and um:
        year = int(um.group(1))
    if mode == "calendar":
        return bool(cal)
    if mode == "recent":
        return bool(year and int(year) >= since)
    if mode == "calendar-and-recent":
        return bool(cal) or bool(year and int(year) >= since)
    return True


def main() -> int:
    apply = "--apply" in sys.argv
    mode = "catalog"
    since = 2022
    for a in sys.argv[1:]:
        if a.startswith("--mode="):
            mode = a.split("=", 1)[1]
        if a.startswith("--since="):
            since = int(a.split("=", 1)[1])
    print("harvesting indexes…")
    links = harvest_links()
    print("sheets", len(links))
    catalog = []
    to_ingest = []
    for item in links:
        try:
            data = fetch(item["url"])
        except Exception as exc:
            catalog.append({**item, "status": "fetch_fail", "error": str(exc)})
            continue
        html = data.decode("utf-8", "replace")
        if not html.strip():
            html = data.decode("latin-1", "replace")
        meta = parse_meta(html)
        _kind, rows = sailwave.parse_upload(Path(item["url"]).name, data)
        scored = has_real_scores(rows)
        cal = calendar_match(item, meta)
        rec = {
            **item,
            "status": "ok" if rows else "no_rows",
            "rows": len(rows),
            "scored": scored,
            "sha256": hashlib.sha256(data).hexdigest(),
            **meta,
            "calendar": cal,
        }
        catalog.append(rec)
        if rows and scored and want_item(item, meta, cal, mode, since) and is_glyc_hosted_sheet(item, meta):
            to_ingest.append((item, html, rows, meta, cal, data))
        print(
            f"{rec['status']:10} rows={len(rows):3} scored={int(scored)} cal={cal['kind'] if cal else '-'} {item['label'][:50]} {item['url']}"
        )
    CATALOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CATALOG_PATH.write_text(json.dumps(catalog, indent=2, default=str) + "\n", encoding="utf-8")
    print("catalog", CATALOG_PATH, "n", len(catalog), "ingest_candidates", len(to_ingest), "mode", mode)

    if mode == "catalog" and not apply:
        return 0
    if not apply:
        print("DRY RUN — pass --apply to write")
        for item, html, rows, meta, cal, data in to_ingest:
            print(" WOULD", item["url"], "rows", len(rows), "cal", cal)
        return 0

    import psycopg2
    import psycopg2.extras

    conn = psycopg2.connect(db_url())
    conn.autocommit = False
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    results = []
    try:
        for item, html, rows, meta, cal, data in to_ingest:
            try:
                out = ingest_sheet(cur, item, html, rows, meta, cal)
                conn.commit()
                results.append({"url": item["url"], **out})
                print("INGEST", out)
            except Exception as exc:
                conn.rollback()
                err = {"url": item["url"], "error": "%s: %s" % (type(exc).__name__, exc)}
                results.append(err)
                print("INGEST_FAIL", err)
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    print("applied", len(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
