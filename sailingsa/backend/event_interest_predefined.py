"""Shared, read-only predefinition of upcoming event class choices.

Only public event/class metadata is cached. Interests, identities and counts
are never written to this cache. A new event is resolved on cache miss.
"""
from __future__ import annotations
import copy
import fcntl
import hashlib
import json
import os
import threading
import time
from pathlib import Path
import psycopg2.extras
from sailingsa.backend.event_interest_choices import class_catalogue, describe_choices

VERSION = "20261029-guardrails-v2"
CACHE = Path("/var/tmp/sailingsa_event_class_choices.json")
LOCK = Path("/var/tmp/sailingsa_event_class_choices.lock")
MAX_AGE = 300
POLL_SECONDS = 60
_MEMORY = {"mtime": None, "data": None}
_REGISTERED = False


def _read():
    try:
        stamp = CACHE.stat().st_mtime_ns
        if _MEMORY["mtime"] != stamp:
            data = json.loads(CACHE.read_text())
            _MEMORY.update(mtime=stamp, data=data)
        data = _MEMORY["data"]
        if isinstance(data, dict) and data.get("version") == VERSION:
            return data
    except (OSError, ValueError):
        pass
    return {"version":VERSION, "events":{}}


def _write(data):
    temporary = CACHE.with_name(CACHE.name + "." + str(os.getpid()) + ".tmp")
    temporary.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False))
    os.replace(temporary, CACHE)
    _MEMORY.update(mtime=None, data=None)


def _signature(cur, event_id):
    cur.execute("""
        SELECT md5(row_to_json(e)::text || COALESCE((
            SELECT jsonb_agg(to_jsonb(c) ORDER BY c.id)::text
            FROM public.event_edition_classes c WHERE c.event_id=e.event_id
        ), '')) AS signature
        FROM public.events e WHERE e.event_id=%s
    """, (event_id,))
    return str((cur.fetchone() or {}).get("signature") or "")


def _lock():
    handle = LOCK.open("a")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


def predefined_choices(cur, event_id):
    signature = _signature(cur, event_id)
    current = _read()
    entry = current.get("events", {}).get(str(event_id)) or {}
    if (entry.get("signature") == signature
            and time.time() - float(entry.get("at") or 0) < MAX_AGE):
        return copy.deepcopy(entry["choices"])
    choices = describe_choices(cur, event_id)
    handle = _lock()
    if handle:
        try:
            current = _read()
            current.setdefault("events", {})[str(event_id)] = {
                "signature":signature, "at":time.time(), "choices":choices
            }
            _write(current)
        finally:
            handle.close()
    return copy.deepcopy(choices)


def warm_upcoming(get_db_connection, return_db_connection):
    handle = _lock()
    if not handle:
        return 0
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("""
            SELECT event_id FROM public.events
            WHERE start_date >= CURRENT_DATE ORDER BY start_date,event_id
        """)
        ids = [int(r["event_id"]) for r in cur.fetchall() or []]
        catalogue = class_catalogue(cur)
        previous = _read().get("events", {})
        next_entries = {}
        now = time.time()
        for event_id in ids:
            signature = _signature(cur, event_id)
            old = previous.get(str(event_id)) or {}
            if old.get("signature") == signature and now-float(old.get("at") or 0) < MAX_AGE:
                next_entries[str(event_id)] = old
            else:
                next_entries[str(event_id)] = {
                    "signature":signature, "at":now,
                    "choices":describe_choices(cur,event_id,catalogue),
                }
        _write({"version":VERSION, "generated_at":now, "events":next_entries})
        return len(ids)
    finally:
        if cur:
            cur.close()
        if conn is not None:
            return_db_connection(conn)
        handle.close()


def register_predefined_class_service(app, get_db_connection, return_db_connection):
    """Predefine all future entries, refresh new arrivals, and keep startup non-blocking."""
    global _REGISTERED
    if _REGISTERED:
        return
    _REGISTERED = True
    stopped = threading.Event()

    def worker():
        while not stopped.is_set():
            try:
                count = warm_upcoming(get_db_connection, return_db_connection)
                if count:
                    print("[event_classes] predefined " + str(count) + " upcoming events", flush=True)
            except Exception as exc:
                print("[event_classes] predefinition failed: " + str(exc), flush=True)
            stopped.wait(POLL_SECONDS)

    @app.on_event("startup")
    async def start_predefinition():
        threading.Thread(target=worker, name="event-class-predefinition", daemon=True).start()

    @app.on_event("shutdown")
    async def stop_predefinition():
        stopped.set()
