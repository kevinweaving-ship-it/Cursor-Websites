"""Interest class choices from the named event's history and the class master.

Reads never create interests or change results. An allowed master class is
materialised in event_edition_classes only when a genuine user saves interest.
"""
from __future__ import annotations
import html
import json
import re
from datetime import date
from functools import lru_cache

from backfill_event_edition_classes import yearly_event_series_key, classes_from_event_name
from class_name_aliases import EXACT
from events_logos_gallery import _canon_series_key


@lru_cache(maxsize=8192)
def _key(value):
    value = html.unescape(str(value or "")).strip().lower()
    value = re.sub(r"[-_]+", " ", value)
    value = re.sub(r"\s+", " ", value)
    return re.sub(r"[^a-z0-9]+", "", EXACT.get(value, value).lower())


@lru_cache(maxsize=16384)
def _series(name, stored=""):
    name = html.unescape(str(name or ""))
    name = re.sub(r"^\d{4}-\d{2}-\d{2}\s*", "", name)
    if re.search(r"\bmsc\s+week\b", name, re.I):
        return "msc week"
    return _canon_series_key(yearly_event_series_key(name) or str(stored or "").strip().lower())


def class_catalogue(cur):
    cur.execute("""
        SELECT class_id, class_name, logo_path, icon_path
        FROM public.classes
        WHERE NULLIF(btrim(class_name), '') IS NOT NULL
        ORDER BY lower(class_name), class_id
    """)
    out = []
    used = set()
    for row in cur.fetchall() or []:
        ident = re.sub(r"[^a-z0-9]+", "-", row["class_name"].strip().lower()).strip("-")
        if not ident:
            continue
        if ident in used:
            ident += "-" + str(row["class_id"])
        used.add(ident)
        out.append({
            "class_id": int(row["class_id"]),
            "class_identifier": ident,
            "class_display_name": row["class_name"],
            "logo_path": row.get("logo_path") or row.get("icon_path"),
            "sort_order": len(out),
        })
    return out


def _master_match(row, by_id, by_name):
    cid = row.get("class_id")
    if cid is not None and int(cid) in by_id:
        return by_id[int(cid)]
    for value in (row.get("class_display_name"), row.get("class_canonical"), row.get("class_original")):
        match = by_name.get(_key(value))
        if match:
            return match
    return None


def default_classes(cur, event_id, catalogue=None):
    catalogue = class_catalogue(cur) if catalogue is None else catalogue
    by_id = {r["class_id"]: r for r in catalogue}
    by_name = {}
    for row in catalogue:
        by_name.setdefault(_key(row["class_display_name"]), row)
    cur.execute("""
        SELECT event_id, event_name, series_key, start_date, host_club_id, host_club_name_raw
        FROM public.events WHERE event_id = %s
    """, (event_id,))
    event = cur.fetchone()
    if not event:
        return []
    cur.execute("""
        SELECT class_identifier, class_display_name, source, extras, sort_order
        FROM public.event_edition_classes WHERE event_id = %s
        ORDER BY sort_order, class_identifier
    """, (event_id,))
    configured = cur.fetchall() or []
    chosen = {}

    def add(row, source, evidence=None, keep_identifier=False):
        extra = row.get("extras") or {}
        if isinstance(extra, str):
            extra = json.loads(extra)
        raw = dict(row)
        if raw.get("class_id") is None and str(extra.get("class_id") or "").isdigit():
            raw["class_id"] = int(extra["class_id"])
        match = _master_match(raw, by_id, by_name)
        if not match:
            return
        cid = match["class_id"]
        if cid not in chosen:
            item = dict(match)
            item.update(event_id=int(event_id), source=source, history_regatta_ids=[])
            if keep_identifier and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", str(row.get("class_identifier") or "")):
                item["class_identifier"] = row["class_identifier"]
            chosen[cid] = item
        if evidence and evidence not in chosen[cid]["history_regatta_ids"]:
            chosen[cid]["history_regatta_ids"].append(evidence)

    name = html.unescape(event.get("event_name") or "")
    for class_name in classes_from_event_name(name):
        add({"class_display_name": class_name}, "event_name")

    # Never infer classes just because the host club sails them.
    for row in configured:
        if row.get("source") not in ("host_dinghy", "host_history", "class_master"):
            add(row, row.get("source") or "edition", keep_identifier=True)

    key = _series(name, event.get("series_key"))
    if key in ("grandslam", "grand slam") and (event.get("host_club_id") == 98 or "henley" in str(event.get("host_club_name_raw") or "").lower()):
        key = "hmyc grand slam"
    upper = min(str(event.get("start_date") or date.today()), str(date.today()))
    if key:
        cur.execute("""
            SELECT regatta_id, event_name, start_date
            FROM public.regattas
            WHERE start_date >= DATE '2017-01-01' AND start_date < %s::date
            ORDER BY start_date, regatta_id
        """, (upper,))
        rids = {str(r["regatta_id"]) for r in (cur.fetchall() or [])
                if _series(r.get("event_name"), "") == key}
        cur.execute("""
            SELECT event_id, event_name, series_key, regatta_id
            FROM public.events
            WHERE start_date >= DATE '2017-01-01'
              AND start_date < %s::date
        """, (upper,))
        for row in cur.fetchall() or []:
            if _series(row.get("event_name"), row.get("series_key")) == key and row.get("regatta_id"):
                rids.add(str(row["regatta_id"]))
        if rids:
            cur.execute("""
                SELECT DISTINCT regatta_id, class_id, class_canonical, class_original
                FROM public.results WHERE regatta_id = ANY(%s)
            """, (sorted(rids),))
            for row in cur.fetchall() or []:
                add(row, "named_event_history", str(row["regatta_id"]))
    rows = sorted(chosen.values(), key=lambda r: r["class_display_name"].lower())
    for i, row in enumerate(rows):
        row["sort_order"] = i
    return rows


