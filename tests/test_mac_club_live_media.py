from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_club_page_loads_mac_live_media_cache_bust():
    src = (ROOT / "api.py").read_text()
    assert 'club-live-media.js?v=macwx1' in src
    assert "weatherWidget" not in (ROOT / "js/club-live-media.js").read_text()


def test_club_live_media_has_mac_compact_cards():
    src = (ROOT / "js/club-live-media.js").read_text()
    assert "mac: {" in src
    assert "weatherStation: 'w2s-mac-3'" in src
    assert "hlsPlay: MAC_HLS_PLAY" in src
    assert "makeMacCam" in src
    assert "SSAMacClubCam" in src
    assert "club-mac-weather" not in src
    assert "height:680px" not in src
    assert "Watch the MAC live camera" not in src
    assert "cape-town.at/cam/rietvlei/index.m3u8" not in src


def test_slot_card_uses_mac_wind2speed():
    src = (ROOT / "js/regatta-slot-card.js").read_text()
    assert 'var MAC_WX = "/api/wind2speed/mac"' in src
    assert 'if (slug === "w2s-mac-3")' in src
    assert "function macToReading" in src


def test_mac_club_cam_plays_proxy_only():
    src = (ROOT / "js/mac-club-cam.js").read_text()
    assert "var PLAY = '/api/club-cam/mac/live'" in src
    assert "https://cape-town.at" not in src
    assert "SSAMacClubCam" in src


def test_api_proxies_mac_hls():
    src = (ROOT / "api.py").read_text()
    assert '@app.get("/api/club-cam/mac")' in src
    assert '@app.get("/api/club-cam/mac/live")' in src
    assert '@app.get("/api/club-cam/mac/seg")' in src
    assert '_MAC_CAM_MASTER = "https://cape-town.at/cam/rietvlei/index.m3u8"' in src
    assert "def _mac_cam_allowed" in src
    assert "def _mac_rewrite_playlist" in src


def test_mac_cam_allowlist_rejects_other_hosts():
    src = (ROOT / "api.py").read_text()
    assert 'host != "cape-town.at"' in src
    assert 'path.startswith("/cam/rietvlei/")' in src
    assert '".." in path' in src
    assert "if not _mac_cam_allowed(dest)" in src
