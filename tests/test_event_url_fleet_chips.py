"""Staged Event URL fleets stay on landing chips even at 0 entries."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_keep():
    src = (ROOT / "api.py").read_text(encoding="utf-8")
    start = src.index("_EMPTY_FLEET_SHELL_RE = ")
    end = src.index("\ndef _event_truth_fingerprint", start)
    ns: dict = {}
    exec("import re\n" + src[start:end], ns)
    return ns["_keep_event_url_fleet_chip"]


def test_named_fleet_zero_entries_kept():
    keep = _load_keep()
    assert keep("Optimist A", 0) is True
    assert keep("Optimist B", 0) is True
    assert keep("Dabchick", 0) is True
    assert keep("ILCA 6", 12) is True


def test_empty_overall_shell_skipped():
    keep = _load_keep()
    assert keep("Overall", 0) is False
    assert keep("Open Fleet", 0) is False
    assert keep("Open1", 0) is False
    assert keep("", 0) is False


def test_overall_with_boats_kept():
    keep = _load_keep()
    assert keep("Overall", 8) is True
    assert keep("", 3) is True


def test_event_truth_does_not_drop_zero_entry_named_fleets():
    src = (ROOT / "api.py").read_text(encoding="utf-8")
    fn = src.split("def _event_truth_for", 1)[1].split("def _event_child_slug_from_labels", 1)[0]
    assert "if entries <= 0:" not in fn
    assert "_keep_event_url_fleet_chip" in fn


def test_landing_copy_keeps_compact_shell():
    js = (ROOT / "sailingsa/frontend/js/extracted/index-script-b6cfa28521.js").read_text(
        encoding="utf-8"
    )
    fn = js.split("function _saMirrorLandingCards", 1)[1].split("function renderRegattasTable", 1)[0]
    assert "_saCopyListCardOntoLanding(hero, src)" in fn
    assert "insertBefore(liveClone" not in fn
    assert "hero.parentNode.replaceChild" not in fn
    assert "function _saCopyListCardOntoLanding" in js
    assert "heroTitle.innerHTML = srcTitle.innerHTML" not in js
    assert "hero.setAttribute('data-start'" in js


def test_class_chips_set_src_immediately_and_drop_view_results_label():
    js = (ROOT / "sailingsa/frontend/js/extracted/index-script-b6cfa28521.js").read_text(
        encoding="utf-8"
    )
    assert "Or view results by class/fleet:" not in js
    assert "if (logoSrc) {\n                            chipLogo.src = logoSrc;" in js
    assert "if (notStarted) childEntries = null;" not in js
    assert "card.appendChild(childrenWrap)" in js
    assert "hero.insertBefore(kidsClone, hit)" in js
    io = js.split("function loadRegattaCardLogos", 1)[1]
    assert "if (idx < 6) return;" in io
    assert "if (idx < 18) return;" not in io


def test_season_series_not_cloned_live_on_landing():
    js = (ROOT / "sailingsa/frontend/js/extracted/index-script-b6cfa28521.js").read_text(
        encoding="utf-8"
    )
    assert "_saEventIsSeasonSeries" in js
    assert "_saLandingLiveCardTooLong" in js
    assert "_saEventSpanDays(startIso, endIso) > 14" in js
    fn = js.split("function _saRegattaListingIsLive", 1)[1].split("function _sortRegattasNewestFirst", 1)[0]
    assert "_saEventIsSeasonSeries(r)" in fn
    clone = js.split("function _saMirrorLandingCards", 1)[1].split("function renderRegattasTable", 1)[0]
    assert "insertBefore(liveClone" not in clone


def test_list_css_does_not_restyle_landing_cards():
    js = (ROOT / "sailingsa/frontend/js/extracted/index-script-b6cfa28521.js").read_text(
        encoding="utf-8"
    )
    fn = js.split("function ensureRegattaListCss", 1)[1].split("function dateShort", 1)[0]
    assert ".sa-home-regatta-wrap .sa-home-regatta-" in fn or "sa-home-regatta-(?!wrap)" in fn
    assert "css.replace(/(^|[},])(\\s*)\\.sa-home-regatta-(?!wrap)" in fn
    assert "_saCopyListCardOntoLanding(hero, src)" in js
    html = (ROOT / "sailingsa/frontend/index.html").read_text(encoding="utf-8")
    extra = html.split("LANDING_EXTRA_UPCOMING_BEGIN", 1)[1].split("LANDING_EXTRA_UPCOMING_END", 1)[0]
    assert "ussa" not in extra.lower()
    assert "mirror-nationals" not in extra.lower()
    assert "277068" not in html
    assert "id === '277068'" not in html
    yn = extra.split('data-event-id="46"', 1)[1].split("</article>", 1)[0]
    cape = extra.split('data-event-id="160752"', 1)[1].split("</article>", 1)[0]
    assert "</div></div><div class=\"sa-home-regatta-children\"" in yn
    assert "sa-home-regatta-children" not in cape
    assert "(19)" in yn and "(15)" in yn
    assert "Live Event" in yn and "Live Event" in cape
    assert "insertBefore(liveClone" not in js
    assert 'data-entries="19"' in yn and 'data-entries="15"' in yn
    assert "function _saCopyChipCountsFrom" in js
    css = (ROOT / "sailingsa/frontend/css/extracted/index-temp-landing-overrides-7fa534d4ba.css").read_text(
        encoding="utf-8"
    )
    chipn = css.split(".temp-landing-hero-image .sa-home-regatta-chip-n", 1)[1].split(
        ".temp-landing-hero-image .sa-home-regatta-children-chip.has-logo", 1
    )[0]
    assert "color: #334155" in chipn
    assert "border: none" in chipn
    assert "142c78 !important" not in chipn
    assert '"children children"' not in css
    ru = (ROOT / "sailingsa/frontend/js/landing-roundup-cards.js").read_text(encoding="utf-8")
    assert "card.hidden = true" not in ru


def test_upcoming_always_orange_and_fills_empty_event_logo():
    js = (ROOT / "sailingsa/frontend/js/extracted/index-script-b6cfa28521.js").read_text(
        encoding="utf-8"
    )
    assert "function _saPaintLandingUpcomingStd" in js
    assert "_saPaintLandingUpcomingStd(hero)" in js
    assert "sa-home-regatta-btn--later" not in js.split("else if (notStarted", 1)[1].split("if (isLiveWindow)", 1)[0]
    assert "isClubLogoPath(hostLogo)" in js
    assert "days-pill--later" not in js.split("if (daysLabel)", 1)[1].split("main.appendChild(meta)", 1)[0]


def test_interest_closed_when_classes_or_about_to_go_live():
    js = (ROOT / "sailingsa/frontend/js/event-interest.js").read_text(encoding="utf-8")
    fn = js.split("function interestOpen(card)", 1)[1].split("function clearInterest", 1)[0]
    assert "sa-home-regatta-children" in fn
    assert "entries > 0" in fn
    assert "days <= 1" in fn
    assert "function eciDaysUntil" in js
