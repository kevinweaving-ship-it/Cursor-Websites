from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
ISSUE = ROOT / "sailing-roundup/issues/2026-12-07"
HTML = (ISSUE / "index.html").read_text(encoding="utf-8")


def test_weekend_roundup_covers_hyc_and_mac_with_wind():
    assert "HYC Club Racing and MAC TSL" in HTML
    assert "Sean Kavanagh" in HTML
    assert "Martin Schultz" in HTML
    assert "Ben Madel" in HTML
    assert "15:00" in HTML
    assert "10:15" in HTML
    assert "17:30" in HTML
    assert "13:00" in HTML
    assert "noon" in HTML
    assert "SU" in HTML and "MAC A" in HTML
    assert "Dassen Island" not in HTML
    assert "mac-tsl-live-cards" not in HTML
    for banned in ("IOVERS2", "Wind2Speed", "W2SMAC01", "PWS", "SailingSA event media"):
        assert banned not in HTML
    assert HTML.count("Photo: Hermanus Yacht Club") >= 3
    assert "six races" in HTML
    assert "eight points" in HTML
    assert "Arton Trophy" in HTML
    assert "Cape Classic" in HTML
    assert "RCYC Sailing Academy A" in HTML
    data = json.loads((ISSUE / "issue.json").read_text())
    assert data["issue_id"] == "2026-12-07"
    ids = [a["id"] for a in data["articles"]]
    assert "2026-12-05-hyc-club-racing" in ids
    assert "2026-12-06-mac-tsl" in ids
    feed = json.loads((ROOT / "sailing-roundup/feed.json").read_text())
    assert feed[0]["url"].endswith("/issues/2026-12-07/")
    assert (ISSUE / "media/2026-12-05-hyc-club-racing-hero.jpg").stat().st_size > 10000