def host_classes(cur, event_id, catalogue=None):
    catalogue = class_catalogue(cur) if catalogue is None else catalogue
    by_id = {r["class_id"]: r for r in catalogue}
    by_name = {}
    for row in catalogue:
        by_name.setdefault(_key(row["class_display_name"]), row)
    cur.execute("""
        SELECT host_club_id, host_club_name_raw, venue_raw
        FROM public.events WHERE event_id = %s
    """, (event_id,))
    event = cur.fetchone() or {}
    names = [str(event.get(k) or "").strip() for k in ("host_club_name_raw", "venue_raw")]
    cur.execute("""
        SELECT club_id, club_abbrev, club_fullname FROM public.clubs
        WHERE club_id = %s OR lower(club_fullname) = ANY(%s)
           OR lower(club_abbrev) = ANY(%s)
    """, (event.get("host_club_id"), [n.lower() for n in names if n],
          [n.lower() for n in names if n]))
    clubs = cur.fetchall() or []
    if not clubs:
        return []
    ids = [int(r["club_id"]) for r in clubs]
    codes = [str(r.get("club_abbrev") or "").upper() for r in clubs]
    fullnames = [str(r.get("club_fullname") or "").lower() for r in clubs]
    cur.execute("""
        SELECT DISTINCT r.class_id, r.class_canonical, r.class_original
        FROM public.results r
        JOIN public.regattas g ON g.regatta_id = r.regatta_id
        WHERE g.start_date >= DATE '2017-01-01' AND g.start_date < CURRENT_DATE
          AND (g.host_club_id = ANY(%s) OR upper(g.host_club_code) = ANY(%s)
               OR lower(g.host_club_name) = ANY(%s))
    """, (ids, codes, fullnames))
    chosen = {}
    for row in cur.fetchall() or []:
        match = _master_match(row, by_id, by_name)
        if match:
            chosen[match["class_id"]] = dict(match, event_id=int(event_id), source="host_history")
    return sorted(chosen.values(), key=lambda r: r["class_display_name"].lower())


