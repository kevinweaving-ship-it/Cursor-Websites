from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "sailing-roundup/issues/2026-12-07/index.html"
ISSUE = ROOT / "sailing-roundup/issues/2026-12-07/issue.json"


def test_roundup_named_sailors_boats_and_classes_are_linked():
    html = HTML.read_text()
    for href, label in (
        ("/sailor/sean-kavanagh", "Sean Kavanagh"),
        ("/sailor/ralph-walton", "Ralph Walton"),
        ("/sailor/joshua-keytel", "Joshua Keytel"),
        ("/sailor/alistair-keytel", "Alistair Keytel"),
        ("/sailor/alan-keen", "Alan Keen"),
        ("/sailor/martin-schultz", "Martin Schultz"),
        ("/sailor/tim-deversen", "Tim Deversen"),
        ("/sailor/barry-jones", "Barry Jones"),
        ("/sailor/ben-madel", "Ben Madel"),
        ("/sailor/liam-geldenhuys", "Liam Geldenhuys"),
        ("/sailor/eric-haering", "Eric Haering"),
        ("/sailor/maximus-taylor", "Maximus Taylor"),
        ("/sailor/peter-du-preez", "Peter Du Preez"),
        ("/sailor/andrew-low", "Andrew Low"),
        ("/sailor/gordon-guthrie", "Gordon Guthrie"),
        ("/sailor/yann-dabbadie", "Yann Dabbadie"),
        ("/sailor/roger-hudson", "Roger Hudson"),
        ("/sailor/neal-delport", "Neal Delport"),
        ("/sailor/julia-walton", "Julia Walton"),
        ("/sailor/birgitta-weaving", "Birgitta Weaving"),
        ("/boat-name/libra", "Libra"),
        ("/boat-name/synergy", "Synergy"),
        ("/boat/carioca-14", "sail 14"),
        ("/class/carioca", "Carioca"),
        ("/class/sonnet", "Sonnet"),
        ("/club/hyc", "HYC"),
        ("/regatta/2026-11-22-hyc-carioca-arton-trophy", "Arton Trophy"),
        ("/regatta/2026-02-16-hyc-cape-classic-optimist-a", "Optimist A"),
        ("/class/ilca-6", "ILCA"),
        ("/club/mac", "Milnerton"),
        ("/regatta/2026-12-05-hyc-club-racing-ilca-club-champs", "laser"),
    ):
        assert f'href="{href}">{label}</a>' in html, (href, label)
    # Gold roundup links stay on <a>, including sailor names in the h2
    assert ".weekly-roundup-edition a{color:#e5c394" in html
    assert ".weekly-roundup-edition .story-heading h2 a,.weekly-roundup-edition .edition-headline a{color:#e5c394!important}" in html


def test_roundup_sonnet_names_yann_dabbadie_not_james_rae():
    html = HTML.read_text()
    assert "James Rae" not in html
    assert 'href="/sailor/yann-dabbadie">Yann Dabbadie</a>' in html
    assert 'href="/sailor/gordon-guthrie">Gordon Guthrie</a>' in html
    assert "10 a point either side" in html
    data = json.loads(ISSUE.read_text())
    assert data.get("status") == "published"
    hyc = next(a for a in data["articles"] if a.get("id") == "2026-12-05-hyc-club-racing")
    tsl = next(a for a in data["articles"] if a.get("id") == "2026-12-06-mac-tsl")
    sonnet = " ".join(b.get("text", "") for b in hyc.get("blocks") or [])
    assert "Yann Dabbadie" in sonnet
    assert "James Rae" not in sonnet
    assert "Gordon Guthrie 9" in sonnet
    assert hyc.get("review_status") == "rewritten"
    assert tsl.get("review_status") == "rewritten"
    assert hyc.get("ai_writer") == "desk"
    assert tsl.get("ai_writer") == "desk"
