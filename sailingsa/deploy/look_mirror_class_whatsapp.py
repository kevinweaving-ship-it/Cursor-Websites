#!/usr/bin/env python3
"""Look for RSA Mirror Class / 2026 Mirror Nationals on the live WhatsApp box.

Incoming photo/video from those groups is posted onto
/regatta/2026-12-13-ldyc-mirror-nationals Event Reels.

Stay active through 16 Dec 2026 23:59 Africa/Johannesburg so Day 3 media
keeps landing. History/backfill uses the last real inbox message id for
each group (LID ciphertext does not decrypt from a fake Date.now() key).
Space WhatsApp HTTP 2–3s.
"""
from __future__ import annotations

import json
import re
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
STAMP = Path("/opt/arial-whatsapp-poc/state/mirror_history_last.ts")
RID = "2026-12-13-ldyc-mirror-nationals"
LOOK_URL = "http://127.0.0.1:8012/refresh-groups"
HISTORY_URL = "http://127.0.0.1:8012/fetch-group-history"
SAILING_BOX = "27608560172"
RSA_JID = "27721416961-1634487911@g.us"
NATS_JID = "120363428550172928@g.us"
INGEST = Path("/opt/arial-whatsapp-poc/event_whatsapp_ingest.py")
RESULTS_PDF = Path(
    "/var/www/sailingsa/data/regatta-pdfs/2026-12-13-ldyc-mirror-nationals/results.pdf"
)
RESULTS_URLS = Path(
    "/var/www/sailingsa/data/regatta-pdfs/2026-12-13-ldyc-mirror-nationals/whatsapp-results-urls.json"
)
URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
RESULTS_URL_HINTS = (
    "docs.google",
    "drive.google",
    "sailwave",
    "windsail",
    "topyacht",
    "manage2sail",
    ".pdf",
    "result",
    "leader",
    "provisional",
    "final",
)
WINDSAIL_URL = "https://www.windsail.co.za/resultsseries.php?sid=572"
APPLY_WINDSAIL = Path("/opt/arial-whatsapp-poc/apply_mirror_windsail_572.py")
SAST = ZoneInfo("Africa/Johannesburg")
WINDOW_OPEN = datetime(2026, 12, 13, 0, 0, tzinfo=SAST)
WINDOW_CLOSE = datetime(2026, 12, 16, 23, 59, tzinfo=SAST)
HISTORY_EVERY_SEC = 120
HTTP_GAP_SEC = 2.5


def now_sast() -> datetime:
    return datetime.now(SAST)


def in_live_window(when: datetime | None = None) -> bool:
    t = when or now_sast()
    return WINDOW_OPEN <= t <= WINDOW_CLOSE


def is_rsa_mirror_class(name: str) -> bool:
    s = " ".join((name or "").lower().split())
    if "rsa" in s and "mirror" in s:
        return True
    if "mirror class" in s:
        return True
    if "mirror" in s and "national" in s:
        return True
    if "ldyc" in s and "mirror" in s:
        return True
    return False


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


def pin_allow(jid: str) -> bool:
    """Keep RSA Mirror Class on the live archive allow-list so photos are not dropped."""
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


def post_json(url: str, token: str, body: dict, timeout: int = 40) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def refresh(token: str) -> dict:
    return post_json(LOOK_URL, token, {}, timeout=90)


def last_inbox_key(jid: str) -> dict:
    """History fetch must use a real group message key. A fake Date.now() id
    never decrypts LID ciphertext (Johan 08:47 RSA mirror class)."""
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
        wid = str(row.get("wa_message_id") or "").strip()
        if not wid:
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


def fetch_history(token: str, jid: str) -> dict:
    return post_json(HISTORY_URL, token, last_inbox_key(jid), timeout=60)


def groups() -> list:
    try:
        data = json.loads(GROUPS.read_text())
    except Exception:
        return []
    return data.get("groups") or []


def bind(jid: str, subject: str) -> None:
    jid = jid.replace("'", "")
    subject = subject.replace("'", "''")
    sql = (
        "UPDATE event_whatsapp_groups SET group_jid = '%s', "
        "group_name = COALESCE(NULLIF('%s',''), group_name), "
        "monitor_number = COALESCE(NULLIF(monitor_number,''), '" + SAILING_BOX + "'), "
        "display_number = COALESCE(NULLIF(display_number,''), '" + SAILING_BOX + "'), "
        "show_on_event = true "
        "WHERE regatta_id = '%s' AND is_current "
        "AND (group_jid IS NULL OR btrim(group_jid) = '');"
    ) % (jid, subject, RID)
    subprocess.check_call(["sudo", "-u", "postgres", "psql", "-d", "sailors_master", "-c", sql])


def already_bound() -> str:
    out = subprocess.check_output(
        [
            "sudo", "-u", "postgres", "psql", "-d", "sailors_master", "-At", "-c",
            "SELECT COALESCE(group_jid,'') FROM event_whatsapp_groups "
            "WHERE regatta_id = '%s' AND is_current LIMIT 1;" % RID,
        ],
        text=True,
    ).strip()
    return out


