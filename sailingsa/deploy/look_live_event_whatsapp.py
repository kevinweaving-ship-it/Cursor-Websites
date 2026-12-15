#!/usr/bin/env python3
"""History/backfill for every currently live event WhatsApp group.

Live copy: /opt/arial-whatsapp-poc/look_live_event_whatsapp.py
Cron: */2 from look_mirror_class_whatsapp.py (always, not Mirror-only).

Uses the last real inbox message id per group. A fake Date.now() key
never decrypts LID ciphertext — that is why Mirror media stalled.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

GROUPS = Path("/opt/sailingsa-whatsapp-poc/state/event-whatsapp/groups.json")
ALLOW = Path("/opt/sailingsa-whatsapp-poc/state/event-whatsapp/allow.json")
INBOX = Path("/opt/sailingsa-whatsapp-poc/state/event-whatsapp/inbox.jsonl")
HEALTH = Path("/opt/sailingsa-whatsapp-poc/state/health.json")
ENV = Path("/etc/sailingsa-whatsapp-poc.env")
STAMP = Path("/opt/arial-whatsapp-poc/state/live_history_last.ts")
LOOK_URL = "http://127.0.0.1:8012/refresh-groups"
HISTORY_URL = "http://127.0.0.1:8012/fetch-group-history"
INGEST = Path("/opt/arial-whatsapp-poc/event_whatsapp_ingest.py")
SAST = ZoneInfo("Africa/Johannesburg")
HISTORY_EVERY_SEC = 120
HTTP_GAP_SEC = 2.5


def now_sast() -> datetime:
    return datetime.now(SAST)


def env_token() -> str:
    token = ""
    if ENV.is_file():
        for line in ENV.read_text().splitlines():
            if line.startswith("WAPOC_TOKEN="):
                token = line.split("=", 1)[1].strip().strip("'").strip('"')
    return token


def wa_up() -> bool:
    try:
        return json.loads(HEALTH.read_text()).get("state") == "UP"
    except Exception:
        return False


def post_json(url: str, token: str, body: dict, timeout: int = 40) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def pin_allow(jid: str) -> bool:
    jid = str(jid or "").strip()
    if not jid:
        return False
    data = {"t": int(time.time() * 1000), "jids": []}
    if ALLOW.is_file():
        try:
            data = json.loads(ALLOW.read_text())
        except Exception:
            pass
    jids = [str(x) for x in (data.get("jids") or []) if x]
    if jid in jids:
        return False
    jids.append(jid)
    data["jids"] = jids
    data["t"] = int(time.time() * 1000)
    ALLOW.parent.mkdir(parents=True, exist_ok=True)
    ALLOW.write_text(json.dumps(data, indent=2) + "\n")
    return True


def last_inbox_key(jid: str) -> dict:
    body = {"jid": jid, "count": 80}
    if not INBOX.is_file():
        return body
    try:
        lines = INBOX.read_text(errors="replace").splitlines()
    except OSError:
        return body
    last = None
    for line in reversed(lines):
        if jid not in line or '"kind":"group-list"' in line:
            continue
        try:
            row = json.loads(line)
        except Exception:
            continue
        if row.get("group_jid") != jid:
            continue
        if not str(row.get("wa_message_id") or "").strip():
            continue
        last = row
        break
    if not last:
        return body
    body["id"] = str(last.get("wa_message_id") or "")
    sender = str(last.get("sender_jid") or "").strip()
    if sender:
        body["participant"] = sender
    occ = last.get("occurred_at") or last.get("t") or 0
    try:
        occ = int(occ)
    except Exception:
        occ = 0
    if occ:
        body["ts"] = occ if occ > 1e12 else occ * 1000
    return body


def current_group_jids() -> list[str]:
    out = subprocess.check_output(
        [
            "sudo",
            "-u",
            "postgres",
            "psql",
            "-d",
            "sailors_master",
            "-At",
            "-c",
            "SELECT DISTINCT group_jid FROM public.event_whatsapp_groups "
            "WHERE is_current AND CURRENT_DATE BETWEEN valid_from AND valid_until "
            "AND group_jid IS NOT NULL AND btrim(group_jid) <> '';",
        ],
        text=True,
    )
    return [j.strip() for j in out.splitlines() if j.strip()]


def history_due() -> bool:
    if not STAMP.is_file():
        return True
    try:
        age = time.time() - STAMP.stat().st_mtime
    except OSError:
        return True
    return age >= HISTORY_EVERY_SEC


def touch_history_stamp() -> None:
    STAMP.parent.mkdir(parents=True, exist_ok=True)
    STAMP.write_text(str(int(time.time())) + "\n")


def backfill(jid: str) -> None:
    if not INGEST.is_file():
        return
    subprocess.check_call(
        [sys.executable, str(INGEST), "--backfill-jid", jid],
        cwd=str(INGEST.parent),
    )


def subject_looks_live(subject: str) -> bool:
    s = " ".join((subject or "").lower().split())
    padded = f" {s} "
    return (
        "national" in s
        or "youth" in s
        or "ynats" in s
        or " yn " in padded
        or s.startswith("yn ")
        or ("youth" in s and "onb" in s)
        or "mirror class" in s
        or ("rsa" in s and "mirror" in s)
        or "event media" in s
        or "hmyc media" in s
        or "mac media" in s
    )


def participating() -> list[dict]:
    try:
        data = json.loads(GROUPS.read_text())
    except Exception:
        return []
    return data.get("groups") or []


def main() -> int:
    if not wa_up():
        print("WA not UP — skip live look")
        return 0
    token = env_token()
    if token:
        try:
            out = post_json(LOOK_URL, token, {}, timeout=90)
            print("refresh", json.dumps({k: out.get(k) for k in ("ok", "n") if k in out} or {"ok": True}))
        except Exception as e:
            print("refresh failed", type(e).__name__, e)
        time.sleep(HTTP_GAP_SEC)
    jids = current_group_jids()
    for g in participating():
        jid = str(g.get("jid") or "")
        name = str(g.get("subject") or "")
        if jid and subject_looks_live(name) and jid not in jids:
            jids.append(jid)
        if jid:
            print(" group", name, jid)
    for jid in jids:
        if pin_allow(jid):
            print("allow pinned", jid)
    if INGEST.is_file():
        try:
            subprocess.check_call([sys.executable, str(INGEST)], cwd=str(INGEST.parent))
        except Exception as e:
            print("ingest bind", type(e).__name__, e)
    if not jids:
        print("no live event WhatsApp groups")
        return 0
    if not history_due():
        print("history throttle — skip fetch")
        return 0
    if token:
        for i, jid in enumerate(jids):
            if i:
                time.sleep(HTTP_GAP_SEC)
            try:
                hist = post_json(HISTORY_URL, token, last_inbox_key(jid), timeout=60)
                print("history", json.dumps({k: hist.get(k) for k in ("ok", "jid", "err")}))
            except Exception as e:
                print("history failed", jid, type(e).__name__)
        time.sleep(8)
    for i, jid in enumerate(jids):
        if i:
            time.sleep(HTTP_GAP_SEC)
        try:
            backfill(jid)
            print("backfill done", jid)
        except Exception as e:
            print("backfill failed", jid, type(e).__name__)
    touch_history_stamp()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
