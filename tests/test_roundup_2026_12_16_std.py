"""2026-12-16 is a YN-only live special on the weekly roundup template."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "sailing-roundup/issues/2026-12-16/index.html"
FEED = ROOT / "sailing-roundup/feed.json"
CARDS = ROOT / "sailing-roundup/cards.json"
HERO = ROOT / "sailing-roundup/issues/2026-12-16/media/ldyc-youth-nationals-live-aerial.jpg"


def test_2026_12_16_is_yn_live_special():
    t = HTML.read_text(encoding="utf-8")
    assert "<title>Special Roundup — 2026-12-16</title>" in t
    assert 'class="weekly-roundup-edition"' in t
    assert "WEDNESDAY 16 DECEMBER 2026" in t
    assert "Special Roundup" in t
    assert 'class="roundup-edition-no"' in t
    assert t.count("event-story") == 1
    assert "hero-support" in t
    assert "ldyc-youth-nationals-live-aerial.jpg" in t
    assert "2026-sa-sailing-youth-nationals-poster.jpg" not in t
    assert "hero-poster" not in t
    assert "fonts.googleapis.com" not in t
    assert "SPECIAL ·" not in t
    assert "Cape 31" not in t
    assert "Soling" not in t
    assert "Flying 15" not in t
    assert "/regatta/2026-12-16-ldyc-sa-sailing-youth-national-championship" in t
    assert "Dabchick" in t and "(26)" in t
    assert "ILCA 4" in t and "(5)" in t
    assert "ILCA 6" in t and "(16)" in t
    assert "Mirror" in t and "(9)" in t
    assert "Optimist A" in t and "(19)" in t
    assert "Optimist B" in t and "(17)" in t
    assert "92 boats" in t
    assert t.count("(26)") == 1
    assert t.count("(19)") == 1
    assert t.count("class='lede'") == 1
    assert "practice and setup" in t
    assert "Racing starts 17 December" in t
    assert "Day 1 of 6" not in t
    assert "event URL" not in t
    assert "as staged" not in t
    assert "club loads" not in t
    assert "event page" not in t.lower()
    assert "already stands" not in t
    assert HERO.is_file() and HERO.stat().st_size > 1000
    from PIL import Image
    w, h = Image.open(HERO).size
    assert w > h
    feed = json.loads(FEED.read_text(encoding="utf-8"))
    first = feed[0]
    assert first["url"].endswith("/issues/2026-12-16/")
    assert first["title"] == "Live Event — Special"
    assert first["headline"] == "SA Sailing Youth Nationals"
    assert "ldyc-youth-nationals-live-aerial.jpg" in first["image"]
    issue_json = json.loads((ROOT / "sailing-roundup/issues/2026-12-16/issue.json").read_text(encoding="utf-8"))
    assert issue_json["series"] == "Live Event"
    assert "ldyc-youth-nationals-live-aerial.jpg" in (issue_json["articles"][0]["hero_image"]["url"])
    assert issue_json["articles"][0]["editorial_headline"] == "SA Sailing Youth Nationals"
    assert "Cape 31" not in first["headline"]
    cards = json.loads(CARDS.read_text(encoding="utf-8"))
    issue = next(it for it in cards["issues"] if it["issue_id"] == "2026-12-16")
    assert len(issue["cards"]) == 1
    assert issue["cards"][0]["id"] == "2026-12-16-ldyc-sa-sailing-youth-national-championship"
    reels = (ROOT / "sailingsa/frontend/js/mm-lipton-reels-card.js").read_text(encoding="utf-8")
    assert "2026-12-16-ldyc-sa-sailing-youth-national-championship" in reels
    assert "ynNats" in reels
    assert "ynNatsCard" in reels
    media = (ROOT / "sailingsa/frontend/js/midmar-live-media.js").read_text()
    assert "isYnNats" in media
    assert "mmclip-c5a84e8fb624" in media
    assert "ynFirst" in media
    assert "fetchpriority=\"high\"" in media
    assert "mirrormm9" in media
    assert "fetchpriority=\"high\"" in reels
