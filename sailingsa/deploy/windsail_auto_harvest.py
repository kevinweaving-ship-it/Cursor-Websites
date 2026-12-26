#!/usr/bin/env python3
"""Fetch scored Windsail series and add them to SailingSA.

Newest missing first, oldest last. Ingest only 100% accurate parses
(real scores, dates, sequential ranks, explicit classes). Family-only
Optimist/ILCA, ENT-only, rank gaps, and unmapped classes keep the source
HTML + URL in phase2 for a later pass. Origin is sas or club.
Existing SailingSA events are never overwritten.
"""
from __future__ import annotations

import csv
import html as htmllib
import json
import re
import ssl
import sys
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

_DEPLOY = Path(__file__).resolve().parent
_ROOT = Path(__file__).resolve().parents[2]
LIVE_ROOT = Path("/var/www/sailingsa")
for _p in (_DEPLOY, _ROOT, LIVE_ROOT):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from results_source_stash import save_source  # noqa: E402
from sailingsa.backend.participation import apply_participation_on_insert  # noqa: E402

APPLY = "--apply" in sys.argv
PROBE = None
if "--probe" in sys.argv:
    PROBE = int(sys.argv[sys.argv.index("--probe") + 1])
STATE_DIR = Path("/var/lib/sailingsa/windsail-harvest")
STATE_PATH = STATE_DIR / "state.json"
START_AFTER = 0
EMPTY_STOP = 8
ASSIST_PATHS = [
    Path("/var/www/sailingsa/deploy/data/windsail/windsail_assist.csv"),
    _DEPLOY / "data" / "windsail" / "windsail_assist.csv",
    LIVE_ROOT / "deploy" / "data" / "windsail" / "windsail_assist.csv",
]
SAST = ZoneInfo("Africa/Johannesburg")
UA = "SailingSA-WindsailHarvest/1.0"
SSL = ssl._create_unverified_context()
BASE = "https://windsail.co.za"
BARE_OPTIMIST = {"optimist", "oppi"}
BARE_ILCA = {"ilca", "laser", "laser/ilca", "ilca/laser", "laser ilca", "ilca laser"}
ILCA_FAMILY = ("Ilca 7", "ILCA 7", "Ilca 6", "ILCA 6", "ILCA 4", "Ilca 4")
STOP_WORDS = {
    "racing", "fleet", "class", "the", "and", "results", "sa", "sailing",
    "championship", "championships", "2024", "2025", "2026", "2027",
}


def now_sast() -> datetime:
    return datetime.now(SAST)


def log(msg: str) -> None:
    print(f"{now_sast().isoformat(timespec='seconds')} {msg}", flush=True)


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, context=SSL, timeout=30) as resp:
        return resp.read().decode("latin-1", "replace")


def clean_text(s: str) -> str:
    s = htmllib.unescape(re.sub(r"<[^>]+>", "", s or ""))
    s = s.replace("\xa0", " ").replace("Â", "")
    return re.sub(r"\s+", " ", s).strip()


def stem(word: str) -> str:
    if word.endswith("s") and len(word) > 4:
        return word[:-1]
    return word


