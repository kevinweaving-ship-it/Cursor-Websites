"""Landing omit for USSA/Sothebys and Live Event / Special roundup series."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_extracted_js_omits_ussa_and_sothebys_from_landing_only():
    src = (ROOT / "js/extracted/index-script-b6cfa28521.js").read_text()
    assert "function _saLandingOmitHref" in src
    assert "2026-12-09-hmyc-ussa-sailing-championships" in src
    assert "2026-11-29-glyc-sothebys-trophy-2026-2027" in src
    fn = src.split("function _saMirrorLandingCards")[1].split("function renderRegattasTable")[0]
    assert "_saLandingOmitHref(href)" in fn
    boot = src.split("function _saBootLandingLiveCards")[1].split("if (document.readyState")[0]
    assert "_saLandingOmitRid" in boot
    listing = src.split("function _saRegattaListingIsLive")[1].split("function _sortRegattasNewestFirst")[0]
    assert "ussa-sailing-championships" not in listing
    assert "sothebys-trophy" not in listing


def test_landing_roundup_cards_keep_omit_hidden_and_show_live_event_special():
    src = (ROOT / "js/landing-roundup-cards.js").read_text()
    assert 'data-landing-omit' in src
    assert "2026-12-09-hmyc-ussa-sailing-championships" in src
    assert "function editionBadge" in src
    assert 'item.series || item.category_label' in src
    assert r"day\s*\d|results|" in src
    assert '"Special"' in src
    assert "aspect-ratio:16/9!important" in src
    assert "object-fit:cover!important" in src
    html = (ROOT / "sailingsa/frontend/index.html").read_text()
    assert "landing-roundup-cards.js?v=day1copy20261214" in html
    assert "index-script-b6cfa28521.js?v=hidelive20261213" in html
    assert 'data-landing-omit="1"' in html
    assert "2026-12-13-ldyc-mirror-nationals" in html


def test_special_live_event_issue_spans_mirror_and_youth():
    issue = (ROOT / "sailing-roundup/issues/2026-12-14/issue.json").read_text()
    html = (ROOT / "sailing-roundup/issues/2026-12-14/index.html").read_text()
    assert '"title": "Live Event"' in issue
    assert "Grant Ekermans leads the 2026 Mirror Nationals after Day 1" in issue
    assert "Mirror Nationals, SA Sailing Youth Nationals" not in issue
    assert "SPECIAL" in html or "Special" in html
    assert "13 December 2026" in html
    assert (
        "13–21 December 2026" in html
        or "13-21 December 2026" in html
        or "13–21 DECEMBER 2026" in html
        or "13-21 DECEMBER 2026" in html
    )
    assert "2026-12-13-ldyc-mirror-nationals" in html
    assert "2026-12-16-ldyc-sa-sailing-youth-national-championship" in html
    assert "ussa" not in html.lower()
    assert "Grant Ekermans" in html
    assert "/sailor/grant-ekermans" in html
    assert "media/2026-12-13-ldyc-mirror-nationals-hero.jpg" in html
    lead = html.split('id="sailing-2026-12-14"', 1)[1].split("</article>", 1)[0]
    h2 = lead.split('class="edition-headline">', 1)[1].split("</h2>", 1)[0]
    assert "Grant Ekermans" in h2
    assert "Day 1" in h2
    assert "SA Sailing Youth Nationals" not in h2
    assert 'data-role=\'hero\'' in lead or 'data-role="hero"' in lead
    assert "Day 1 of 3" in html
    assert "Mirror · 26 entries" in html
    assert html.count("<div class='board'>") == 1
    assert "Live standings" not in html
    assert "expands in place" not in html
    assert "does not invent" not in html
    assert "this story keeps" not in html.lower()
    assert "Monday-to-Sunday" not in html
    assert "Results are not on the SailingSA card" not in html
    assert "Windsail sid" not in html
    assert "SailingSA event" not in html
    assert "<ul class=\"sources\">" not in html
    assert "Headline Sponsor" in html
    assert "https://www.ziptrak.co.za/" in html
    assert "/artwork/Sponsor Logo/Ziptrak.svg" in html
    youth = html.split('id="2026-12-16-ldyc-sa-sailing-youth-national-championship"', 1)[1].split("</article>", 1)[0]
    assert "<div class='board'" not in youth
    assert "Headline Sponsor" not in youth
    board = html.split("<div class='board'>", 1)[1].split("</table>", 1)[0]
    assert board.count("<tr>") == 4
    assert "70412" not in board
    assert "<th>Rank</th>" in board
