#!/usr/bin/env python3
"""Ingest event WhatsApp group inbox.jsonl into Postgres.

Live copy: /opt/arial-whatsapp-poc/event_whatsapp_ingest.py
(systemd event-whatsapp-ingest.service). Clip onto whichever event is
current in event_whatsapp_groups (valid_from/until). Do not hardcode
Mirror/TSC/HMYC date windows — YN and the next event must just work.

Youth Nationals 2026 uses two groups:
  - Youth Nationals - LDYC 2026 (already a member)
  - 2026 Youth Nationals ONB (waiting for approval)
Event Reels is photos/videos only. Notices, stickers, voice, PDFs stay off
the media card. Groups with media_only skip storing those kinds too.

Group media: poc.js decrypts LID ciphertext (placeholder resend + history
with a real message id). A fake Date.now() history key never recovers it.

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
      g.regatta_id = '2026-12-16-ldyc-sa-sailing-youth-national-championship'
      AND (
        (lower({sql_str(subject)}) LIKE '%youth%' AND lower({sql_str(subject)}) LIKE '%national%')
        OR (lower({sql_str(subject)}) LIKE '%youth%' AND lower({sql_str(subject)}) LIKE '%onb%')
        OR lower({sql_str(subject)}) LIKE '%youth nats%'
        OR lower({sql_str(subject)}) LIKE '%ynats%'
        OR lower({sql_str(subject)}) LIKE '%yn 2026%'
        OR (lower({sql_str(subject)}) LIKE '%ldyc%' AND lower({sql_str(subject)}) LIKE '%youth%')
      )
    ) OR (
      g.regatta_id <> '2026-10-10-hmyc-dam-bottle-sprints'
      AND g.regatta_id <> '2026-10-17-mac-tsl-wc-team-sailing'
      AND g.regatta_id <> '2026-12-06-mac-tsl'
      AND g.regatta_id <> '2026-12-13-ldyc-mirror-nationals'
      AND g.regatta_id <> '2026-12-16-ldyc-sa-sailing-youth-national-championship'
      AND (
        lower({sql_str(subject)}) LIKE '%cape classic%'
        OR lower({sql_str(subject)}) LIKE '%zvyc%'
        OR lower({sql_str(subject)}) LIKE '%midmar%'
        OR lower({sql_str(subject)}) LIKE '%' || lower(COALESCE(g.event_name_snapshot,'')) || '%'
      )
    )
  )"""
    yn_slot = f"""(
      g.regatta_id <> '{YN_WA_RID}'
      OR (
        CASE
          WHEN lower({sql_str(subject)}) LIKE '%onb%' THEN
            (COALESCE(g.group_name, '') ILIKE '%onb%' OR COALESCE(g.notes, '') ILIKE '%onb%')
          ELSE
            COALESCE(g.group_name, '') NOT ILIKE '%onb%'
            AND COALESCE(g.notes, '') NOT ILIKE '%onb%'
        END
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
  AND {extra}
  AND {yn_slot};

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
    '2026-12-13-ldyc-mirror-nationals',
    '2026-12-16-ldyc-sa-sailing-youth-national-championship'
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
YN_WA_RID = "2026-12-16-ldyc-sa-sailing-youth-national-championship"
YN_LDYC_JID = "120363422398685299@g.us"  # Youth Nationals - LDYC 2026
YN_LDYC_NAME = "Youth Nationals - LDYC 2026"
YN_ONB_NAME = "2026 Youth Nationals ONB"
MIRROR_WA_JIDS = (
    "27721416961-1634487911@g.us",  # RSA mirror class
    "120363428550172928@g.us",  # 2026 Mirror Nationals LDYC
)
SAILING_BOX = "27608560172"


def subject_binds_yn(subject: str) -> bool:
    s = " ".join((subject or "").lower().split())
    if not s:
        return False
    if "youth" in s and "onb" in s:
        return True
    if "youth" in s and "national" in s:
        return True
    if "youth nats" in s or "ynats" in s or "yn 2026" in s:
        return True
    if "ldyc" in s and "youth" in s:
        return True
    return False


def is_event_media(o: dict | None) -> bool:
    """Photos and videos only. Notices, stickers, voice, PDFs are not Event Reels."""
    row = o or {}
    kind = str(row.get("kind") or "").lower()
    if kind not in ("photo", "video"):
        return False
    mime = str(row.get("media_mime") or "").lower()
    if "webp" in mime or "sticker" in mime:
        return False
    fname = str(row.get("media_filename") or "").lower()
    if fname.endswith(".webp"):
        return False
    return True


def is_direct_jid(jid: str, row: dict | None = None) -> bool:
    j = str(jid or "")
    if row and row.get("direct"):
        return True
    if j.endswith("@g.us"):
        return False
    return bool(j.endswith("@lid") or j.endswith("@s.whatsapp.net") or j)


def resolve_clip_rid(o: dict) -> str:
    """Clip onto the bound group event, else the current live event.

    Do not hardcode Mirror/TSC/HMYC date windows. YN (and the next event)
    must pick up automatically from event_whatsapp_groups.valid_from/until.
    Newest valid_from wins for DMs when two events overlap.
    """
    jid = str(o.get("group_jid") or "")
    if jid.endswith("@g.us"):
        rid = psql(
            f"""SELECT COALESCE(regatta_id,'') FROM public.event_whatsapp_groups
                WHERE is_current AND group_jid = {sql_str(jid)}
                ORDER BY (CURRENT_DATE BETWEEN valid_from AND valid_until) DESC,
                         valid_from DESC
                LIMIT 1;"""
        ).strip()
        if rid:
            return rid
    if is_direct_jid(jid, o):
        return psql(
            """SELECT COALESCE(regatta_id,'') FROM public.event_whatsapp_groups
               WHERE is_current AND show_on_event
                 AND CURRENT_DATE BETWEEN valid_from AND valid_until
               ORDER BY valid_from DESC, event_whatsapp_id DESC
               LIMIT 1;"""
        ).strip()
    return ""


def ensure_live_event_rows() -> None:
    """Open a WhatsApp slot for the next nationals so DMs/groups auto-bind."""
    psql(
        f"""