def norm(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def tokens(s: str) -> set[str]:
    return {stem(w) for w in norm(s).split() if w not in STOP_WORDS and not w.isdigit()}


def collapse(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").lower())


def parse_score(raw: str) -> str:
    s = clean_text(raw).replace(",", ".")
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([A-Z]{2,4})?$", s)
    if not m:
        return s
    val = f"{float(m.group(1)):.1f}"
    return f"{val} {m.group(2)}" if m.group(2) else val


def parse_series(raw: str) -> tuple[str, str, list[dict]]:
    title = ""
    rating = ""
    m = re.search(r"Ratings:([^,<]+)", raw)
    if m:
        rating = clean_text(m.group(1))
    fleets = []
    parts = re.split(r'<p align=center><font style="font-size:15px;font-weight:bold;">', raw)
    i = 1
    while i < len(parts):
        chunk = parts[i]
        label = clean_text(chunk.split("</font>", 1)[0])
        if not title:
            title = label
        if "<table border=1" not in chunk:
            i += 1
            continue
        table = chunk.split("<table border=1", 1)[1].rsplit("</table>", 1)[0]
        sailed = re.search(r"Sailed:(\d+),\s*Discards:(\d+),\s*To count:(\d+)", table)
        header_races = len(re.findall(r">Race \d+<", table))
        rows = []
        for tr in re.findall(r"<tr><td>\d+(?:st|nd|rd|th)</td>.*?</tr>", table, re.S):
            tds = re.findall(r"<td>(.*?)</td>", tr, re.S)
            if len(tds) < 11:
                continue
            rank_txt = clean_text(tds[0])
            rank_m = re.match(r"(\d+)", rank_txt)
            if not rank_m:
                continue
            rows.append(
                {
                    "rank": int(rank_m.group(1)),
                    "boat": clean_text(tds[2]),
                    "class_original": clean_text(tds[3]),
                    "sail": clean_text(tds[4]),
                    "club": clean_text(tds[5]),
                    "helm": clean_text(tds[6]),
                    "crew": clean_text(tds[7]),
                    "handicap": clean_text(tds[8]),
                    "scores": [parse_score(x) for x in tds[9:-2]],
                    "total": clean_text(tds[-2]),
                    "nett": clean_text(tds[-1]),
                }
            )
        max_scores = max((len(r["scores"]) for r in rows), default=header_races)
        fleets.append(
            {
                "fleet_label": label,
                "races_sailed": max(header_races, max_scores, int(sailed.group(1)) if sailed else 0),
                "discard_count": int(sailed.group(2)) if sailed else 0,
                "to_count": int(sailed.group(3)) if sailed else 0,
                "rows": rows,
            }
        )
        i += 1
    return title, rating, fleets


def race_links(raw: str, sid: int) -> list[tuple[str, str]]:
    found = re.findall(rf"href=\?sid={sid}&rc=(\d+)&rn=(\d+)", raw)
    if not found:
        found = re.findall(r"rc=(\d+)&(?:amp;)?rn=(\d+)", raw)
    return sorted(set(found), key=lambda x: int(x[1]))


def race_meta(rc: str) -> dict:
    raw = fetch(f"{BASE}/results.php?regattaid={rc}&rt=1")
    text = clean_text(raw)
    dates = re.findall(r"20\d{2}-\d{2}-\d{2}", text)
    host = ""
    m = re.search(r"FLEET\s+([A-Za-z0-9]{2,12})\s+-\s+", text)
    if m:
        host = m.group(1).strip()
    return {"date": dates[0] if dates else "", "host": host}


def real_scores(fleets: list[dict]) -> bool:
    scored = 0
    rows = 0
    for fleet in fleets:
        for row in fleet["rows"]:
            rows += 1
            for score in row["scores"]:
                if score and "ENT" not in score and re.search(r"[1-9]", score):
                    scored += 1
    return rows > 0 and scored > 0


def is_handicap(rating: str, fleets: list[dict]) -> bool:
    # Windsail prints Ratings:TCF on ordinary one-design sheets. That is not handicap.
    if rating and re.search(r"PORTSMOUTH|ZA-NKA|SCHRS", rating, re.I):
        return True
    values = set()
    classes = set()
    for fleet in fleets:
        for row in fleet["rows"]:
            classes.add((row["class_original"] or "").strip().lower())
            hc = (row["handicap"] or "").strip()
            if hc:
                values.add(hc)
    if len(classes) > 1:
        return True
    varied = {v for v in values if v not in {"1", "1.0", "1.00", "1.000", "1.0000"}}
    return bool(varied)


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-") or "event"


def raced_from_scores(scores: list[str]) -> bool:
    for s in scores:
        if s and not re.search(r"\b(DNC|DNS|DNF|RET|ENT)\b", s):
            return True
    return False


class ClassMap:
    def __init__(self, cur):
        cur.execute("SELECT class_id, class_name FROM classes")
        self.by_name = {}
        self.by_collapse = {}
        self.id_name = {}
        for cid, name in cur.fetchall():
            self.id_name[cid] = name
            self.by_name[name.lower()] = (name, cid)
            self.by_collapse[collapse(name)] = (name, cid)
        cur.execute("SELECT alias, class_id FROM class_aliases")
        self.alias = {}
        self.alias_collapse = {}
        for alias, cid in cur.fetchall():
            if cid == 1:
                continue
            self.alias[alias.lower()] = cid
            self.alias_collapse[collapse(alias)] = cid

    def named(self, name: str):
        found = self.by_name.get(name.lower())
        if found and found[1] != 1:
            return found
        return None

    def resolve(self, raw):
        key = (raw or "").strip().lower()
        if key in ("h14", "hobie 14"):
            return self.named("hobie 14")
        if key in ("laser radial",):
            return self.named("ilca 6")
        if key in ("laser 4.7", "laser 4"):
            return self.named("ilca 4")
        if key in self.by_name and self.by_name[key][1] != 1:
            return self.by_name[key]
        if key in self.alias:
            cid = self.alias[key]
            return self.id_name[cid], cid
        collapsed = collapse(key)
        if collapsed in self.by_collapse and self.by_collapse[collapsed][1] != 1:
            return self.by_collapse[collapsed]
        if collapsed in self.alias_collapse:
            cid = self.alias_collapse[collapsed]
            return self.id_name[cid], cid
        if len(collapsed) >= 12:
            hits = {
                cid
                for alias, cid in self.alias_collapse.items()
                if alias.startswith(collapsed) or (collapsed.startswith(alias) and len(alias) >= 12)
            }
            if len(hits) == 1:
                cid = hits.pop()
                return self.id_name[cid], cid
        return None


class Matcher:
    def __init__(self, cur):
        cur.execute(
            """
            SELECT sa_sailing_id, COALESCE(full_name,''), COALESCE(first_name,''), COALESCE(last_name,'')
            FROM sas_id_personal
            WHERE sa_sailing_id IS NOT NULL
            """
        )
        self.by_full = defaultdict(list)
        self.by_fl = defaultdict(list)
        self.by_id = {}
        for sid, full, first, last in cur.fetchall():
            try:
                iid = int(sid)
            except (TypeError, ValueError):
                continue
            rec = {"id": iid, "full": full, "first": first, "last": last}
            self.by_id[iid] = rec
            if norm(full):
                self.by_full[norm(full)].append(rec)
            if first and last:
                self.by_fl[(norm(first), norm(last))].append(rec)
        cur.execute(
            """
            SELECT sail_number, class_canonical, helm_sa_sailing_id, helm_name
            FROM results
            WHERE sail_number IS NOT NULL AND helm_sa_sailing_id IS NOT NULL
            """
        )
        self.by_sail = defaultdict(set)
        for sail, klass, hid, hname in cur.fetchall():
            try:
                self.by_sail[(str(sail or "").lstrip("0") or "0", norm(klass or ""), norm(hname or ""))].add(int(hid))
            except (TypeError, ValueError):
                continue

    def resolve(self, name: str, sail: str = "", klass: str = "") -> dict:
        raw = (name or "").strip()
        n = norm(raw)
        if not n:
            return {"id": None, "name": raw}
        hits = self.by_full.get(n) or []
        ids = {h["id"] for h in hits}
        if len(ids) == 1:
            rec = hits[0]
            return {"id": rec["id"], "name": rec["full"] or raw}
        parts = n.split()
        if len(parts) >= 2:
            hits = self.by_fl.get((parts[0], parts[-1])) or []
            ids = {h["id"] for h in hits}
            if len(ids) == 1:
                rec = hits[0]
                return {"id": rec["id"], "name": rec["full"] or raw}
        sail_key = (str(sail or "").lstrip("0") or "0", norm(klass), n)
        prior = self.by_sail.get(sail_key) or set()
        if len(prior) == 1:
            kid = next(iter(prior))
            rec = self.by_id.get(kid)
            return {"id": kid, "name": (rec["full"] if rec else raw) or raw}
        return {"id": None, "name": raw}


def split_crew(crew: str) -> list[str]:
    return [p.strip() for p in re.split(r"[,/]", crew or "") if p.strip()]


def family_majority(cur, matcher, rows, names):
    votes = Counter()
    for row in rows:
        helm = matcher.resolve(row["helm"], row["sail"], "")
        if not helm["id"]:
            continue
        cur.execute(
            """
            SELECT class_canonical, count(*)
            FROM results
            WHERE helm_sa_sailing_id=%s AND class_canonical = ANY(%s)
            GROUP BY 1
            """,
            (helm["id"], list(names)),
        )
        sailor = dict(cur.fetchall())
        if sailor:
            votes[max(sailor, key=sailor.get)] += 1
    total = sum(votes.values())
    if total == 0:
        return None
    winner, n = votes.most_common(1)[0]
    if n / total <= 0.5:
        return None
    return winner


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text())
    return {"last_sid": START_AFTER, "held": {}}


def save_state(state: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n")


def already_have(cur, sid: int, title: str, year: int | None) -> str | None:
    cur.execute(
        "SELECT regatta_id FROM regattas WHERE source_url ILIKE %s LIMIT 1",
        (f"%sid={sid}%",),
    )
    row = cur.fetchone()
    if row:
        return row[0]
    if not title or not year:
        return None
    cur.execute(
        """
        SELECT regatta_id, event_name
        FROM regattas
        WHERE year=%s OR EXTRACT(YEAR FROM start_date)=%s
        """,
        (year, year),
    )
    want = tokens(title)
    if len(want) < 2:
        return None
    for rid, name in cur.fetchall():
        have = tokens(name)
        if want <= have or have <= want or (len(want & have) >= 2 and len(want & have) / len(want) >= 0.6):
            return rid
    return None


def resolve_host(cur, printed: str):
    code = (printed or "").strip()
    if not code or code.lower() in {"seriesorganiser", "organiser", "organizer"}:
        return None, None, None
    cur.execute(
        """
        SELECT club_id, club_abbrev, club_fullname
        FROM clubs
        WHERE upper(club_abbrev)=upper(%s)
        LIMIT 1
        """,
        (code,),
    )
    row = cur.fetchone()
    if not row:
        return None, None, None
    return row[0], row[1], row[2]


def origin_for(title: str) -> str:
    blob = (title or "").lower()
    if re.search(r"national|championship|interschool|inter.school|interclub|inter club|province|grand slam|sas ", blob):
        return "sas"
    return "club"


def map_row(cur, classes, matcher, row, fleet_rows):
    raw = (row["class_original"] or "").strip()
    key = raw.lower()
    if key in BARE_OPTIMIST or key in BARE_ILCA:
        return None
    return classes.resolve(raw)


def stored_class_original(printed: str, mapped_name: str) -> str:
    key = (printed or "").strip().lower()
    if key in BARE_OPTIMIST or key in BARE_ILCA:
        return mapped_name
    return printed


def publish(cur, sid, title, rating, fleets, start, end, host, matcher, classes) -> str:
    year = int(end[:4])
    host_id, host_code, host_name = host
    host_slug = (host_code or "windsail").lower()
    regatta_id = f"{end}-{host_slug}-{slugify(title)}"
    source_url = f"https://www.windsail.co.za/resultsseries.php?sid={sid}"
    cur.execute("SELECT 1 FROM regattas WHERE regatta_id=%s OR source_url ILIKE %s", (regatta_id, f"%sid={sid}%"))
    if cur.fetchone():
        raise RuntimeError(f"already exists {regatta_id}")

    prepared = []
    class_names = set()
    for fleet in fleets:
        ranks = [r["rank"] for r in fleet["rows"]]
        if ranks != list(range(1, len(ranks) + 1)):
            raise RuntimeError(f"rank gap {fleet['fleet_label']}")
        for row in fleet["rows"]:
            if fleet["races_sailed"] and len(row["scores"]) < fleet["races_sailed"]:
                raise RuntimeError(f"short score row {fleet['fleet_label']} rank {row['rank']}")
            mapped = map_row(cur, classes, matcher, row, fleet["rows"])
            if not mapped or mapped[1] in (None, 1):
                raise RuntimeError(f"unmapped class {row['class_original']}")
            class_names.add(mapped[0])
            helm = matcher.resolve(row["helm"], row["sail"], mapped[0])
            crews = [matcher.resolve(c, row["sail"], mapped[0]) for c in split_crew(row["crew"])]
            item = dict(row)
            item["mapped"] = mapped
            item["helm_res"] = helm
            item["crew_res"] = crews
            prepared.append((fleet, item))

    handicap = is_handicap(rating, fleets)
    scoring = f"{rating} Appendix A" if handicap and rating else "Appendix A"
    result_type = "TIME_HANDICAP" if handicap else "LOW_POINT"
    today = now_sast().date().isoformat()
    status = "Provisional" if end >= today else "Final"
    layout = "single_class" if len(class_names) == 1 else "multi_class"
    cur.execute("SELECT COALESCE(MAX(regatta_number),0) FROM regattas WHERE regatta_number < 10000")
    next_no = int(cur.fetchone()[0]) + 1
    cur.execute(
        """
        INSERT INTO regattas (
          regatta_id, regatta_number, event_name, year, host_club_id, host_club_code, host_club_name,
          start_date, end_date, result_status, as_at_time, source_url, file_type, import_status,
          scoring_system, source_platform, result_type, class_layout, fleet_classes, origin, manually_parsed
        ) VALUES (
          %s,%s,%s,%s,%s,%s,%s,
          %s,%s,%s, NULL, %s, 'HTML', 'imported',
          %s, 'windsail', %s, %s, %s, %s, false
        )
        """,
        (
            regatta_id, next_no, title, year, host_id, host_code, host_name,
            start, end, status, source_url, scoring, result_type, layout,
            ", ".join(sorted(class_names)), origin_for(title),
        ),
    )
    for fi, fleet in enumerate(fleets):
        mapped_rows = [item for f, item in prepared if f is fleet]
        unique = sorted({r["mapped"][0] for r in mapped_rows})
        mixed = len(unique) > 1
        if mixed:
            block_class, block_class_id, class_original = "Open", 60, fleet["fleet_label"]
        else:
            block_class = unique[0]
            block_class_id = mapped_rows[0]["mapped"][1]
            class_original = block_class
        slug = slugify(fleet["fleet_label"]) or f"fleet{fi+1}"
        block_id = f"{regatta_id}:{slug}"
        cur.execute(
            """
            INSERT INTO regatta_blocks (
              block_id, regatta_id, class_original, class_canonical, fleet_label,
              races_sailed, discard_count, to_count, scoring_system, block_label_raw, class_id
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            (
                block_id, regatta_id, class_original, block_class,
                fleet["fleet_label"], fleet["races_sailed"], fleet["discard_count"],
                fleet["to_count"], scoring, fleet["fleet_label"], block_class_id,
            ),
        )
        entries = len(mapped_rows)
        for row in mapped_rows:
            scores = {f"R{i+1}": row["scores"][i] for i in range(len(row["scores"]))}
            crews = row["crew_res"]
            crew1 = crews[0] if crews else {"id": None, "name": None}
            crew2 = crews[1] if len(crews) > 1 else {"id": None, "name": None}
            crew3 = crews[2] if len(crews) > 2 else {"id": None, "name": None}
            cur.execute(
                """
                INSERT INTO results (
                  regatta_id, block_id, rank, fleet_label, class_original, class_canonical, class_id,
                  sail_number, boat_name, club_raw, helm_name, helm_sa_sailing_id,
                  crew_name, crew_sa_sailing_id, crew2_name, crew2_sa_sailing_id, crew3_name, crew3_sa_sailing_id,
                  races_sailed, discard_count, race_scores, total_points_raw, nett_points_raw,
                  handicap, ranks_sailed, raced, event_name, start_date, end_date, host_club_name,
                  result_status, match_status_helm, match_status_crew, identity_status, manually_parsed
                ) VALUES (
                  %s,%s,%s,%s,%s,%s,%s,
                  %s,%s,%s,%s,%s,
                  %s,%s,%s,%s,%s,%s,
                  %s,%s,%s,%s,%s,
                  %s,%s,%s,%s,%s,%s,%s,
                  %s, %s, %s, %s, false
                )
                RETURNING result_id
                """,
                (
                    regatta_id, block_id, row["rank"], fleet["fleet_label"],
                    stored_class_original(row["class_original"], row["mapped"][0]),
                    row["mapped"][0], row["mapped"][1],
                    row["sail"], row["boat"] or None, row["club"] or None,
                    row["helm_res"]["name"], row["helm_res"]["id"],
                    crew1["name"], crew1["id"], crew2["name"], crew2["id"], crew3["name"], crew3["id"],
                    fleet["races_sailed"], fleet["discard_count"], json.dumps(scores),
                    float(row["total"]) if re.match(r"^\d", row["total"] or "") else None,
                    float(row["nett"]) if re.match(r"^\d", row["nett"] or "") else None,
                    row["handicap"] or None,
                    entries, raced_from_scores(row["scores"]), title, start, end, host_name, status,
                    "matched" if row["helm_res"]["id"] else "unmatched",
                    "matched" if crew1["id"] else ("unmatched" if crew1["name"] else None),
                    "matched" if row["helm_res"]["id"] else "unmatched",
                ),
            )
            new_id = (cur.fetchone() or [None])[0]
            if new_id:
                payload = {
                    "regatta_id": regatta_id,
                    "race_scores": scores,
                    "rank": row["rank"],
                    "total_points_raw": row["total"],
                    "nett_points_raw": row["nett"],
                }
                apply_participation_on_insert(cur, int(new_id), regatta_id, payload)
    cur.execute(
        "SELECT class_canonical, class_id FROM results WHERE regatta_id=%s",
        (regatta_id,),
    )
    for klass, cid in cur.fetchall():
        if cid in (None, 1):
            raise RuntimeError(f"bad class after insert {klass} {cid}")
    return regatta_id


def inspect_sid(sid: int) -> dict:
    url = f"{BASE}/resultsseries.php?sid={sid}"
    raw = fetch(url)
    if len(raw) < 200 or "Sailed:" not in raw:
        return {"sid": sid, "kind": "empty", "url": url, "raw": raw}
    title, rating, fleets = parse_series(raw)
    links = race_links(raw, sid)
    dates = []
    host_printed = ""
    for rc, _rn in links:
        meta = race_meta(rc)
        if meta["date"]:
            dates.append(meta["date"])
        if meta["host"] and not host_printed:
            host_printed = meta["host"]
    return {
        "sid": sid,
        "kind": "series",
        "title": title,
        "rating": rating,
        "fleets": fleets,
        "dates": dates,
        "host_printed": host_printed,
        "rows": sum(len(f["rows"]) for f in fleets),
        "real": real_scores(fleets),
        "url": url,
        "raw": raw,
    }


def probe(sid: int) -> None:
    info = inspect_sid(sid)
    if info["kind"] == "empty":
        log(f"probe sid {sid} empty")
        return
    log(
        f"probe sid {sid} title={info['title']!r} rating={info['rating']!r} "
        f"fleets={len(info['fleets'])} rows={info['rows']} real={info['real']} "
        f"dates={info['dates']} host={info['host_printed'] or 'blank'}"
    )
    for fleet in info["fleets"]:
        classes = sorted({r["class_original"] for r in fleet["rows"]})
        ranks = [r["rank"] for r in fleet["rows"]]
        log(f"  fleet {fleet['fleet_label']!r} rows={len(fleet['rows'])} races={fleet['races_sailed']} classes={classes} ranks_ok={ranks == list(range(1, len(ranks)+1))}")


def assist_catalog() -> list[dict]:
    for path in ASSIST_PATHS:
        if path.exists():
            rows = list(csv.DictReader(path.open(encoding="utf-8", errors="replace")))
            log(f"assist {path} n={len(rows)}")
            return rows
    return []


def newest_clear_sids(rows: list[dict]) -> list[int]:
    ready = []
    for row in rows:
        if (row.get("parse_ready") or "").upper() != "YES":
            continue
        if (row.get("already_have_status") or "").upper() != "CLEAR":
            continue
        sid = int(row.get("sid") or 0)
        if not sid:
            continue
        ready.append((row.get("end_date") or row.get("start_date") or "", sid))
    ready.sort(reverse=True)
    return [sid for _end, sid in ready]


def stash_sid(info: dict, reason: str, extra: str = "") -> None:
    url = info.get("url") or f"{BASE}/resultsseries.php?sid={info.get('sid')}"
    raw = info.get("raw") or ""
    save_source(
        url,
        reason,
        [extra] if extra else [reason],
        data=raw.encode("utf-8", "replace") if raw else None,
        label=info.get("title") or "",
        extra={"sid": info.get("sid")},
    )


def db_connect():
    import os
    import psycopg2

    url = (os.environ.get("DB_URL") or os.environ.get("DATABASE_URL") or "").strip().strip('"').strip("'")
    if url:
        return psycopg2.connect(url)
    return psycopg2.connect(dbname="sailors_master", user="postgres")


def main() -> None:
    if PROBE is not None:
        probe(PROBE)
        return
    state = load_state()
    held = {str(k): v for k, v in (state.get("held") or {}).items()}
    conn = db_connect()
    conn.autocommit = False
    cur = conn.cursor()
    classes = ClassMap(cur)
    matcher = Matcher(cur)

    catalog = assist_catalog()
    todo = newest_clear_sids(catalog)
    review = [
        int(r["sid"])
        for r in catalog
        if (r.get("already_have_status") or "").upper() == "REVIEW" and r.get("sid")
    ]
    log(f"CLEAR newest-first {len(todo)} REVIEW-phase2-later {len(review)}")

    published = []
    for sid in todo:
        try:
            info = inspect_sid(sid)
        except Exception as exc:
            url = f"{BASE}/resultsseries.php?sid={sid}"
            save_source(url, "inspect_fail", [str(exc)], extra={"sid": sid})
            log(f"sid {sid} phase2: inspect_fail {exc}")
            continue
        if info["kind"] == "empty":
            held.pop(str(sid), None)
            stash_sid(info, "empty")
            log(f"sid {sid} empty")
            continue
        title = info["title"] or f"Windsail {sid}"
        year = int(info["dates"][-1][:4]) if info["dates"] else None
        existing = already_have(cur, sid, title, year)
        if existing:
            held.pop(str(sid), None)
            log(f"sid {sid} already on SSA {existing}")
            continue
        if not info["real"]:
            held[str(sid)] = {"reason": "no real scores yet", "title": title}
            stash_sid(info, "no_real_scores", title)
            log(f"sid {sid} phase2: no real scores ({title})")
            continue
        if not info["dates"]:
            held[str(sid)] = {"reason": "no race dates", "title": title}
            stash_sid(info, "no_race_dates", title)
            log(f"sid {sid} phase2: no race dates ({title})")
            continue
        start, end = min(info["dates"]), max(info["dates"])
        if start > end:
            held[str(sid)] = {"reason": "dates reversed", "title": title}
            stash_sid(info, "dates_reversed", title)
            log(f"sid {sid} phase2: dates reversed ({title})")
            continue
        try:
            host = resolve_host(cur, info["host_printed"])
            for fleet in info["fleets"]:
                ranks = [r["rank"] for r in fleet["rows"]]
                if ranks != list(range(1, len(ranks) + 1)):
                    raise RuntimeError(f"rank gap {fleet['fleet_label']}")
                for row in fleet["rows"]:
                    if not (row.get("helm") or "").strip():
                        raise RuntimeError(f"missing helm rank {row['rank']}")
                    mapped = map_row(cur, classes, matcher, row, fleet["rows"])
                    if not mapped or mapped[1] in (None, 1):
                        raise RuntimeError(f"unmapped class {row['class_original']}")
            if not APPLY:
                log(f"sid {sid} ready {title} {start}..{end} host={host[1] or 'blank'} origin={origin_for(title)} rows={info['rows']}")
                continue
            regatta_id = publish(
                cur, sid, title, info["rating"], info["fleets"], start, end, host, matcher, classes
            )
            conn.commit()
            held.pop(str(sid), None)
            published.append(regatta_id)
            log(f"sid {sid} published {regatta_id} origin={origin_for(title)}")
        except Exception as exc:
            conn.rollback()
            held[str(sid)] = {"reason": str(exc), "title": title}
            stash_sid(info, "parse_not_accurate", str(exc))
            log(f"sid {sid} phase2: {exc}")

    log(f"stashing {len(review)} REVIEW sheets for phase 2")
    for sid in sorted(review, reverse=True):
        url = f"{BASE}/resultsseries.php?sid={sid}"
        try:
            raw = fetch(url)
        except Exception as exc:
            save_source(url, "review_fetch_fail", [str(exc)], extra={"sid": sid})
            continue
        save_source(url, "review_not_clear", ["assist REVIEW"], data=raw.encode("utf-8", "replace"), extra={"sid": sid})

    state = {
        "last_sid": START_AFTER,
        "held": held,
        "checked_at": now_sast().isoformat(),
        "published": published,
    }
    if APPLY:
        save_state(state)
    log(f"done published={published or 'none'} held={len(held)} apply={APPLY}")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
