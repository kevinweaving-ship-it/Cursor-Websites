#!/usr/bin/env python3
"""Pull 2026 Mirror Nationals scores from Windsail sid=572.

Canonical live results URL (always check):
  https://www.windsail.co.za/resultsseries.php?sid=572
  https://windsail.co.za/resultsseries.php?sid=572

Applies R1–Rn, Appendix A discards in parentheses, rank/total/nett,
and helm/crew from the sheet (never overwrite with empty/'Tba').
Entries follow the sheet: 21 boats, not leftover DNC shells.
Does not put boat names onto the Leader Board (helm/crew only).
Match rows by sail number.

Poll every 2 hours (cron). From 20:00 Africa/Johannesburg on 15 Dec 2026
the line changes from "Results are Provisional - Day 3 of 3" to
"Results are Final - Day 3 of 3". as_at is 20:00 unless a later sheet
change. WhatsApp media look stays on its own 2-min cron.
"""
from __future__ import annotations

import hashlib
import json
import re
import ssl
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

RID = "2026-12-13-ldyc-mirror-nationals"
BLOCK = f"{RID}:mirror"
WINDSAIL_URL = "https://www.windsail.co.za/resultsseries.php?sid=572"
WINDSAIL_FETCH = "https://windsail.co.za/resultsseries.php?sid=572"
STATE = Path(
    "/var/www/sailingsa/data/regatta-pdfs/2026-12-13-ldyc-mirror-nationals/windsail-572.json"
)
ROUNDUP = Path("/var/www/sailingsa/deploy/update_mirror_live_roundup.py")
ISSUE_ROOT = Path("/var/www/sailingsa/sailing-roundup/issues/2026-12-14")
FEED = Path("/var/www/sailingsa/sailing-roundup/feed.json")
CLIPS = Path("/var/www/sailingsa/assets/mm-clips/2026-12-13-ldyc-mirror-nationals")
SAST = ZoneInfo("Africa/Johannesburg")
FINAL_AT = datetime(2026, 12, 15, 20, 0, tzinfo=SAST)
SKIP_CREW = {"", "tba", "tbc", "n/a", "-"}
CELL_RE = re.compile(r"^\(?\s*(\d+(?:\.\d+)?)\s*([A-Za-z]{2,4})?\s*\)?$")


def now_sast() -> datetime:
    return datetime.now(SAST)


def want_final(when: datetime | None = None) -> bool:
    return (when or now_sast()) >= FINAL_AT


def read_state() -> dict:
    if not STATE.is_file():
        return {}
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {}


def already_final() -> bool:
    return bool(read_state().get("final"))


def fetch_html(url: str = WINDSAIL_FETCH) -> str:
    ctx = ssl._create_unverified_context()
    req = urllib.request.Request(url, headers={"User-Agent": "SailingSA-MirrorResults/1"})
    with urllib.request.urlopen(req, context=ctx, timeout=40) as r:
        return r.read().decode("utf-8", "replace")


def td_text(html: str) -> str:
    return re.sub(r"<[^>]+>", "", html).replace("\xa0", " ").replace("\n", " ").strip()


def norm_cell(raw: str) -> str:
    s = str(raw or "").strip()
    discarded = s.startswith("(") and s.endswith(")")
    core = s[1:-1].strip() if discarded else s
    m = CELL_RE.match(core)
    if not m:
        return s
    num = f"{float(m.group(1)):.1f}"
    code = (m.group(2) or "").upper()
    val = f"{num} {code}".strip()
    return f"({val})" if discarded else val