INSERT INTO public.event_whatsapp_groups (
  event_id, regatta_id, event_name_snapshot, display_number, monitor_number,
  valid_from, valid_until, is_current, show_on_event, notes
)
SELECT e.event_id, e.regatta_id, e.event_name,
       '{SAILING_BOX}', '{SAILING_BOX}',
       LEAST(e.start_date, CURRENT_DATE), e.end_date, true, true, 'auto live-event media'
FROM public.events e
WHERE e.regatta_id IS NOT NULL
  AND e.start_date IS NOT NULL
  AND e.end_date IS NOT NULL
  AND e.start_date <= CURRENT_DATE + 2
  AND e.end_date >= CURRENT_DATE
  AND (
    lower(e.event_name) LIKE '%national%'
    OR lower(e.event_name) LIKE '%youth nats%'
    OR e.regatta_id = '{YN_WA_RID}'
    OR e.regatta_id = '{MIRROR_WA_RID}'
  )
    AND NOT EXISTS (
    SELECT 1 FROM public.event_whatsapp_groups g
    WHERE g.regatta_id = e.regatta_id AND g.is_current
  );
"""
    )


def ensure_yn_group_slots() -> None:
    """LDYC group is already a member. ONB is waiting for approval.

    Two current rows so bind_group_to_live_event can fill ONB without
    overwriting the LDYC JID. Photos/videos only on both.
    """
    psql(
        f"""
ALTER TABLE public.event_whatsapp_groups
  ADD COLUMN IF NOT EXISTS media_only boolean NOT NULL DEFAULT false;

UPDATE public.event_whatsapp_groups
SET media_only = true
WHERE is_current AND regatta_id = '{YN_WA_RID}';

UPDATE public.event_whatsapp_groups
SET group_jid = '{YN_LDYC_JID}',
    group_name = '{YN_LDYC_NAME}',
    media_only = true
