"""Youth Nationals 2026 WhatsApp: two groups, photos/videos only."""
from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INGEST = ROOT / "sailingsa/deploy/event_whatsapp_ingest.py"
ARCHIVE = ROOT / "sailingsa/deploy/event_group_archive.js"
LOOK = ROOT / "sailingsa/deploy/look_live_event_whatsapp.py"


def _load_ingest():
    spec = importlib.util.spec_from_file_location("event_whatsapp_ingest", INGEST)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_ingest_parses():
    ast.parse(INGEST.read_text(encoding="utf-8"))


def test_yn_subjects_bind_both_groups():
    yn = _load_ingest()
    assert yn.subject_binds_yn("Youth Nationals - LDYC 2026")
    assert yn.subject_binds_yn("2026 Youth Nationals ONB")
    assert yn.subject_binds_yn("2026 Youth Nationals ONB (waiting)")
    assert not yn.subject_binds_yn("Cape 31 Nationals")
    assert not yn.subject_binds_yn("")


def test_event_media_photos_videos_only():
    yn = _load_ingest()
    assert yn.is_event_media({"kind": "photo", "media_mime": "image/jpeg"})
    assert yn.is_event_media({"kind": "video", "media_mime": "video/mp4"})
    assert not yn.is_event_media({"kind": "text", "body": "Notice of Race posted"})
    assert not yn.is_event_media({"kind": "voice"})
    assert not yn.is_event_media({"kind": "other"})
    assert not yn.is_event_media({"kind": "photo", "media_mime": "image/webp"})
    assert not yn.is_event_media({"kind": "sticker"})
    assert not yn.is_event_media({"kind": "photo", "media_filename": "x.webp"})


def test_yn_slots_sql_has_onb_waiting_and_ldyc():
    src = INGEST.read_text(encoding="utf-8")
    assert "2026 Youth Nationals ONB" in src
    assert "Youth Nationals - LDYC 2026" in src
    assert "120363422398685299@g.us" in src
    assert "waiting for approval" in src
    assert "media_only" in src
    assert "Photos/videos only" in src or "photos/videos only" in src
    assert "ensure_yn_group_slots" in src
    assert "jid in media_only_jids() and not is_event_media(o)" in src
    assert "NOT ILIKE '%onb%'" in src
    assert "lower({sql_str(subject)}) LIKE '%onb%'" in src or "LIKE '%onb%'" in src


def test_archive_skips_notices_and_stickers():
    js = ARCHIVE.read_text(encoding="utf-8")
    assert "if (!isEventMedia(cls)) return false;" in js
    assert "kind: 'sticker'" in js
    assert "120363422398685299@g.us" in js
    assert "s.includes('onb')" in js
    assert "youth national" in js


def test_look_live_matches_onb():
    src = LOOK.read_text(encoding="utf-8")
    assert '"onb" in s' in src