def backfill(jid: str) -> None:
    if not INGEST.is_file():
        return
    subprocess.check_call(
        [sys.executable, str(INGEST), "--backfill-jid", jid],
        cwd=str(INGEST.parent),
    )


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


def extract_results_urls(text: str) -> list[str]:
    """Pull http(s) results URLs from a WhatsApp inbox line or message body."""
    found: list[str] = []
    seen: set[str] = set()
    blob = str(text or "")
    low = blob.lower()
    for raw in URL_RE.findall(blob):
        url = raw.rstrip(").,];")
        host = url.lower()
        if "sailingsa.co.za" in host:
            continue
        hinted = any(k in host for k in RESULTS_URL_HINTS) or any(
            k in low for k in ("result", "leader", "provisional", "final", ".pdf")
        )
        if not hinted:
            continue
        if url in seen:
            continue
        seen.add(url)
        found.append(url)
    return found


def check_windsail() -> None:
    """Always poll Windsail sid=572 for Mirror score updates (discards included)."""
    apply = APPLY_WINDSAIL if APPLY_WINDSAIL.is_file() else Path(__file__).resolve().with_name(
        "apply_mirror_windsail_572.py"
    )
    if not apply.is_file():
        print("windsail apply missing", apply)
        return
    out = subprocess.check_output([sys.executable, str(apply)], text=True, stderr=subprocess.STDOUT)
    print(out.rstrip())


def scan_results() -> None:
    """Grab results URLs from the Mirror WhatsApp groups. Do not replace the live sheet."""
    if RESULTS_PDF.is_file():
        mtime = datetime.fromtimestamp(RESULTS_PDF.stat().st_mtime, tz=SAST)
        print("results.pdf mtime", mtime.isoformat())
    else:
        print("results.pdf missing")
    if not INBOX.is_file():
        return
    hits = []
    grabbed: list[dict] = []
    for line in INBOX.read_text(errors="replace").splitlines()[-400:]:
        if RSA_JID not in line and NATS_JID not in line:
            continue
        low = line.lower()
        urls = extract_results_urls(line)
        if urls:
            for url in urls:
                grabbed.append({"url": url, "line": line[:220]})
        if urls or any(k in low for k in ("result", "leader", ".pdf", "provisional", "final")):
            hits.append(line[:220])
    print("result-like inbox rows", len(hits))
    for row in hits[-8:]:
        print(" result-row", row)
    print("results urls grabbed", len(grabbed))
    for row in grabbed[-8:]:
        print(" results-url", row["url"])
    if not grabbed:
        return
    urls = [WINDSAIL_URL] + [row["url"] for row in grabbed if row["url"] != WINDSAIL_URL]
    payload = {
        "regatta_id": RID,
        "updated_at": now_sast().isoformat(),
        "urls": urls,
    }
    try:
        RESULTS_URLS.parent.mkdir(parents=True, exist_ok=True)
        RESULTS_URLS.write_text(json.dumps(payload, indent=2) + "\n")
        print("results urls wrote", RESULTS_URLS)
    except OSError as exc:
        print("results urls write failed", type(exc).__name__)


def main() -> int:
    now = now_sast()
    try:
        check_windsail()
    except Exception as e:
        print("windsail failed", type(e).__name__, e)
    if not in_live_window(now):
        print("Mirror live window closed (until 18:00 last day) — skip look", now.isoformat())
        return 0
    token = env_token()
    if not wa_up():
        print("WA not UP — skip look")
        return 0
    bound = already_bound()
    if token:
        try:
            out = refresh(token)
            print("refresh", json.dumps({k: out.get(k) for k in ("ok", "count", "groups") if k in out} or {"ok": True}))
        except Exception as e:
            print("refresh failed", type(e).__name__)
        time.sleep(HTTP_GAP_SEC)
    found = []
    print("groups:")
    for g in groups():
        name = g.get("subject") or ""
        jid = g.get("jid") or ""
        print(" ", name, jid)
        if is_rsa_mirror_class(name) and jid:
            found.append((jid, name))
    jids = [j for j, _ in found]
    for extra in (bound, RSA_JID, NATS_JID):
        if extra and extra not in jids:
            jids.append(extra)
    for jid in jids:
        if pin_allow(jid):
            print("allow pinned", jid)
        else:
            print("allow already had", jid)
    rsa = next(((j, n) for j, n in found if "rsa" in n.lower()), found[0] if found else None)
    if rsa and not bound:
        print("BIND", rsa)
        bind(rsa[0], rsa[1])
        print("bound")
        bound = rsa[0]
    elif bound:
        print("already bound", bound)
    if not found and not bound:
        print("RSA Mirror Class not in participating groups")
        return 0
    pull = history_due()
    if pull:
        for i, jid in enumerate(jids):
            if i:
                time.sleep(HTTP_GAP_SEC)
            if token:
                try:
                    hist = fetch_history(token, jid)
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
    else:
        print("history throttle — skip fetch")
    scan_results()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
