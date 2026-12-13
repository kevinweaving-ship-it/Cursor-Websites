#!/usr/bin/env python3
"""Load Windsail sid=572 live provisional scores onto 2026 Mirror Nationals.

Parent Event URL: /regatta/2026-12-13-ldyc-mirror-nationals
  result_status from parse (must stay Provisional until the event is Final)
  as_at from parse. One-design Mirror — H/C unused.

Idempotent. Re-run after an amended Windsail sheet: more races, blank skippers
that later get names, and name corrections all rematch. Similar names at the
sailor's claimed club (sas_id_personal club_1..club_5) are an extra check.
Does not rewrite origin, host, dates, or event_name. Never fills a blank
skipper from sail number alone.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime
from difflib import SequenceMatcher
from pathlib import Path
from zoneinfo import ZoneInfo


RID = "2026-12-13-ldyc-mirror-nationals"
EVENT_NAME = "2026 Mirror Nationals"
HOST_CLUB_ID = 85
HOST_CLUB_CODE = "LDYC"
HOST_CLUB_NAME = "Lake Deneys Yacht Club"
START = date(2026, 12, 13)
END = date(2026, 12, 15)
TZ = ZoneInfo("Africa/Johannesburg")
ENTRY_SOURCE = "windsail_sid_572"
EVENT_LOGO = "/artwork/Class Logo/Mirror-Class-Logo.png"
HOST_LOGO = "/artwork/Club Logo/LDYC.png"
CLASS_ID = 2
CLASS_NAME = "Mirror"
FLEET_LABEL = "Mirror\u00a0"
BLOCK_TAIL = "mirror"
AS_AT_TEXT = "2026-12-13 17:14:00+02"

HERE = Path(__file__).resolve().parent
PARSE_JSON = HERE / "parse_2026-12-13-ldyc-mirror-nationals.json"

INVERTED_DISPLAY = {
    29361: "Kimberly Dube",
    29909: "Nkosikhona Linda",
    29908: "Elethu Keke",
    12878: "Max Malan",
    29358: "Cody Smith",
    29943: "Ameera Abrahams",
    29859: "Zaydee Jones",
    2337: "Yestin Hundley",
}

# Sheet spellings that the first ingest left NULL. Rematch also uses SAS +
# previous Mirror results for names that appear on later amended sheets.
KNOWN_SHEET_SAS_IDS = {
    "cody smith": 29358,
    "ameerah abrahams": 29943,
    "ameera abrahams": 29943,
    "amiera abrahams": 29943,
    "zydee jones": 29859,
    "zaydee jones": 29859,
    "athenkosi mahlumba": 12512,
    "athenkosi mahluma": 12512,
    "athekhosi mahluma": 12512,
    "luke groenewaldt": 28173,
    "luke groenrwaldt": 28173,
    "luke groenewald": 28173,
    "cassidy cornberg": 28508,
    "cassidy comberg": 28508,
    "jayden arendse": 28121,
    "jaden arendse": 28121,
    "yestin hundley": 2337,
    "yestin hindley": 2337,
    "yestin hudley": 2337,
    "barry yestin hundley": 2337,
    "barry hundley": 2337,
}

_AUTO_SIM = 0.85
_CLUB_SIM = 0.73  # name floor when the sailor claimed this club (+0.12 bonus)
_CLUB_BONUS = 0.12
_FIRST_SIM = 0.80
_MARGIN = 0.06
_CLUB_FIELDS = ("club_1", "club_2", "club_3", "club_4", "club_5", "primary_club", "club")


def _norm_person_key(name: str) -> str:
    s = (name or "").strip().lower().replace("ë", "e").replace("ö", "o")
    if "," in s:
        last, first = [p.strip() for p in s.split(",", 1)]
        if first and last:
            s = "%s %s" % (first, last)
    return " ".join(s.split())


def _given_ok(sheet_first: str, rec: dict) -> bool:
    """Sheet first name may be a second/middle name (Yestin vs Barry Yestin)."""
    if not sheet_first:
        return True
    for g in rec.get("given") or [rec.get("first") or ""]:
        if g and (g == sheet_first or _sim(sheet_first, g) >= _FIRST_SIM):
            return True
    return False


def _first_last(key: str) -> tuple[str, str]:
    parts = key.split()
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], parts[-1]


def _sim(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def _display_from_full_name(full_name: str, sas_id=None) -> str:
    if sas_id is not None:
        try:
            override = INVERTED_DISPLAY.get(int(sas_id))
        except (TypeError, ValueError):
            override = None
        if override:
            return override
    s = (full_name or "").strip()
    if "," in s:
        last, first = [p.strip() for p in s.split(",", 1)]
        if first and last:
            return "%s %s" % (first, last)
    return s


def _club_key(club: str) -> str:
    s = (club or "").strip().upper()
    for token in (
        "IZIVUNGUVUNGU",
        "IZIVUNGU",
        "IZI - MSC",
        "IZI-MSC",
        "IZIMSC",
        "IZI MSC",
        "MSC IZIVUNGU",
        "ISIVUNGUVUNGU",
    ):
        if token in s or s == token:
            return "IZI"
    if s in ("IZI", "IV"):
        return "IZI"
    return s


def _claimed_clubs(row) -> set:
    out = set()
    for field in _CLUB_FIELDS:
        key = _club_key(row.get(field) or "")
        if key:
            out.add(key)
    return out


class SasMatcher:
    """Exact / known-map / unique fuzzy rematch. Blank names stay unmatched.

    Extra check: similar name among sailors who claimed the result club
    (sas_id_personal club_1..club_5, plus clubs they have raced for).
    """

    def __init__(self, sas_rows, mirror_rows=None):
        self.by_id = {}
        self.by_key = {}
        self.sas_list = []
        for row in sas_rows or []:
            sid = row.get("sa_sailing_id")
            if sid is None or str(sid).strip() == "":
                continue
            try:
                sid_int = int(str(sid).strip())
            except ValueError:
                continue
            full = _display_from_full_name(row.get("full_name") or "", sid_int)
            first = _norm_person_key(row.get("first_name") or "")
            second = _norm_person_key(row.get("second_name") or "")
            last = _norm_person_key(row.get("last_name") or "")
            key = _norm_person_key(full) or (" ".join(p for p in (first, last) if p))
            given = [p for p in (first, second) if p]
            for tok in key.split()[:-1] if key else []:
                if tok not in given:
                    given.append(tok)
            keys = {k for k in (key,) if k}
            if last:
                for g in given:
                    keys.add("%s %s" % (g, last))
                if first and second:
                    keys.add("%s %s %s" % (first, second, last))
            rec = {
                "id": sid_int,
                "display": full or (" ".join(p for p in (first, last) if p)),
                "key": key,
                "keys": keys,
                "given": given,
                "claimed": _claimed_clubs(row),
            }
            rec["first"], rec["last"] = _first_last(key)
            self.by_id[sid_int] = rec
            for k in keys:
                if not k:
                    continue
                old = self.by_key.get(k)
                if old is None or _sas_rec_rank(rec) > _sas_rec_rank(old):
                    self.by_key[k] = rec
            self.sas_list.append(rec)
        self.mirror = []
        for row in mirror_rows or []:
            sid = row.get("sas") or row.get("sa_sailing_id")
            name = row.get("name") or row.get("helm_name") or row.get("crew_name")
            if sid is None or not name:
                continue
            try:
                sid_int = int(str(sid).strip())
            except ValueError:
                continue
            key = _norm_person_key(name)
            club = _club_key(row.get("club") or row.get("club_raw") or "")
            rec = {
                "id": sid_int,
                "display": self.by_id.get(sid_int, {}).get("display") or name,
                "key": key,
                "club": club,
            }
            rec["first"], rec["last"] = _first_last(key)
            rec["given"] = [p for p in key.split()[:-1]] if key else []
            rec["keys"] = {key} if key else set()
            self.mirror.append(rec)
            if club and sid_int in self.by_id:
                self.by_id[sid_int]["claimed"].add(club)

    def display(self, sas_id, fallback=""):
        rec = self.by_id.get(int(sas_id)) if sas_id is not None else None
        if rec:
            return rec["display"]
        return fallback

    def resolve(self, name: str, club: str = "") -> int | None:
        key = _norm_person_key(name)
        if not key:
            return None
        known = KNOWN_SHEET_SAS_IDS.get(key)
        if known:
            return known
        exact = self.by_key.get(key)
        if exact:
            return exact["id"]
        first, last = _first_last(key)
        club_k = _club_key(club)
        scored = []
        for rec in self.sas_list:
            if first and not _given_ok(first, rec):
                continue
            ratio = max(_sim(key, k) for k in (rec.get("keys") or {rec["key"]}))
            club_hit = bool(club_k and club_k in rec.get("claimed", ()))
            floor = _CLUB_SIM if club_hit else _AUTO_SIM
            if ratio >= floor:
                scored.append((ratio + (_CLUB_BONUS if club_hit else 0), rec["id"]))
        unique = _unique_top(scored)
        if unique:
            return unique
        mirror_scored = []
        for rec in self.mirror:
            if first and not _given_ok(first, rec):
                continue
            if club_k and rec["club"] and rec["club"] != club_k:
                if _sim(key, rec["key"]) < 0.95:
                    continue
            ratio = _sim(key, rec["key"])
            if ratio >= _AUTO_SIM:
                mirror_scored.append((ratio, rec["id"]))
        unique = _unique_top(mirror_scored)
        if unique:
            return unique
        if first and club_k:
            club_hits = [
                rec for rec in self.mirror
                if rec["club"] == club_k and rec["first"] and _sim(first, rec["first"]) >= _FIRST_SIM
            ]
            ids = {rec["id"] for rec in club_hits}
            if len(ids) == 1:
                rec = club_hits[0]
                if last and rec["last"] and _sim(last, rec["last"]) >= 0.75:
                    return rec["id"]
        return None


def _sas_rec_rank(rec) -> tuple:
    """Prefer the real registry row (claimed club + second name) over a scrape duplicate."""
    return (
        len(rec.get("claimed") or ()),
        len(rec.get("given") or []),
        -int(rec.get("id") or 0),
    )


def _unique_top(scored):
    if not scored:
        return None
    scored.sort(key=lambda x: (-x[0], x[1]))
    best_ratio, best_id = scored[0]
    rest = [sid for ratio, sid in scored[1:] if sid != best_id]
    if not rest:
        return best_id
    second = max(ratio for ratio, sid in scored[1:] if sid != best_id)
    if best_ratio - second >= _MARGIN:
        return best_id
    return None


def load_sas_matcher(cur) -> SasMatcher:
    # cur is a psycopg2 cursor; imported only when applying to the DB.
    cur.execute(
        """
        SELECT sa_sailing_id, full_name, first_name, second_name, last_name,
               club_1, club_2, club_3, club_4, club_5
        FROM public.sas_id_personal
        WHERE sa_sailing_id ~ '^[0-9]+$'
        """
    )
    sas_rows = cur.fetchall()
    cur.execute(
        """
        SELECT helm_sa_sailing_id AS sas, helm_name AS name, club_raw AS club
        FROM public.results
        WHERE class_id=%s AND helm_sa_sailing_id IS NOT NULL
          AND NULLIF(trim(helm_name),'') IS NOT NULL
        UNION ALL
        SELECT crew_sa_sailing_id, crew_name, club_raw
        FROM public.results
        WHERE class_id=%s AND crew_sa_sailing_id IS NOT NULL
          AND NULLIF(trim(crew_name),'') IS NOT NULL
        UNION ALL
        SELECT crew2_sa_sailing_id, crew2_name, club_raw
        FROM public.results
        WHERE class_id=%s AND crew2_sa_sailing_id IS NOT NULL
          AND NULLIF(trim(crew2_name),'') IS NOT NULL
        """,
        (CLASS_ID, CLASS_ID, CLASS_ID),
    )
    return SasMatcher(sas_rows, cur.fetchall())


def rematch_rows(rows, matcher: SasMatcher) -> None:
    """Fill NULL SAS IDs from known map / SAS / previous Mirror. Blank names stay blank."""
    for r in rows:
        helm = (r.get("helm_name") or "").strip()
        crew = (r.get("crew_name") or "").strip()
        crew2 = (r.get("crew2_name") or "").strip()
        club = r.get("club") or ""
        if helm and not r.get("helm_id"):
            sid = matcher.resolve(helm, club)
            if sid:
                r["helm_id"] = sid
        if crew and not r.get("crew_id"):
            sid = matcher.resolve(crew, club)
            if sid:
                r["crew_id"] = sid
        if crew2 and not r.get("crew2_id"):
            sid = matcher.resolve(crew2, club)
            if sid:
                r["crew2_id"] = sid
        if r.get("helm_id"):
            r["identity_status"] = "matched"
            r["match_status_helm"] = "MATCH_CONFIRMED_EXACT"
            r["helm_name"] = matcher.display(r["helm_id"], helm) or helm
        else:
            r["identity_status"] = "unmatched" if helm else "unmatched"
            r["match_status_helm"] = "unmatched"
        if r.get("crew_id"):
            r["match_status_crew"] = "MATCH_CONFIRMED_EXACT"
            r["crew_name"] = matcher.display(r["crew_id"], crew) or crew
        elif crew:
            r["match_status_crew"] = "unmatched"
        if r.get("crew2_id") and crew2:
            r["crew2_name"] = matcher.display(r["crew2_id"], crew2) or crew2


def _db_url() -> str:
    url = os.environ.get("DATABASE_URL") or os.environ.get("DB_URL")
    if url:
        return url
    raise SystemExit("Set DB_URL or DATABASE_URL")


def _parse_as_at(parse):
    raw = str((parse.get("fleet") or {}).get("as_at_time") or AS_AT_TEXT).strip()
    raw = raw.replace(" ", "T", 1)
    if raw.endswith("+02") and not raw.endswith("+02:00"):
        raw = raw + ":00"
    return datetime.fromisoformat(raw).astimezone(TZ).replace(microsecond=0)


def _as_at_text(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S") + "+02"


def _score_map(scores: dict) -> dict:
    out = {}
    for k, v in scores.items():
        s = str(v).strip()
        if s.startswith("(") and s.endswith(")"):
            out[k] = s
            continue
        if " " in s:
            num, _, code = s.partition(" ")
            if "." not in num:
                try:
                    num = "%.1f" % float(num)
                except ValueError:
                    pass
            out[k] = ("%s %s" % (num, code)).strip()
            continue
        if s.endswith(".0"):
            out[k] = s
        else:
            try:
                out[k] = "%.1f" % float(s)
            except ValueError:
                out[k] = s
    return out


def _load_parse_rows(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for r in data["rows"]:
        helm_id = r.get("helm_id")
        helm = (r.get("helm") or "").strip()
        crew = (r.get("crew") or "").strip()
        crew2 = (r.get("crew2") or "").strip()
        rows.append(
            {
                "rank": int(r["rank"]),
                "sail_number": str(r["sail"]),
                "boat_name": r.get("boat"),
                "helm_name": helm,
                "helm_id": helm_id,
                "helm_temp_id": None,
                "crew_name": crew,
                "crew_id": r.get("crew_id"),
                "crew_temp_id": None,
                "crew2_name": crew2,
                "crew2_id": r.get("crew2_id"),
                "club": (r.get("club") or "").strip(),
                "scores": _score_map(r["scores"]),
                "total": float(r["total"]),
                "nett": float(r["nett"]),
                "identity_status": "matched" if helm_id else "unmatched",
                "match_status_helm": "MATCH_CONFIRMED_EXACT" if helm_id else "unmatched",
                "match_status_crew": (
                    "MATCH_CONFIRMED_EXACT" if r.get("crew_id") else ("unmatched" if crew else None)
                ),
            }
        )
    return rows, data


def upsert_header_json():
    paths = [
        Path("/var/www/sailingsa/data/wc_regatta_header_icons.json"),
        Path("/var/www/sailingsa/api/data/wc_regatta_header_icons.json"),
        Path("/var/www/sailingsa/static/data/wc_regatta_header_icons.json"),
    ]
    entry = {
        "left": EVENT_LOGO,
        "right": HOST_LOGO,
        "fleet_logos": {BLOCK_TAIL: EVENT_LOGO},
        "fleet_logos_right": {BLOCK_TAIL: HOST_LOGO},
    }
    updated = []
    for p in paths:
        if not p.parent.is_dir():
            continue
        data = {}
        if p.is_file():
            data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
        data[RID] = entry
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(p)
        updated.append(str(p))
    return updated


def _club_ids(cur):
    cur.execute("SELECT club_id, club_abbrev FROM public.clubs WHERE club_abbrev IS NOT NULL")
    return {str(r["club_abbrev"]).upper(): int(r["club_id"]) for r in cur.fetchall()}


def apply_rows(cur, rows, as_at, fleet=None) -> None:
    fleet = fleet or {}
    sailed = int(fleet.get("sailed") or 3)
    discards = int(fleet.get("discards") or 0)
    to_count = int(fleet.get("to_count") or sailed)
    entries = int(fleet.get("entries") or len(rows))
    status = str(fleet.get("result_status") or "Provisional - Day 1 of 3").strip()
    matcher = load_sas_matcher(cur)
    rematch_rows(rows, matcher)
    clubs = _club_ids(cur)
    bid = "%s:%s" % (RID, BLOCK_TAIL)
    as_at_text = _as_at_text(as_at)
    cur.execute(
        """
        INSERT INTO public.regatta_blocks (
              block_id, regatta_id, class_original, class_canonical, fleet_label,
              class_id, races_sailed, discard_count, to_count, scoring_system,
              rating_system, block_label_raw, entries_raced, entries_closed
            ) VALUES (
              %s,%s,%s,%s,%s,
              %s,%s,%s,%s,%s,
              %s,%s,%s,false
            )
            ON CONFLICT (block_id) DO UPDATE SET
              class_original=EXCLUDED.class_original,
              class_canonical=EXCLUDED.class_canonical,
              fleet_label=EXCLUDED.fleet_label,
              class_id=EXCLUDED.class_id,
              races_sailed=EXCLUDED.races_sailed,
              discard_count=EXCLUDED.discard_count,
              to_count=EXCLUDED.to_count,
              scoring_system=EXCLUDED.scoring_system,
              rating_system=EXCLUDED.rating_system,
              block_label_raw=EXCLUDED.block_label_raw,
              entries_raced=EXCLUDED.entries_raced
            """,
        (
            bid, RID, CLASS_NAME, CLASS_NAME, FLEET_LABEL,
            CLASS_ID, sailed, discards, to_count,
            "Appendix A", None, "Mirror",
            entries,
        ),
    )
    ids = []
    for r in rows:
        for key in ("helm_id", "crew_id", "crew2_id"):
            if r.get(key):
                ids.append(str(r[key]))
    names = {}
    if ids:
        cur.execute(
            "SELECT sa_sailing_id::text AS sa_sailing_id, full_name FROM public.sas_id_personal WHERE sa_sailing_id::text = ANY(%s)",
            (ids,),
        )
        for row in cur.fetchall():
            names[str(row["sa_sailing_id"])] = (row["full_name"] or "").strip()
    for r in rows:
        hid = r.get("helm_id")
        if hid:
            display = INVERTED_DISPLAY.get(int(hid))
            canon = names.get(str(hid))
            if display:
                r["helm_name"] = display
            elif canon and "," not in canon:
                r["helm_name"] = canon
        cid = r.get("crew_id")
        if cid:
            display = INVERTED_DISPLAY.get(int(cid))
            canon = names.get(str(cid))
            if display:
                r["crew_name"] = display
            elif canon and "," not in canon:
                r["crew_name"] = canon
        c2 = r.get("crew2_id")
        if c2:
            canon = names.get(str(c2))
            if canon and "," not in canon:
                r["crew2_name"] = canon

    cur.execute("DELETE FROM public.results WHERE regatta_id=%s AND block_id=%s", (RID, bid))
    for r in rows:
        club = r.get("club") or ""
        club_id = clubs.get(club.upper()) if club else None
        cur.execute(
            """
            INSERT INTO public.results (
              regatta_id, block_id, rank, fleet_label, class_original, class_canonical,
              class_id, sail_number, boat_name, club_raw, club_id,
              helm_name, helm_sa_sailing_id, helm_temp_id, crew_name,
              crew_sa_sailing_id, crew_temp_id, crew2_name, crew2_sa_sailing_id,
              races_sailed, discard_count, ranks_sailed, raced,
              race_scores, total_points_raw, nett_points_raw, handicap,
              identity_status, match_status_helm, match_status_crew,
              result_status, as_at_time,
              event_name, start_date, end_date, host_club_name, entry_source
            ) VALUES (
              %s,%s,%s,%s,%s,%s,
              %s,%s,%s,%s,%s,
              %s,%s,%s,%s,
              %s,%s,%s,%s,
              %s,%s,%s,%s,
              %s::jsonb,%s,%s,%s,
              %s,%s,%s,
              %s,%s,
              %s,%s,%s,%s,%s
            )
            """,
            (
                RID, bid, r["rank"], "Mirror",
                CLASS_NAME, CLASS_NAME, CLASS_ID,
                r["sail_number"], r["boat_name"],
                club or None, club_id,
                r["helm_name"] or "", r["helm_id"], r["helm_temp_id"], r["crew_name"] or "",
                r["crew_id"], r["crew_temp_id"], r["crew2_name"] or None, r["crew2_id"],
                sailed, discards, to_count, True,
                json.dumps(r["scores"]), r["total"], r["nett"], None,
                r["identity_status"], r["match_status_helm"], r["match_status_crew"],
                status, as_at_text,
                EVENT_NAME, START, END, HOST_CLUB_NAME, ENTRY_SOURCE,
            ),
        )
    cur.execute(
        """
        UPDATE public.regattas SET
          result_status=%s, as_at_time=%s, scoring_system=%s,
          source_platform=%s, import_status=%s, fleet_classes=%s,
          result_type=%s,
          wc_header_left_icon_url=%s, wc_header_right_icon_url=%s,
          updated_at=NOW()
        WHERE regatta_id=%s
        """,
        (
            status, as_at, "Appendix A",
            "windsail", "parsed", "Mirror",
            "LOW_POINT",
            EVENT_LOGO, HOST_LOGO,
            RID,
        ),
    )
    if cur.rowcount != 1:
        raise SystemExit("regatta row missing: %s" % RID)


def main() -> int:
    dry = "--dry-run" in sys.argv
    rows, parse = _load_parse_rows(PARSE_JSON)
    if len(rows) != 26:
        raise SystemExit("expected 26 rows, got %s" % len(rows))
    netts = (parse.get("checksums") or {}).get("netts") or {}
    for r in rows:
        expected = netts.get(r["sail_number"])
        if expected is None:
            raise SystemExit("missing checksum for sail %s" % r["sail_number"])
        if abs(float(expected) - r["nett"]) > 0.01:
            raise SystemExit("nett mismatch sail %s" % r["sail_number"])
    as_at = _parse_as_at(parse)
    import psycopg2
    import psycopg2.extras

    conn = psycopg2.connect(_db_url())
    conn.autocommit = False
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("SELECT class_id, class_name FROM public.classes WHERE class_id=%s", (CLASS_ID,))
        cls = cur.fetchone()
        if not cls or str(cls["class_name"]).strip().lower() != "mirror":
            raise SystemExit("Mirror class_id 2 mismatch: %s" % cls)
        cur.execute("SELECT club_id, club_abbrev FROM public.clubs WHERE club_id=%s", (HOST_CLUB_ID,))
        club = cur.fetchone()
        if not club or str(club["club_abbrev"]).upper() != HOST_CLUB_CODE:
            raise SystemExit("LDYC club_id 85 mismatch: %s" % club)
        cur.execute("SELECT 1 FROM public.regattas WHERE regatta_id=%s", (RID,))
        if not cur.fetchone():
            raise SystemExit("regatta missing: %s" % RID)
        apply_rows(cur, rows, as_at, parse.get("fleet") or {})
        json_paths = upsert_header_json()
        if dry:
            conn.rollback()
            print("DRY RUN rolled back. Would load", RID, "rows", len(rows), "as_at", _as_at_text(as_at))
            print("header_json", json_paths)
            return 0
        conn.commit()
        print("OK", RID)
        print("rows", len(rows))
        print("result_status", (parse.get("fleet") or {}).get("result_status"))
        print("as_at", _as_at_text(as_at))
        print("header_json", json_paths)
        print("parse_checksums", parse.get("checksums"))
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
