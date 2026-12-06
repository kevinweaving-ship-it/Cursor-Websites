from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "sailing-roundup/issues/2026-12-07/index.html"
ISSUE = ROOT / "sailing-roundup/issues/2026-12-07/issue.json"


def test_roundup_sonnet_names_yann_dabbadie_not_james_rae():
    html = HTML.read_text()
    assert "James Rae" not in html
    assert 'href="/sailor/yann-dabbadie">Yann Dabbadie</a>' in html
    assert 'href="/sailor/gordon-guthrie">Gordon Guthrie</a>' in html
    assert "10 a point either side" in html
    data = json.loads(ISSUE.read_text())
    hyc = next(a for a in data["articles"] if a.get("id") == "2026-12-05-hyc-club-racing")
    sonnet = " ".join(b.get("text", "") for b in hyc.get("blocks") or [])
    assert "Yann Dabbadie" in sonnet
    assert "James Rae" not in sonnet
    assert "Gordon Guthrie 9" in sonnet
