from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RID = "2026-12-30-hyc-sonnet-nationals"


def _sonnet_block():
    src = (ROOT / "api.py").read_text()
    start = src.index(f'elif str(regatta_id) == "{RID}":')
    end = src.index("elif ", start + 1)
    return src[start:end]


def test_api_injects_hyc_cam_not_empty_leaderboard():
    block = _sonnet_block()
    assert "live-cam-sources.js?v=clubwx23" in block
    assert "midmar-live-media.js?v=sonnet5" in block
    assert "club-live-media.js?v=wxlive10" in block
    assert "midmar-leaderboard.js" not in block
    assert "midmar-media-rotate.js" not in block
    assert "_hyc_sonnet_live_cards_html" in block
    helper = (ROOT / "api.py").read_text().split("def _hyc_sonnet_live_cards_html")[1].split("def ")[0]
    assert "midmar-leaderboard" not in helper
    assert 'data-venue-club="hyc"' in helper
    assert 'id="hyc-club-cam"' in helper
    assert "club-cam-sa-toggle" in helper
    assert "Show live cam to public" in helper


def test_live_media_uses_club_cam_on_sonnet_nats():
    src = (ROOT / "js/midmar-live-media.js").read_text()
    assert "function isSonnetNats()" in src
    assert "function isHycVenue()" in src
    assert RID in src
    assert "if (isHycVenue())" in src
    assert 'host.setAttribute("data-venue-club", "hyc")' in src
    assert "if (!isHycVenue())" in src
    assert "if (!isHycVenue()) loadScript(\"/js/midmar-media-rotate.js?v=mmrot4\")" in src
    assert "if (!isSonnetNats() && !isMirrorNats()) loadScript(\"/js/midmar-leaderboard.js" in src
    assert "var sa = isHycVenue() || isMirrorNats() ? null : makeSaCard();" in src
    assert "function isMirrorNats()" in src
    assert "2026-12-13-ldyc-mirror-nationals" in src


def test_leaderboard_stays_off_until_server_injects_card():
    src = (ROOT / "js/midmar-leaderboard.js").read_text()
    assert "if (rid === '2026-12-30-hyc-sonnet-nationals') return !!document.getElementById(CARD_ID);" in src
    assert "function setBoardVisible(host, on)" in src
    assert "#midmar-lb-host[hidden],.midmar-lb[hidden]{display:none!important}" in src


def test_club_live_media_sa_toggle_applies_on_event_host():
    src = (ROOT / "js/club-live-media.js").read_text()
    assert ".regatta-page .midmar-live-media[data-venue-club]" in src
    assert "Show live cam to public" in src
    assert "/api/super-admin/club-cam/hyc" in src
    assert "function isSaDom()" in src
    assert "admin-v10-second-header" in src
    assert "body.classList.contains('super-admin')" in src
    assert "if (isSaDom()) return true;" in src
    assert "if (club.livePass && isSaDom()) applyCamPublic" in src
    assert "if (wx.nextSibling !== cam) host.insertBefore(cam, wx.nextSibling);" in src
