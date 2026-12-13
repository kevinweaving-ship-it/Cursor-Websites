from pathlib import Path
import importlib.util

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "sailingsa/deploy/look_mirror_class_whatsapp.py"


def _load():
    spec = importlib.util.spec_from_file_location("look_mirror_class_whatsapp", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_rsa_mirror_class_name_match():
    fn = _load().is_rsa_mirror_class
    assert fn("RSA Mirror Class")
    assert fn("rsa mirror class")
    assert fn("RSA Mirror")
    assert fn("Mirror Class RSA")
    assert fn("2026 Mirror Nationals")
    assert fn("LDYC Mirror")
    assert not fn("MAC Media")
    assert not fn("HMYC media")
    assert not fn("Sonnet Sailing")
    assert not fn("")


def test_look_script_targets_mirror_nats():
    src = SCRIPT.read_text()
    assert 'RID = "2026-12-13-ldyc-mirror-nationals"' in src
    assert "is_rsa_mirror_class" in src
    assert "--backfill-jid" in src
    assert "def pin_allow" in src
    assert "fetch-group-history" in src
    assert "27721416961-1634487911@g.us" in src
    assert "120363428550172928@g.us" in src
    assert "newly_pinned" in src