def parse_series(html: str) -> dict:
    sailed_m = re.search(
        r"Sailed:\s*(\d+),\s*Discards:\s*(\d+),\s*To count:\s*(\d+)", html, re.I
    )
    if not sailed_m:
        raise ValueError("no Sailed/Discards line")
    sailed = int(sailed_m.group(1))
    discards = int(sailed_m.group(2))
    to_count = int(sailed_m.group(3))
    boats = []
    for tr in re.findall(r"<tr>(.*?)</tr>", html, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        texts = [td_text(t) for t in tds]
        if len(texts) < 12 or not re.match(r"\d+(st|nd|rd|th)$", texts[0]):
            continue
        races = [norm_cell(x) for x in texts[9:-2]]
        if len(races) != sailed:
            raise ValueError(f"race count {len(races)} != sailed {sailed} for {texts[4]}")
        boats.append(
            {
                "rank": int(re.match(r"(\d+)", texts[0]).group(1)),
                "boat": texts[2].strip(),
                "sail": texts[4].strip(),
                "club": texts[5].strip(),
                "helm": re.sub(r"\s+", " ", texts[6]).strip(),
                "crew": re.sub(r"\s+", " ", texts[7]).strip(),
                "races": races,
                "total": f"{float(texts[-2]):.1f}",
                "nett": f"{float(texts[-1]):.1f}",
            }
        )
    if not boats:
        raise ValueError("no boats parsed")
    return {
        "sailed": sailed,
        "discards": discards,
        "to_count": to_count,
        "boats": boats,
        "sha256": hashlib.sha256(html.encode("utf-8")).hexdigest(),
    }


def sql_str(v) -> str:
    if v is None:
        return "NULL"
    return "'" + str(v).replace("'", "''") + "'"


def useful_name(v: str) -> bool:
    return str(v or "").strip().lower() not in SKIP_CREW


def result_status_for(series: dict, as_at: datetime, final: bool = False) -> str:
    if final or want_final(as_at):
        return "Final - Day 3 of 3"
    if series["sailed"] >= 1 and as_at.date().isoformat() >= "2026-12-15":
        return "Provisional - Day 3 of 3"
    if series["sailed"] >= 4:
        return "Provisional - Day 2 of 3"
    return "Provisional - Day 1 of 3"


def apply_sql(series: dict, as_at: datetime, final: bool = False) -> str:
    as_at_sql = as_at.strftime("%Y-%m-%d %H:%M:%S")
    status = result_status_for(series, as_at, final=final)
    sails = [b["sail"] for b in series["boats"] if b.get("sail")]
    in_list = ", ".join(sql_str(s) for s in sails) or "NULL"
    lines = [
        "BEGIN;",
        f"UPDATE public.regatta_blocks SET races_sailed = {series['sailed']}, "
        f"discard_count = {series['discards']}, to_count = {series['to_count']}, "
        f"scoring_system = 'Appendix A' WHERE block_id = {sql_str(BLOCK)};",
        f"UPDATE public.regattas SET result_status = {sql_str(status)}, "
        f"as_at_time = '{as_at_sql}+02' WHERE regatta_id = {sql_str(RID)};",
        f"UPDATE public.events SET results_url = {sql_str(WINDSAIL_URL)} "
        f"WHERE regatta_id = {sql_str(RID)};",
    ]
    for b in series["boats"]:
        scores = {f"R{i+1}": b["races"][i] for i in range(series["sailed"])}
        scores_js = json.dumps(scores, separators=(",", ":"))
        sets = [
            f"rank = {b['rank']}",
            f"races_sailed = {series['sailed']}",
            f"discard_count = {series['discards']}",
            f"ranks_sailed = {series['sailed']}",
            f"race_scores = {sql_str(scores_js)}::jsonb",
            f"total_points_raw = {b['total']}",
            f"nett_points_raw = {b['nett']}",
            f"result_status = {sql_str(status)}",
            f"as_at_time = '{as_at_sql}+02'",
            "raced = true",
        ]
        if useful_name(b["helm"]):
            sets.append("helm_name = " + sql_str(b["helm"]))
        if useful_name(b["crew"]):
            sets.append("crew_name = " + sql_str(b["crew"]))
        lines.append(
            "UPDATE public.results SET "
            + ", ".join(sets)
            + f" WHERE regatta_id = {sql_str(RID)} AND btrim(sail_number) = {sql_str(b['sail'])};"
        )
    lines.append(
        f"DELETE FROM public.results WHERE regatta_id = {sql_str(RID)} "
        f"AND btrim(sail_number) NOT IN ({in_list});"
    )
    lines.append("COMMIT;")
    return "\n".join(lines) + "\n"


def write_state(series: dict, as_at: datetime, final: bool = False) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(
        json.dumps(
            {
                "url": WINDSAIL_URL,
                "sha256": series["sha256"],
                "sailed": series["sailed"],
                "discards": series["discards"],
                "boats": len(series["boats"]),
                "applied_at": as_at.isoformat(),
                "final": bool(final or want_final(as_at)),
            },
            indent=2,
        )
        + "\n"
    )


def already_applied(sha: str) -> bool:
    if not STATE.is_file():
        return False
    try:
        st = json.loads(STATE.read_text())
    except Exception:
        return False
    return st.get("sha256") == sha


def rebuild_roundup() -> None:
    if not ROUNDUP.is_file() or not ISSUE_ROOT.is_dir():
        print("roundup skip — updater missing")
        return
    cmd = [sys.executable, str(ROUNDUP), "--issue-root", str(ISSUE_ROOT)]
    if FEED.is_file():
        cmd += ["--feed", str(FEED)]
    if CLIPS.is_dir():
        cmd += ["--clips", str(CLIPS)]
    subprocess.check_call(cmd)


def main() -> int:
    force = "--force" in sys.argv or "--final" in sys.argv
    cli_final = "--final" in sys.argv
    now = now_sast()
    final = cli_final or want_final(now)
    html = fetch_html()
    series = parse_series(html)
    print(
        "windsail",
        series["sailed"],
        "races",
        series["discards"],
        "discards",
        len(series["boats"]),
        "boats",
        series["sha256"][:12],
        "final" if final else "provisional",
    )
    scores_same = already_applied(series["sha256"])
    if scores_same and already_final() and not force:
        print("unchanged — skip apply")
        return 0
    if scores_same and not final and not force:
        print("unchanged — skip apply")
        return 0
    if final and scores_same and not already_final():
        as_at = FINAL_AT
    else:
        as_at = now
    sql = apply_sql(series, as_at, final=final)
    tmp = Path("/tmp/apply_mirror_windsail_572.sql")
    tmp.write_text(sql)
    subprocess.check_call(
        ["sudo", "-u", "postgres", "psql", "-d", "sailors_master", "-v", "ON_ERROR_STOP=1", "-f", str(tmp)]
    )
    write_state(series, as_at, final=final)
    print(
        "applied",
        as_at.isoformat(),
        "status",
        result_status_for(series, as_at, final=final),
        "leader",
        series["boats"][0]["helm"],
        series["boats"][0]["nett"],
        "entries",
        len(series["boats"]),
    )
    try:
        rebuild_roundup()
    except Exception as e:
        print("roundup failed", type(e).__name__, e, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
