"""History fetch must use a real WhatsApp message id, not Date.now()."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "sailingsa" / "deploy" / "look_mirror_class_whatsapp.py"


def _load():
    spec = importlib.util.spec_from_file_location("look_mirror_class_whatsapp", MOD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_last_inbox_key_skips_group_list_and_uses_real_id(tmp_path, monkeypatch):
    mod = _load()
    inbox = tmp_path / "inbox.jsonl"
    jid = "27721416961-1634487911@g.us"
    inbox.write_text(
        "\n".join(
            [
                '{"t":1,"kind":"group-list","groups":[]}',
                '{"t":2,"group_jid":"%s","wa_message_id":"ACDEADBEEF","sender_jid":"74376099700866@lid","kind":"video","occurred_at":1797317738000}'
                % jid,
                '{"t":3,"kind":"group-list","groups":[]}',
            ]
        )
        + "\n"
    )
    monkeypatch.setattr(mod, "INBOX", inbox)
    body = mod.last_inbox_key(jid)
    assert body["id"] == "ACDEADBEEF"
    assert body["participant"] == "74376099700866@lid"
    assert body["jid"] == jid
    assert body["ts"] == 1797317738000


def test_last_inbox_key_empty_inbox(tmp_path, monkeypatch):
    mod = _load()
    inbox = tmp_path / "inbox.jsonl"
    inbox.write_text("")
    monkeypatch.setattr(mod, "INBOX", inbox)
    body = mod.last_inbox_key("27721416961-1634487911@g.us")
    assert "id" not in body
    assert body["jid"] == "27721416961-1634487911@g.us"
    assert body["count"] == 80


def test_two_minute_look_does_not_poll_windsail():
    src = MOD.read_text()
    main = src.split("def main()")[1]
    assert 'if "--windsail" in sys.argv' in main
    assert main.count("check_windsail()") == 1


def test_window_covers_day3():
    mod = _load()
    from datetime import datetime
    from zoneinfo import ZoneInfo

    sast = ZoneInfo("Africa/Johannesburg")
    assert mod.in_live_window(datetime(2026, 12, 15, 8, 47, tzinfo=sast))
    assert mod.in_live_window(datetime(2026, 12, 16, 23, 59, tzinfo=sast))
    assert not mod.in_live_window(datetime(2026, 12, 17, 0, 1, tzinfo=sast))
