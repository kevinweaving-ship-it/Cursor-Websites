#!/usr/bin/env python3
"""Copy Kevin's 7 Dec WhatsApp photos/video onto 2026-12-06-mac-tsl mm-clips."""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime as dt
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, "/var/www/sailingsa")
from sailingsa.backend.mm_event_clips import clip_from_upload

RID = "2026-12-06-mac-tsl"
SAST = ZoneInfo("Africa/Johannesburg")
MEDIA_DIRS = (
    Path("/opt/sailingsa-whatsapp-poc/state/event-whatsapp/media"),
    Path("/opt/arial-whatsapp-poc/state/event-whatsapp/media"),
)
STATIC = Path("/var/www/sailingsa")
JID = "120363432181554729@g.us"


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


def find_media(fname: str) -> Path | None:
    for d in MEDIA_DIRS:
        cand = d / fname
        if cand.is_file():
            return cand
    return None


def started_from(kind: str, fname: str, body: bytes, occurred: str) -> str:
    started = ""
    try:
        if kind == "photo":
            from PIL import Image
            from PIL.ExifTags import TAGS

            im = Image.open(BytesIO(body))
            exif = im.getexif() or {}
            for k, v in exif.items():
                if TAGS.get(k) == "DateTimeOriginal" and v:
                    started = dt.strptime(str(v), "%Y:%m:%d %H:%M:%S").replace(tzinfo=SAST).isoformat()
                    break
        elif kind == "video":
            import os
            import tempfile

            tmp = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
            try:
                tmp.write(body)
                tmp.close()
                pr = subprocess.run(
                    ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", tmp.name],
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                tags = (json.loads(pr.stdout or "{}").get("format") or {}).get("tags") or {}
                ct = tags.get("creation_time") or ""
                if ct:
                    started = dt.fromisoformat(ct.replace("Z", "+00:00")).astimezone(SAST).isoformat()
            finally:
                os.unlink(tmp.name)
    except Exception:
        started = ""
    if started:
        return started
    if occurred:
        return occurred
    return dt.now(SAST).isoformat()


def photo_size(kind: str, body: bytes) -> tuple[int, int]:
    if kind == "photo":
        try:
            from PIL import Image

            im = Image.open(BytesIO(body))
            return im.size
        except Exception:
            return 1280, 720
    return 1280, 720


def bind_group() -> None:
    psql(
        """
UPDATE public.event_whatsapp_groups
SET is_current = false, retired_at = COALESCE(retired_at, now())
WHERE regatta_id = '2026-10-17-mac-tsl-wc-team-sailing'
  AND is_current;

INSERT INTO public.event_whatsapp_groups (
  event_id, regatta_id, event_name_snapshot, group_jid, group_name,
  display_number, monitor_number, valid_from, valid_until, is_current, show_on_event, notes
)
SELECT 293461, '2026-12-06-mac-tsl', 'MAC TSL',
       '120363432181554729@g.us', 'MAC Media',
       '27608560172', '27608560172',
       DATE '2026-12-06', DATE '2026-12-08', true, true,
       'Dec TSL — MAC Media group + direct WhatsApp'
WHERE NOT EXISTS (
  SELECT 1 FROM public.event_whatsapp_groups WHERE regatta_id = '2026-12-06-mac-tsl'
);
"""
    )


def main() -> int:
    bind_group()
    raw = psql(
        """
SELECT COALESCE(json_agg(row_to_json(t) ORDER BY occurred_at, message_id), '[]'::json)
FROM (
  SELECT message_id, kind, COALESCE(media_filename,'') AS media_filename,
         COALESCE(occurred_at::text,'') AS occurred_at,
         COALESCE(caption,'') AS caption, COALESCE(body,'') AS body,
         COALESCE(media_mime,'') AS media_mime
  FROM public.event_whatsapp_messages
  WHERE occurred_at >= timestamptz '2026-12-07 00:00:00+02'
    AND kind IN ('photo','video')
) t;
"""
    )
    rows = json.loads(raw.strip() or "[]")
    n_ok = n_skip = 0
    for row in rows:
        kind = row.get("kind") or ""
        fname = row.get("media_filename") or ""
        occurred = row.get("occurred_at") or ""
        caption = row.get("caption") or ""
        body_txt = row.get("body") or ""
        mime = row.get("media_mime") or ""
        src = find_media(fname)
        if not src:
            print("missing", fname)
            n_skip += 1
            continue
        blob = src.read_bytes()
        if not blob:
            print("empty", fname)
            n_skip += 1
            continue
        w, h = photo_size(kind, blob)
        label = (caption or body_txt or "MAC TSL").strip()[:120] or "MAC TSL"
        try:
            clip = clip_from_upload(
                rid=RID,
                filename=fname,
                content_type=mime or ("image/jpeg" if kind == "photo" else "video/mp4"),
                body=blob,
                thumb_body=None,
                thumb_name="",
                label=label,
                started_at_raw=started_from(kind, fname, blob, occurred),
                width=w,
                height=h,
                static_dir=STATIC,
            )
            print("ok", kind, fname, clip.get("id"), clip.get("started_at"))
            n_ok += 1
        except Exception as e:
            print("fail", fname, e)
            n_skip += 1
    psql(
        """
UPDATE public.event_whatsapp_messages m
SET regatta_id = '2026-12-06-mac-tsl',
    event_whatsapp_id = COALESCE(
      m.event_whatsapp_id,
      (SELECT event_whatsapp_id FROM public.event_whatsapp_groups
       WHERE regatta_id = '2026-12-06-mac-tsl' AND is_current LIMIT 1)
    )
WHERE m.occurred_at >= timestamptz '2026-12-07 00:00:00+02'
  AND (m.regatta_id IS NULL OR btrim(m.regatta_id) = '');
"""
    )
    folder = STATIC / "assets" / "mm-clips" / RID
    subprocess.check_call(["chown", "-R", "www-data:www-data", str(folder)])
    print("done", "ok", n_ok, "skip", n_skip)
    clips = json.loads((folder / "clips.json").read_text())
    print("videos", len(clips.get("videos") or []))
    return 0 if n_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