def event_policy(cur, event_id, catalogue):
    """Explicit current restrictions constrain every tier and every save."""
    cur.execute("""
        SELECT event_id, event_name, category, extras
        FROM public.events WHERE event_id = %s
    """, (event_id,))
    ev = cur.fetchone() or {}
    name = html.unescape(ev.get("event_name") or "")
    category = str(ev.get("category") or "")
    if re.search(r"\b(course|safeguarding|clearances|meeting|seminar|webinar)\b", name, re.I):
        return {"mode": "non_racing", "reason": "No sailing class applies to this activity."}, []
    cur.execute("""
        SELECT class_identifier, class_display_name, source, extras, sort_order
        FROM public.event_edition_classes WHERE event_id = %s
        ORDER BY sort_order, class_identifier
    """, (event_id,))
    configured = cur.fetchall() or []
    by_id = {r["class_id"]: r for r in catalogue}
    by_name = {_key(r["class_display_name"]): r for r in catalogue}
    labels = []
    exclusive = [r for r in configured if (r.get("extras") or {}).get("class_exclusive")]
    reason = ""
    if exclusive:
        labels = [r["class_display_name"] for r in exclusive]
        reason = "Current edition class restriction."
    elif int(event_id) == 45 or re.search(r"\btsl\b|\bteam\s+sailing\b", name, re.I):
        labels = ["TSL"]
        reason = "TSL single-class event."
    elif not re.search(r"\ball[\s-]*class|\bmulticlass|\bmulti[\s-]*class|\bopen\s+to\s+all", name, re.I):
        # Only literal boat classes, never broad words such as Open or Classic.
        patterns = [
            (r"\bhunter(?:\s*19)?\b|\bh19\b", "Hunter 19"),
            (r"\bj\s*/?\s*22\b", "J22"), (r"\bcape\s*31\b", "Cape 31"),
            (r"\b29er\b", "29er"), (r"\b49er\b", "49er"),
            (r"\b420\b", "420"), (r"\b505\b", "505"), (r"\biom\b", "IOM"),
            (r"\bdf\s*95\b", "DF95"), (r"\bsoling\b|\bsolinks?\b", "Soling"),
            (r"\bflying\s*(?:15|fifteen)\b|\bf15\b", "Flying 15"),
            (r"\bhobie\s*16\b|\bh16\b", "Hobie 16"),
            (r"\bhobie\s*14\b|\bh14\b", "Hobie 14"),
            (r"\bdart\s*18\b", "Dart 18"), (r"\bfinn\b", "Finn"),
            (r"\bmirror\b", "Mirror"), (r"\bdabchick\b|\bdabs\b", "Dabchick"),
            (r"\brs\s*feva\b", "RS Feva"),
        ]
        labels = [label for pattern, label in patterns if re.search(pattern, name, re.I)]
        if re.search(r"\bilca\b|\blaser\b", name, re.I):
            rigs = re.findall(r"\b(?:ilca|laser)\s*(4\.7|4|6|7|radial|standard)\b", name, re.I)
            if rigs:
                labels += ["ILCA " + {"4.7":"4", "radial":"6", "standard":"7"}.get(r.lower(), r) for r in rigs]
            else:
                labels += ["ILCA 4", "ILCA 6", "ILCA 7"]
        if re.search(r"\boptimist\b|\bopti\b", name, re.I):
            fleet = re.search(r"\b(?:optimist|opti)\s*([abc])\b", name, re.I)
            labels += ["Optimist " + fleet[1].upper()] if fleet else ["Optimist A", "Optimist B", "Optimist C"]
        if labels:
            reason = "Classes explicitly named by the event; only these classes may be selected."
    if not labels:
        return {"mode":"multiclass", "reason":"Event history, then host history, then remaining recognised classes."}, []
    rows = {}
    for label in labels:
        match = by_name.get(_key(label))
        if match:
            rows[match["class_id"]] = dict(match, event_id=int(event_id), source="event_restriction")
    for cfg in configured:
        match = _master_match(cfg, by_id, by_name)
        if match and match["class_id"] in rows:
            rows[match["class_id"]]["class_identifier"] = cfg["class_identifier"]
    ordered = sorted(rows.values(), key=lambda r: r["class_display_name"].lower())
    mode = "single_class" if len(ordered) == 1 else "restricted_classes"
    return {"mode":mode, "reason":reason, "allowed_class_ids":list(rows)}, ordered


def describe_choices(cur, event_id, catalogue=None):
    catalogue = class_catalogue(cur) if catalogue is None else catalogue
    policy, restricted = event_policy(cur, event_id, catalogue)
    if policy["mode"] != "multiclass":
        return {"classes":restricted, "host_classes":[], "other_classes":[], "choice_policy":policy}
    normal = default_classes(cur, event_id, catalogue)
    used = {r["class_id"] for r in normal}
    host = [r for r in host_classes(cur, event_id, catalogue) if r["class_id"] not in used]
    used.update(r["class_id"] for r in host)
    other = [dict(r, event_id=int(event_id), source="class_master")
             for r in catalogue if r["class_id"] not in used]
    return {"classes":normal, "host_classes":host, "other_classes":other, "choice_policy":policy}


def choice_groups(cur, event_id, catalogue=None):
    data = describe_choices(cur, event_id, catalogue)
    return data["classes"], data["host_classes"], data["other_classes"]


def resolve_choice(cur, event_id, class_identifier):
    normal, host, other = choice_groups(cur, event_id)
    match = next((r for r in normal + host + other if r["class_identifier"] == class_identifier), None)
    if not match:
        return None
    # Preserve the existing FK/write path; no class or interest is invented.
    extras = {"class_id": match["class_id"], "class_choice_source": match["source"],
              "history_regatta_ids": match.get("history_regatta_ids", [])}
    cur.execute("""
        INSERT INTO public.event_edition_classes
            (event_id, class_identifier, class_display_name, sort_order, source, extras)
        VALUES (%s, %s, %s, %s, %s, %s::jsonb)
        ON CONFLICT (event_id, class_identifier) DO NOTHING
    """, (event_id, match["class_identifier"], match["class_display_name"],
          match.get("sort_order", 0), match["source"], json.dumps(extras)))
    return match
