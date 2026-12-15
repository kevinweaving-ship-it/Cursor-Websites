"""Live-event WhatsApp clip routing must not depend on hardcoded Mirror dates."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INGEST = ROOT / "sailingsa" / "deploy" / "event_whatsapp_ingest.py"
LIVE = ROOT / "sailingsa" / "deploy" / "look_live_event_whatsapp.py"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_direct_jid_detects_lid_and_not_groups():
    mod = _load(INGEST, "event_whatsapp_ingest")
    assert mod.is_direct_jid("74376099700866@lid", {"direct": False})
    assert mod.is_direct_jid("27608560172@s.whatsapp.net", {})
    assert not mod.is_direct_jid("27721416961-1634487911@g.us", {})
    assert mod.is_direct_jid("x@lid", {"direct": True})


def test_subject_looks_live_includes_youth_nationals():
    mod = _load(LIVE, "look_live_event_whatsapp")
    assert mod.subject_looks_live("2026 SA Sailing Youth Nationals")
    assert mod.subject_looks_live("Youth Nationals - LDYC 2026")
    assert mod.subject_looks_live("YN 2026 LDYC")
    assert mod.subject_looks_live("RSA mirror class")
    assert not mod.subject_looks_live("Sonnet Sailing")


def test_last_inbox_key_real_id():
    mod = _load(LIVE, "look_live_event_whatsapp")
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as td:
        inbox = Path(td) / "inbox.jsonl"
        jid = "120363428550172928@g.us"
        inbox.write_text(
            '{"t":1,"kind":"group-list","groups":[]}\n'
            '{"t":2,"group_jid":"%s","wa_message_id":"ACYES","sender_jid":"1@lid","kind":"photo","occurred_at":10}\n'
            % jid
        )
        mod.INBOX = inbox
        body = mod.last_inbox_key(jid)
        assert body["id"] == "ACYES"
