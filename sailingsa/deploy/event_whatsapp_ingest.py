#!/usr/bin/env python3
"""Ingest event WhatsApp group inbox.jsonl into Postgres. Keep everything.

Live copy: /opt/arial-whatsapp-poc/event_whatsapp_ingest.py
(systemd event-whatsapp-ingest.service). During a live event, DMs to the
event number must post onto that event's MM card immediately — same as
Lipton / HMYC. Do not leave the else-branch pointing at a closed event.

Group media (RSA mirror class, LDYC nats) is the same path: poc.js must
decrypt LID ciphertext (placeholder resend + history with a real message
id) so inbox.jsonl gets the photo/video and this watcher can clip it.
A fake Date.now() history key never recovers those messages.

Kinds stored: text, voice, photo, video, audio, other, empty, group-list.
Usage:
  python3 event_whatsapp_ingest.py           # one pass
  python3 event_whatsapp_ingest.py --watch
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

INBOX = Path("/opt/arial-whatsapp-poc/state/event-whatsapp/inbox.jsonl")
INBOX_SAILING = Path("/opt/sailingsa-whatsapp-poc/state/event-whatsapp/inbox.jsonl")
OFFSET = Path("/opt/arial-whatsapp-poc/state/event-whatsapp/ingest.offset")
OFFSET_SAILING = Path("/opt/sailingsa-whatsapp-poc/state/event-whatsapp/ingest.offset")
GROUPS = Path("/opt/arial-whatsapp-poc/state/event-whatsapp/groups.json")
GROUPS_SAILING = Path("/opt/sailingsa-whatsapp-poc/state/event-whatsapp/groups.json")

MESSAGES_DDL = r"""
CREATE TABLE IF NOT EXISTS public.event_whatsapp_messages (
  message_id bigserial PRIMARY KEY,
  event_whatsapp_id bigint,
  regatta_id text,
  group_jid text NOT NULL,
  wa_message_id text NOT NULL,
  from_me boolean,
  sender_jid text,
  sender_name text,
  kind text NOT NULL,
  body text,
  caption text,
  media_mime text,
  media_filename text,
  media_relpath text,
  media_bytes integer,
  duration_sec integer,
  media_error text,
  occurred_at timestamptz,
  ingested_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (group_jid, wa_message_id)
);
CREATE INDEX IF NOT EXISTS event_whatsapp_messages_regatta_idx
  ON public.event_whatsapp_messages (regatta_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS event_whatsapp_messages_group_idx
  ON public.event_whatsapp_messages (group_jid, occurred_at DESC);
"""


def psql(sql: str) -> str:
    r = subprocess.run(
        ["sudo", "-u", "postgres", "psql", "-d", "sailors_master", "-v", "ON_ERROR_STOP=1", "-At"],
        input=sql,
        text=True,
        capture_output=True,
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr or r.stdout)
    return r.stdout


def sql_str(v) -> str:
    if v is None:
        return "NULL"
    s = str(v).replace("'", "''")
    return "'" + s + "'"


def bind_group_to_live_event(jid: str, subject: str, force: bool = False) -> None:
    if not jid:
        return
    extra = "true" if force else f"""(
    (
      g.regatta_id = '2026-10-10-hmyc-dam-bottle-sprints'
      AND (
        lower({sql_str(subject)}) LIKE '%event media%'
        OR lower({sql_str(subject)}) LIKE '%hmyc media%'
        OR lower({sql_str(subject)}) LIKE '%dam bottle%'
        OR lower({sql_str(subject)}) LIKE '%sprints%'
      )
    ) OR (
      g.regatta_id IN ('2026-10-17-mac-tsl-wc-team-sailing', '2026-12-06-mac-tsl')
      AND (
        lower({sql_str(subject)}) LIKE '%mac media%'
        OR lower({sql_str(subject)}) LIKE '%mac%media%'
        OR lower({sql_str(subject)}) LIKE '%media%mac%'
        OR lower({sql_str(subject)}) LIKE '%tsl%media%'
      )
    ) OR (
      g.regatta_id = '2026-12-13-ldyc-mirror-nationals'
      AND (
        (lower({sql_str(subject)}) LIKE '%rsa%' AND lower({sql_str(subject)}) LIKE '%mirror%')
        OR lower({sql_str(subject)}) LIKE '%mirror class%'
        OR (lower({sql_str(subject)}) LIKE '%mirror%' AND lower({sql_str(subject)}) LIKE '%national%')
        OR (lower({sql_str(subject)}) LIKE '%ldyc%' AND lower({sql_str(subject)}) LIKE '%mirror%')
      )
    ) OR (
      g.regatta_id <> '2026-10-10-hmyc-dam-bottle-sprints'
      AND g.regatta_id <> '2026-10-17-mac-tsl-wc-team-sailing'
      AND g.regatta_id <> '2026-12-06-mac-tsl'
      AND g.regatta_id <> '2026-12-13-ldyc-mirror-nationals'
      AND (
        lower({sql_str(subject)}) LIKE '%cape classic%'
        OR lower({sql_str(subject)}) LIKE '%zvyc%'
        OR lower({sql_str(subject)}) LIKE '%midmar%'
        OR lower({sql_str(subject)}) LIKE '%' || lower(COALESCE(g.event_name_snapshot,'')) || '%'
      )
    )
  )"""
    psql(
        f"""
UPDATE public.event_whatsapp_groups g
SET group_jid = {sql_str(jid)},
    group_name = COALESCE(NULLIF({sql_str(subject)}, ''), g.group_name)
WHERE g.is_current
  AND (g.group_jid IS NULL OR btrim(COALESCE(g.group_jid, '')) = '')
  AND CURRENT_DATE BETWEEN g.valid_from AND g.valid_until
  AND {extra};

UPDATE public.events e
SET extras = COALESCE(e.extras, '{{}}'::jsonb) || jsonb_build_object(
  'whatsapp', COALESCE(e.extras->'whatsapp', '{{}}'::jsonb) || jsonb_build_object(
    'group_jid', g.group_jid,
    'group_name', g.group_name
  )
)
FROM public.event_whatsapp_groups g
WHERE e.event_id = g.event_id
  AND g.regatta_id IN (
    '2026-09-13-zvyc-cape-classic',
    '2026-09-19-hmyc-midmar-cup',
    '2026-10-10-hmyc-dam-bottle-sprints',
    '2026-10-17-mac-tsl-wc-team-sailing',
    '2026-12-06-mac-tsl',
    '2026-12-13-ldyc-mirror-nationals'
  )
  AND g.group_jid IS NOT NULL;
"""
    )



MEDIA_DIR = Path("/opt/arial-whatsapp-poc/state/event-whatsapp/media")
MEDIA_DIR_SAILING = Path("/opt/sailingsa-whatsapp-poc/state/event-whatsapp/media")
MM_RID = "2026-09-19-hmyc-midmar-cup"
MM_STATIC = Path("/var/www/sailingsa")


DART_WA_JID = "120363426250399531@g.us"
DART_WA_RID = "2026-09-24-hmyc-dart-18-nationals"
DAM_WA_RID = "2026-10-10-hmyc-dam-bottle-sprints"
MAC_WA_RID = "2026-12-06-mac-tsl"
SONNET_WA_RID = "2026-12-30-hyc-sonnet-nationals"
FF_WA_RID = "2026-11-14-hmyc-flying-fifteen-soling-nationals"
TSC_WA_RID = "2026-11-28-tsc-cape-classic"
HYC_WA_RID = "2026-12-05-hyc-club-racing"
MIRROR_WA_RID = "2026-12-13-ldyc-mirror-nationals"
MIRROR_WA_JIDS = (
    "27721416961-1634487911@g.us",  # RSA mirror class
    "120363428550172928@g.us",  # 2026 Mirror Nationals LDYC
)

def maybe_post_midmar_mm_clip(o: dict) -> None:
    cap = str(o.get("caption") or o.get("body") or "")
    if cap.lower().startswith("leader board"):
        return
    """Copy a group photo/video onto the event media card."""
    from datetime import datetime as _dt, timezone as _tz
    from zoneinfo import ZoneInfo as _ZI
    _sast = _ZI("Africa/Johannesburg")
    kind = o.get("kind") or ""
    if kind not in ("photo", "video"):
        return
    jid = str(o.get("group_jid") or "")
    rid = psql(
        f"""SELECT COALESCE(regatta_id,'') FROM public.event_whatsapp_groups
            WHERE is_current AND group_jid = {sql_str(jid)} LIMIT 1;"""
    ).strip()
    # Direct chats to the new event number are not a group, so the lookup is blank.
    # HMYC media is one group reused per event. During this nationals window, post it here.
    _hmyc_media = jid == "120363412636485119@g.us"
    _is_direct = bool(o.get("direct")) or str(jid).endswith("@lid")
    if _hmyc_media:
        rid = FF_WA_RID
    if _is_direct:
        _now_direct = _dt.now(_sast)
        # Same as Lipton / HMYC: photos to the event number land on the live RID.
        if _dt(2026, 12, 13, 0, 0, tzinfo=_sast) <= _now_direct <= _dt(2026, 12, 16, 23, 59, tzinfo=_sast):
            rid = MIRROR_WA_RID
        elif _dt(2026, 12, 5, 0, 0, tzinfo=_sast) <= _now_direct <= _dt(2026, 12, 6, 23, 59, tzinfo=_sast):
            rid = HYC_WA_RID
        elif _dt(2026, 12, 7, 0, 0, tzinfo=_sast) <= _now_direct <= _dt(2026, 12, 8, 23, 59, tzinfo=_sast):
            rid = MAC_WA_RID
        else:
            rid = TSC_WA_RID
    _is_dart = rid == DART_WA_RID or jid == DART_WA_JID
    _is_dam = rid == DAM_WA_RID
    _is_mm = rid == MM_RID
    _is_mac = rid == MAC_WA_RID
    _is_sonnet = rid == SONNET_WA_RID
    _is_ff = rid == FF_WA_RID
    _is_tsc = rid == TSC_WA_RID
    _is_hyc = rid == HYC_WA_RID
    _is_mirror = rid == MIRROR_WA_RID or jid in MIRROR_WA_JIDS
    if _is_mirror:
        rid = MIRROR_WA_RID
    if not (_is_dart or _is_dam or _is_mm or _is_mac or _is_sonnet or _is_ff or _is_tsc or _is_hyc or _is_mirror):
        return
    _cutoff = _dt(2026, 9, 20, 18, 0, tzinfo=_sast)
    _dart_open = _dt(2026, 9, 24, 0, 0, tzinfo=_sast)
    _dart_close = _dt(2026, 9, 27, 23, 59, tzinfo=_sast)
    _dam_open = _dt(2026, 10, 10, 0, 0, tzinfo=_sast)
    _dam_close = _dt(2026, 10, 12, 23, 59, tzinfo=_sast)
    _mac_open = _dt(2026, 12, 6, 0, 0, tzinfo=_sast)
    _mac_close = _dt(2026, 12, 8, 23, 59, tzinfo=_sast)
    _sonnet_open = _dt(2026, 12, 26, 0, 0, tzinfo=_sast)
    _sonnet_close = _dt(2026, 12, 31, 23, 59, tzinfo=_sast)
    # Nationals were 14-15 Nov. Media was sent to the new number after the weekend.
    _ff_open = _dt(2026, 11, 14, 0, 0, tzinfo=_sast)
    _ff_close = _dt(2026, 11, 30, 23, 59, tzinfo=_sast)
    _tsc_open = _dt(2026, 11, 28, 0, 0, tzinfo=_sast)
    _tsc_close = _dt(2026, 12, 2, 23, 59, tzinfo=_sast)
    _hyc_open = _dt(2026, 12, 5, 0, 0, tzinfo=_sast)
    _hyc_close = _dt(2026, 12, 6, 23, 59, tzinfo=_sast)
    _mirror_open = _dt(2026, 12, 13, 0, 0, tzinfo=_sast)
    _mirror_close = _dt(2026, 12, 16, 23, 59, tzinfo=_sast)
    _now = _dt.now(_sast)
    if _is_dart:
        if _now < _dart_open or _now > _dart_close:
            return
    elif _is_dam:
        if _now < _dam_open or _now > _dam_close:
            return
    elif _is_mac:
        if _now < _mac_open or _now > _mac_close:
            return
    elif _is_sonnet:
        if _now < _sonnet_open or _now > _sonnet_close:
            return
    elif _is_ff:
        if _now < _ff_open or _now > _ff_close:
            return
    elif _is_tsc:
        if _now < _tsc_open or _now > _tsc_close:
            return
    elif _is_hyc:
        if _now < _hyc_open or _now > _hyc_close:
            return
    elif _is_mirror:
        if _now < _mirror_open or _now > _mirror_close:
            return
    elif _now >= _cutoff:  # MIDMAR_DROP_1801_v1
        return
    _occ = o.get("occurred_at") or o.get("t")
    try:
        _ms = int(_occ)
        if _ms < 10**12:
            _ms *= 1000
        _when = _dt.fromtimestamp(_ms / 1000, tz=_tz.utc).astimezone(_sast)
        if _is_dart:
            if _when < _dart_open or _when > _dart_close:
                return
        elif _is_dam:
            if _when < _dam_open or _when > _dam_close:
                return
        elif _is_mac:
            if _when < _mac_open or _when > _mac_close:
                return
        elif _is_sonnet:
            if _when < _sonnet_open or _when > _sonnet_close:
                return
        elif _is_ff:
            if _when < _ff_open or _when > _ff_close:
                return
        elif _is_tsc:
            if _when < _tsc_open or _when > _tsc_close:
                return
        elif _is_hyc:
            if _when < _hyc_open or _when > _hyc_close:
                return
        elif _is_mirror:
            if _when < _mirror_open or _when > _mirror_close:
                return
        elif _when > _cutoff:
            return
    except Exception:
        pass
    if rid == DART_WA_RID or rid == DAM_WA_RID or rid == MAC_WA_RID or rid == SONNET_WA_RID or rid == FF_WA_RID or rid == TSC_WA_RID or rid == HYC_WA_RID or rid == MIRROR_WA_RID:
        pass
    elif rid != MM_RID:
        return
    fname = o.get("media_filename") or ""
    src = None
    if fname:
        for _mdir in (MEDIA_DIR, MEDIA_DIR_SAILING):
            _cand = _mdir / fname
            if _cand.is_file():
                src = _cand
                break
    if not fname or src is None:
        return
    body = src.read_bytes()
    if not body:
        return
    _fallback = "Mirror Nationals" if _is_mirror else ("HYC Club Racing" if _is_hyc else ("2026 TSC Cape Classic" if _is_tsc else ("Flying Fifteen & Soling Nationals" if _is_ff else ("Sonnet" if _is_sonnet else ("MAC Media" if _is_mac else ("Dam Bottle" if _is_dam else ("Dart 18" if _is_dart else "Midmar")))))))
    if (_is_ff or _is_tsc) and not (str(o.get("caption") or "").strip() or str(o.get("body") or "").strip()):
        label = _fallback
    else:
        label = (o.get("caption") or o.get("body") or o.get("sender_name") or _fallback).strip()[:120] or _fallback
    occurred = o.get("occurred_at")
    started = ""
    try:
        from datetime import datetime as _dt
        from zoneinfo import ZoneInfo as _ZI
        _sast = _ZI("Africa/Johannesburg")
        if kind == "photo":
            from PIL import Image
            from PIL.ExifTags import TAGS
            from io import BytesIO
            _im = Image.open(BytesIO(body))
            _exif = _im.getexif() or {}
            for _k, _v in _exif.items():
                if TAGS.get(_k) == "DateTimeOriginal" and _v:
                    started = _dt.strptime(str(_v), "%Y:%m:%d %H:%M:%S").replace(tzinfo=_sast).isoformat()
                    break
        elif kind == "video":
            import subprocess, tempfile, os
            _tmp = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
            try:
                _tmp.write(body)
                _tmp.close()
                _pr = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", _tmp.name], capture_output=True, text=True, timeout=20)
                _tags = (json.loads(_pr.stdout or "{}").get("format") or {}).get("tags") or {}
                _ct = _tags.get("creation_time") or ""
                if _ct:
                    started = _dt.fromisoformat(_ct.replace("Z", "+00:00")).astimezone(_sast).isoformat()
            finally:
                os.unlink(_tmp.name)
    except Exception:
        started = ""
    if not started:
        _head = str(fname).split("_", 1)[0]
        if _head.isdigit() and len(_head) >= 13:
            try:
                started = _dt.fromtimestamp(int(_head) / 1000, tz=_sast).isoformat()
            except Exception:
                started = ""
    if not started and occurred:
        try:
            started = __import__("datetime").datetime.fromtimestamp(int(occurred) / 1000, tz=__import__("datetime").timezone.utc).isoformat()
        except Exception:
            started = ""
    w = h = 0
    if kind == "photo":
        try:
            from PIL import Image
            from io import BytesIO
            im = Image.open(BytesIO(body))
            w, h = im.size
        except Exception:
            w, h = 1280, 720
    else:
        w, h = 1280, 720
    import sys
    sys.path.insert(0, "/var/www/sailingsa")
    from sailingsa.backend.mm_event_clips import clip_from_upload
    clip_from_upload(
        rid=rid,
        filename=fname,
        content_type=o.get("media_mime") or ("image/jpeg" if kind == "photo" else "video/mp4"),
        body=body,
        thumb_body=None,
        thumb_name="",
        label=label,
        started_at_raw=started,
        width=w,
        height=h,
        static_dir=MM_STATIC,
    )
    print("midmar mm-clip", label, fname)

def ingest_line(o: dict) -> None:
    kind = o.get("kind") or "other"
    if kind == "group-list":
        groups = o.get("groups") or []
        for g in groups:
            bind_group_to_live_event(str(g.get("jid") or ""), str(g.get("subject") or ""))
        return
    jid = o.get("group_jid") or ""
    mid = o.get("wa_message_id") or ""
    if not jid or not mid:
        return
    occurred = o.get("occurred_at") or o.get("t")
    occurred_sql = "NULL"
    try:
        ms = int(occurred)
        if ms < 10**12:
            ms *= 1000
        occurred_sql = f"to_timestamp({ms / 1000.0})"
    except Exception:
        occurred_sql = "now()"
    mb = int(o["media_bytes"]) if o.get("media_bytes") is not None else None
    dur = int(o["duration_sec"]) if o.get("duration_sec") is not None else None
    psql(
        f"""
INSERT INTO public.event_whatsapp_messages (
  event_whatsapp_id, regatta_id, group_jid, wa_message_id, from_me,
  sender_jid, sender_name, kind, body, caption,
  media_mime, media_filename, media_relpath, media_bytes, duration_sec, media_error, occurred_at
) VALUES (
  (SELECT event_whatsapp_id FROM public.event_whatsapp_groups
    WHERE is_current AND group_jid = {sql_str(jid)} LIMIT 1),
  COALESCE(
    (SELECT regatta_id FROM public.event_whatsapp_groups
      WHERE is_current AND group_jid = {sql_str(jid)} LIMIT 1),
    (SELECT '{MIRROR_WA_RID}' WHERE {('true' if (o.get('direct') or str(jid).endswith('@lid')) else 'false')}
      AND {occurred_sql} >= timestamptz '2026-12-13 00:00:00+02'
      AND {occurred_sql} <= timestamptz '2026-12-16 23:59:59+02'),
    (SELECT '{HYC_WA_RID}' WHERE {('true' if (o.get('direct') or str(jid).endswith('@lid')) else 'false')}
      AND {occurred_sql} >= timestamptz '2026-12-05 00:00:00+02'
      AND {occurred_sql} <= timestamptz '2026-12-06 23:59:59+02'),
    (SELECT '{MAC_WA_RID}' WHERE {('true' if (o.get('direct') or str(jid).endswith('@lid')) else 'false')}
      AND {occurred_sql} >= timestamptz '2026-12-07 00:00:00+02'
      AND {occurred_sql} <= timestamptz '2026-12-08 23:59:59+02'),
    (SELECT '{TSC_WA_RID}' WHERE {('true' if (o.get('direct') or str(jid).endswith('@lid')) else 'false')}
      AND {occurred_sql} >= timestamptz '2026-11-28 00:00:00+02'
      AND {occurred_sql} <= timestamptz '2026-12-02 23:59:59+02')
  ),
  {sql_str(jid)}, {sql_str(mid)}, {('true' if o.get('from_me') else 'false')},
  {sql_str(o.get('sender_jid'))}, {sql_str(o.get('sender_name'))}, {sql_str(kind)},
  {sql_str(o.get('body'))}, {sql_str(o.get('caption'))},
  {sql_str(o.get('media_mime'))}, {sql_str(o.get('media_filename'))}, {sql_str(o.get('media_relpath'))},
  {mb if mb is not None else 'NULL'},
  {dur if dur is not None else 'NULL'},
  {sql_str(o.get('media_error'))}, {occurred_sql}
)
ON CONFLICT (group_jid, wa_message_id) DO UPDATE SET
  kind = EXCLUDED.kind,
  body = COALESCE(NULLIF(EXCLUDED.body, ''), event_whatsapp_messages.body),
  caption = COALESCE(NULLIF(EXCLUDED.caption, ''), event_whatsapp_messages.caption),
  media_mime = COALESCE(EXCLUDED.media_mime, event_whatsapp_messages.media_mime),
  media_filename = COALESCE(EXCLUDED.media_filename, event_whatsapp_messages.media_filename),
  media_relpath = COALESCE(EXCLUDED.media_relpath, event_whatsapp_messages.media_relpath),
  media_bytes = COALESCE(EXCLUDED.media_bytes, event_whatsapp_messages.media_bytes),
  duration_sec = COALESCE(EXCLUDED.duration_sec, event_whatsapp_messages.duration_sec),
  media_error = EXCLUDED.media_error,
  sender_name = COALESCE(NULLIF(EXCLUDED.sender_name, ''), event_whatsapp_messages.sender_name),
  event_whatsapp_id = COALESCE(EXCLUDED.event_whatsapp_id, event_whatsapp_messages.event_whatsapp_id),
  regatta_id = COALESCE(EXCLUDED.regatta_id, event_whatsapp_messages.regatta_id)
WHERE event_whatsapp_messages.kind IN ('empty', 'other')
   OR length(COALESCE(EXCLUDED.body, '')) > length(COALESCE(event_whatsapp_messages.body, ''));
"""
    )

    try:
        maybe_post_midmar_mm_clip(o)
    except Exception as e:
        print('midmar mm-clip skip', e, file=sys.stderr)


def read_offset() -> int:
    try:
        return int(OFFSET.read_text().strip() or "0")
    except Exception:
        return 0


def write_offset(n: int) -> None:
    OFFSET.parent.mkdir(parents=True, exist_ok=True)
    OFFSET.write_text(str(n))


_ddl_done = False
_groups_mtime = None


SHOW_DDL = r"""
ALTER TABLE public.event_whatsapp_groups
  ADD COLUMN IF NOT EXISTS show_on_event boolean NOT NULL DEFAULT false;
GRANT SELECT, INSERT, UPDATE ON public.event_whatsapp_groups TO sailors_user;
GRANT SELECT, INSERT, UPDATE ON public.event_whatsapp_messages TO sailors_user;
"""


def ensure_ddl() -> None:
    global _ddl_done
    if _ddl_done:
        return
    psql(MESSAGES_DDL)
    psql(SHOW_DDL)
    _ddl_done = True


_groups_mtime_sailing = None


def _bind_groups_path(path: Path) -> None:
    if not path.exists():
        return
    try:
        data = json.loads(path.read_text())
        groups = data.get("groups") or []
        for g in groups:
            bind_group_to_live_event(str(g.get("jid") or ""), str(g.get("subject") or ""))
    except Exception as e:
        print("groups.json", path, e, file=sys.stderr)


def maybe_bind_groups_file() -> None:
    global _groups_mtime, _groups_mtime_sailing
    if GROUPS.exists():
        mt = GROUPS.stat().st_mtime
        if _groups_mtime is None or mt > _groups_mtime:
            _groups_mtime = mt
            _bind_groups_path(GROUPS)
    if GROUPS_SAILING.exists():
        mt = GROUPS_SAILING.stat().st_mtime
        if _groups_mtime_sailing is None or mt > _groups_mtime_sailing:
            _groups_mtime_sailing = mt
            _bind_groups_path(GROUPS_SAILING)


LIVE_JSON = Path("/var/www/sailingsa/js/event-whatsapp-live.json")
DUMP_SQL = r"""
SELECT json_build_object(
  'ok', true,
  'regatta_id', '2026-09-13-zvyc-cape-classic',
  'show', COALESCE((
    SELECT g.show_on_event
    FROM public.event_whatsapp_groups g
    WHERE g.regatta_id = '2026-09-13-zvyc-cape-classic' AND g.is_current
    LIMIT 1
  ), false),
  'messages', '[]'::json
);
"""


def dump_live_json() -> None:
    raw = (psql(DUMP_SQL) or "").strip()
    if not raw:
        return
    LIVE_JSON.parent.mkdir(parents=True, exist_ok=True)
    tmp = LIVE_JSON.with_suffix(".json.tmp")
    tmp.write_text(raw + "\n", encoding="utf-8")
    tmp.replace(LIVE_JSON)
    try:
        os.chmod(LIVE_JSON, 0o644)
    except Exception:
        pass


def _drain(inbox: Path, offset_path: Path) -> int:
    if not inbox.exists():
        return 0
    try:
        off = int(offset_path.read_text().strip() or "0")
    except Exception:
        off = 0
    n = 0
    with inbox.open("r", encoding="utf-8", errors="replace") as f:
        f.seek(off)
        while True:
            pos = f.tell()
            line = f.readline()
            if not line:
                offset_path.parent.mkdir(parents=True, exist_ok=True)
                offset_path.write_text(str(pos))
                break
            if not line.strip():
                continue
            try:
                o = json.loads(line)
            except Exception:
                continue
            ingest_line(o)
            n += 1
            offset_path.write_text(str(f.tell()))
    return n


def one_pass() -> int:
    ensure_ddl()
    maybe_bind_groups_file()
    n = 0
    n += _drain(INBOX, OFFSET)
    n += _drain(INBOX_SAILING, OFFSET_SAILING)
    return n


def backfill_group_media(jid: str) -> int:
    """Re-post photo/video already in the inbox once the group is bound."""
    want = str(jid or "").strip()
    if not want:
        return 0
    n = 0
    for inbox in (INBOX, INBOX_SAILING):
        if not inbox.exists():
            continue
        with inbox.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                if str(o.get("group_jid") or "") != want:
                    continue
                if (o.get("kind") or "") not in ("photo", "video"):
                    continue
                try:
                    maybe_post_midmar_mm_clip(o)
                    n += 1
                except Exception as e:
                    print("backfill", want, e, file=sys.stderr, flush=True)
    print("backfill", want, n, flush=True)
    return n


def main() -> int:
    if "--backfill-jid" in sys.argv:
        try:
            jid = sys.argv[sys.argv.index("--backfill-jid") + 1]
        except Exception:
            print("usage: event_whatsapp_ingest.py --backfill-jid <jid>", file=sys.stderr)
            return 2
        ensure_ddl()
        maybe_bind_groups_file()
        backfill_group_media(jid)
        return 0
    watch = "--watch" in sys.argv
    force_dump = "--dump" in sys.argv
    while True:
        try:
            n = one_pass()
            if n:
                print("ingested", n, flush=True)
            try:
                if n or force_dump or not LIVE_JSON.exists():
                    dump_live_json()
            except Exception as dump_err:
                print("live json", dump_err, file=sys.stderr, flush=True)
        except Exception as e:
            print("ingest error", e, file=sys.stderr, flush=True)
        if not watch:
            return 0
        time.sleep(2)


if __name__ == "__main__":
    raise SystemExit(main())