WHERE is_current AND regatta_id = '{YN_WA_RID}'
  AND COALESCE(group_name, '') NOT ILIKE '%onb%'
  AND COALESCE(notes, '') NOT ILIKE '%onb%'
  AND (group_jid = '{YN_LDYC_JID}'
       OR group_jid IS NULL
       OR btrim(COALESCE(group_jid, '')) = '');

DELETE FROM public.event_whatsapp_groups a
USING public.event_whatsapp_groups b
WHERE a.regatta_id = '{YN_WA_RID}' AND b.regatta_id = '{YN_WA_RID}'
  AND a.is_current AND b.is_current
  AND COALESCE(a.group_jid, '') = '{YN_LDYC_JID}'
  AND COALESCE(b.group_jid, '') = '{YN_LDYC_JID}'
  AND a.event_whatsapp_id > b.event_whatsapp_id;

INSERT INTO public.event_whatsapp_groups (
  event_id, regatta_id, event_name_snapshot, group_name,
  display_number, monitor_number, valid_from, valid_until,
  is_current, show_on_event, media_only, notes
)
SELECT e.event_id, e.regatta_id, e.event_name,
       '{YN_ONB_NAME}',
       '{SAILING_BOX}', '{SAILING_BOX}',
       LEAST(e.start_date, CURRENT_DATE), e.end_date,
       true, true, true,
       'Official Notice Board — waiting for approval. Photos/videos only; skip notices.'
FROM public.events e
WHERE e.regatta_id = '{YN_WA_RID}'
  AND NOT EXISTS (
    SELECT 1 FROM public.event_whatsapp_groups g
    WHERE g.regatta_id = e.regatta_id AND g.is_current
      AND (
        g.group_name ILIKE '%onb%'
        OR COALESCE(g.notes, '') ILIKE '%onb%'
      )
  );
"""
    )


_media_only_jids: set[str] | None = None


def media_only_jids() -> set[str]:
    global _media_only_jids
    if _media_only_jids is not None:
        return _media_only_jids
    raw = psql(
        "SELECT DISTINCT group_jid FROM public.event_whatsapp_groups "
        "WHERE is_current AND media_only AND group_jid IS NOT NULL AND btrim(group_jid) <> '';"
    )
    _media_only_jids = {j.strip() for j in raw.splitlines() if j.strip()}
    _media_only_jids.add(YN_LDYC_JID)
    return _media_only_jids


def maybe_post_midmar_mm_clip(o: dict) -> None:
    cap = str(o.get("caption") or o.get("body") or "")
    if cap.lower().startswith("leader board"):
        return
    """Copy a group photo/video onto the event media card."""
    from datetime import datetime as _dt, timezone as _tz
    from zoneinfo import ZoneInfo as _ZI
    _sast = _ZI("Africa/Johannesburg")
    kind = o.get("kind") or ""
    if not is_event_media(o):
        return
    rid = resolve_clip_rid(o)
    if not rid:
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
    _fallback = (o.get("sender_name") or "Event media").strip()[:120] or "Event media"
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
    if jid in media_only_jids() and not is_event_media(o):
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
      WHERE is_current AND group_jid = {sql_str(jid)}
      ORDER BY (CURRENT_DATE BETWEEN valid_from AND valid_until) DESC, valid_from DESC
      LIMIT 1),
    (SELECT regatta_id FROM public.event_whatsapp_groups
      WHERE is_current AND show_on_event
        AND CURRENT_DATE BETWEEN valid_from AND valid_until
        AND {('true' if is_direct_jid(jid, o) else 'false')}
      ORDER BY valid_from DESC, event_whatsapp_id DESC
      LIMIT 1)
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
ALTER TABLE public.event_whatsapp_groups
  ADD COLUMN IF NOT EXISTS media_only boolean NOT NULL DEFAULT false;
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
    try:
        ensure_live_event_rows()
    except Exception as e:
        print("ensure live events", e, file=sys.stderr, flush=True)
    try:
        ensure_yn_group_slots()
    except Exception as e:
        print("ensure yn groups", e, file=sys.stderr, flush=True)
    global _media_only_jids
    _media_only_jids = None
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
                if not is_event_media(o):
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
