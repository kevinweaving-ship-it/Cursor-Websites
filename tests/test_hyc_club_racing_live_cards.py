from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RID = "2026-12-05-hyc-club-racing"


def _club_racing_block():
    src = (ROOT / "api.py").read_text()
    start = src.index(f'elif str(regatta_id) == "{RID}":')
    end = src.index("elif ", start + 1)
    return src[start:end]


def test_api_injects_hyc_club_racing_std_cards():
    src = (ROOT / "api.py").read_text()
    block = _club_racing_block()
    assert f'elif str(regatta_id) == "{RID}":' in src
    assert "midmar-live-media.js?v=hycclub7" in block
    assert "midmar-leaderboard.js?v=hycclub5" in block
    assert "club-live-media.js?v=wxlive7" in block
    assert "live-cam-sources.js?v=clubwx23" in block
    assert "midmar-media-rotate.js" not in block
    assert "club-score-edit.js" not in block


def test_api_skips_live_score_edit_for_club_racing():
    src = (ROOT / "api.py").read_text()
    assert 'and str(regatta_id) != "2026-12-05-hyc-club-racing"' in src


def test_live_media_treats_club_racing_as_hyc_venue():
    src = (ROOT / "js/midmar-live-media.js").read_text()
    assert "function isHycClubRacing()" in src
    assert "function isHycVenue()" in src
    assert RID in src
    assert 'host.setAttribute("data-venue-club", "hyc")' in src
    assert "if (!isHycClubRacing())" in src
    assert "/artwork/Event%20Logo/HYC-Club-Racing.png" in src
    assert "pws-iovers2" in src


def test_live_media_skips_invented_add_clip_form():
    src = (ROOT / "js/midmar-live-media.js").read_text()
    assert "var sa = isHycClubRacing() ? null : makeSaCard();" in src
    assert "if (sa) mountSa(host, sa);" in src
    assert "leftoverSa" in src
    assert "if (!isHycClubRacing()) loadScript(\"/js/midmar-media-rotate.js?v=mmrot4\")" in src


def test_leaderboard_omits_day_on_fleet_cards():
    src = (ROOT / "js/midmar-leaderboard.js").read_text()
    assert RID in src
    assert "if (day >= 1 && !isHycClubRacing())" in src
    assert "isHycClubRacing() ? 0 : eventDay(fleet.rows)" in src


def test_leaderboard_keeps_all_club_racing_fleets():
    src = (ROOT / "js/midmar-leaderboard.js").read_text()
    assert "HYC_CLUB_FLEET_ORDER" in src
    assert "HYC_CLUB_FLEET_TITLES" in src
    assert "optimist: 'Optimist'" in src
    assert "var groups = isHycClubRacing()" in src
    for slug in ("carioca", "optimist", "ilca-club-champs", "sonnet", "hobie", "lt-windsurfer", "dabchick"):
        assert slug in src


def test_club_live_media_attaches_hyc_cam_to_event_host():
    src = (ROOT / "js/club-live-media.js").read_text()
    assert ".regatta-page .midmar-live-media[data-venue-club]" in src
    assert "data-club-cam-sa" in src
    assert "Show live cam to public" in src
    assert "/api/super-admin/club-cam/hyc" in src
    assert ".club-page .club-live-media.club-live-media--cam-off:not(.club-live-media--sa) .mm-lipton-reels," in src


def test_synergy_first_media_photo_is_staged():
    photo = ROOT / "sailingsa/deploy/media/2026-12-05-hyc-club-racing-synergy.jpg"
    assert photo.is_file()
    assert photo.stat().st_size > 50000
    assert photo.read_bytes()[:3] == b"\xff\xd8\xff"
    reels = (ROOT / "js/mm-lipton-reels-card.js").read_text()
    assert "return !!(isMidmar() && v && (v.id === 'midmar-cup-1' || v.pinned === true));" in reels
    assert "if (isHycClubRacing()) {" in reels
    mm = (ROOT / "js/midmar-live-media.js").read_text()
    assert "mm-lipton-reels-card.js?v=sonnet5" in mm
    assert 'data-regatta-id="2026-12-05-hyc-club-racing"] .mm-lipton-reels-thumb img' in mm
    assert "object-fit:contain!important" in mm
    reels2 = (ROOT / "js/mm-lipton-reels-card.js").read_text()
    assert "isMidmar() || isHycClubRacing() ? midmarThumbAspect(v)" in reels2


def test_public_view_hides_race_steppers():
    src = (ROOT / "js/club-score-edit.js").read_text()
    assert ".regatta-page:not(.regatta-page--super-admin-edit) .club-race-step{display:none!important}" in src


def test_landing_does_not_clone_list_cards_into_upcoming():
    src = (ROOT / "js/extracted/index-script-b6cfa28521.js").read_text()
    assert "_saCopyListCardOntoLanding" not in src
    fn = src.split("function _saMirrorLandingCards")[1].split("function renderRegattasTable")[0]
    assert "cloneNode" not in fn
    assert "replaceChild" not in fn
    assert "insertBefore" not in fn
    assert "data-sa-live-clone" in fn
    assert "temp-landing-hero-image" in fn
    boot = src.split("function _saBootLandingLiveCards")[1].split("Show Sailor Stats Modal")[0]
    assert "getRegattas" not in boot
    assert "ssa-landing-live-src" not in boot
    assert "renderRegattasTable" not in boot
    html = (ROOT / "sailingsa/frontend/index.html").read_text()
    assert "index-script-b6cfa28521.js?v=c31lock20261216c" in html
    assert "landing-card-lock.js?v=c31lock20261216c" in html
    fit = html.split('id="landing-card-fit">')[1].split("</style>")[0]
    assert "grid-template-columns:minmax(0,82px) minmax(0,1fr)" in fit
    assert "max-height:58px" in fit
    lock = (ROOT / "js/landing-card-lock.js").read_text()
    assert "78" in lock and "__ssaLandingCardLock" in lock
    assert "cloneNode" not in lock
    assert "inner.appendChild(card)" in lock


def test_barry_jones_matched_by_yob():
    import json
    data = json.loads((ROOT / "sailingsa/deploy/parse_2026-12-05-hyc-club-racing-carioca.json").read_text())
    synergy = next(r for r in data["rows"] if r["sail"] == "14")
    assert synergy["helm"] == "Barry Jones"
    assert synergy["helm_id"] == 5119


def test_jacques_franck_matched_sas_id():
    import json
    data = json.loads((ROOT / "sailingsa/deploy/parse_2026-12-05-hyc-club-racing-carioca.json").read_text())
    mardi = next(r for r in data["rows"] if r["sail"] == "9")
    assert mardi["helm"] == "Jacques Franck"
    assert mardi["helm_id"] == 10397
    assert mardi["boat"] == "Mardi Gras"


def test_carioca_races_4_5_6_low_point():
    import json
    data = json.loads((ROOT / "sailingsa/deploy/parse_2026-12-05-hyc-club-racing-carioca.json").read_text())
    assert data["fleet"]["sailed"] == 6
    assert data["fleet"]["discards"] == 1
    assert data["fleet"]["to_count"] == 5
    assert data["races_added"]["R4"]["order"] == ["4", "10", "1", "17", "14", "9"]
    assert data["races_added"]["R5"]["order"] == ["4", "17", "14", "10", "1", "9"]
    assert data["races_added"]["R6"]["order"] == ["1", "10", "4", "17", "14", "9"]
    by_sail = {r["sail"]: r for r in data["rows"]}
    assert [r["sail"] for r in data["rows"]] == ["4", "10", "1", "14", "17", "9"]
    assert by_sail["4"]["total"] == 14.0 and by_sail["4"]["nett"] == 7.0
    assert by_sail["10"]["total"] == 19.0 and by_sail["10"]["nett"] == 14.0
    assert by_sail["1"]["total"] == 20.0 and by_sail["1"]["nett"] == 15.0
    assert by_sail["14"]["total"] == 21.0 and by_sail["14"]["nett"] == 16.0
    assert by_sail["17"]["total"] == 21.0 and by_sail["17"]["nett"] == 16.0
    assert by_sail["9"]["total"] == 36.0 and by_sail["9"]["nett"] == 30.0
    assert by_sail["14"]["scores"]["R2"] == "1.0"
    assert by_sail["4"]["scores"]["R2"] == "(7.0 OCS)"
    assert by_sail["10"]["scores"]["R3"] == "(5.0)"
    assert sum(1 for v in by_sail["4"]["scores"].values() if str(v).startswith("(")) == 1
    src = (ROOT / "sailingsa/deploy/create_2026_12_05_hyc_club_racing.py").read_text()
    assert '"races_sailed": 6' in src
    assert "def update_carioca_only" in src
    assert "--carioca-only" in src
    assert "def replace_named_fleets" in src
    assert '"class_id": 62' in src
    assert "block_fleet_label" in src


def test_ilca_club_champs_parse():
    import json
    data = json.loads((ROOT / "sailingsa/deploy/parse_2026-12-05-hyc-club-racing-ilca.json").read_text())
    assert data["fleet"]["sailed"] == 6
    assert data["fleet"]["entries"] == 10
    assert data["fleet"]["discards"] == 1
    assert data["fleet"]["rating_system"] == "PY"
    assert data["py"]["ILCA 6"] == 1136 and data["py"]["ILCA 7"] == 1095
    assert data["py"]["ILCA 4 / 4.7"] == 1195
    by_sail = {r["sail"]: r for r in data["rows"]}
    assert [r["sail"] for r in data["rows"]] == ["25", "188083", "191080", "188049", "160028", "160042", "142919", "191053", "6916", "191120"]
    assert by_sail["25"]["helm"] == "Sean Kavanagh" and by_sail["25"]["helm_id"] == 6804
    assert by_sail["25"]["nett"] == 5.0 and by_sail["25"]["scores"]["R5"] == "(3.0)"
    assert by_sail["25"]["class_id"] == 45 and by_sail["25"]["handicap"] == "1136"
    assert by_sail["191080"]["helm"] == "Alistair Keytel" and by_sail["191080"]["nett"] == 15.0
    assert by_sail["191080"]["class_id"] == 46 and by_sail["191080"]["handicap"] == "1095"
    assert by_sail["188083"]["nett"] == 13.0 and by_sail["188083"]["scores"]["R2"] == "(6.0)"
    assert by_sail["160028"]["class_id"] == 45
    assert by_sail["191120"]["scores"]["R1"] == "11.0 OCS"
    assert by_sail["6916"]["helm"] == "Harold Schultz" and by_sail["6916"]["class_id"] == 8
    assert by_sail["6916"]["class_name"] == "ILCA 4" and by_sail["6916"]["handicap"] == "1195"
    assert by_sail["6916"]["nett"] == 35.0 and by_sail["6916"]["scores"]["R2"] == "5.0"
    assert by_sail["6916"]["scores"]["R3"] == "(11.0 OCS)"
    assert {r["class_id"] for r in data["rows"]} == {8, 45, 46}
    src = (ROOT / "sailingsa/deploy/create_2026_12_05_hyc_club_racing.py").read_text()
    assert '"rating_system": "PY"' in src
    assert "r.get(\"class_id\")" in src
    assert "ILCA-Class-Logo.png" in src
    api_src = (ROOT / "api.py").read_text()
    assert 'GENERIC_ILCA_FLEET_LOGO = "/artwork/Class Logo/ILCA-Class-Logo.png"' in api_src
    assert "def _is_mixed_ilca_fleet" in api_src
    assert "if _is_mixed_ilca_fleet(fleet):" in api_src
    assert '_title_cn = "ILCA"' in api_src
    assert "if (not _regatta_is_lipton_challenge(_rid_ft)) and not standalone_class_page:" not in api_src
    assert "Child fleet shells use the same marks as the parent sheet." in api_src


def test_optimist_parse():
    import json
    data = json.loads((ROOT / "sailingsa/deploy/parse_2026-12-05-hyc-club-racing-optimist.json").read_text())
    assert data["fleet"]["sailed"] == 6
    assert data["fleet"]["entries"] == 9
    assert data["fleet"]["discards"] == 1
    by_sail = {r["sail"]: r for r in data["rows"]}
    assert by_sail["1431"]["helm"] == "Ben Madel" and by_sail["1431"]["nett"] == 6.0
    assert by_sail["1445"]["helm_id"] == 25653
    assert by_sail["5"]["helm"] == "Eric Haering" and by_sail["5"]["nett"] == 21.0
    assert by_sail["1425"]["helm"] == "Tim Weaving" and by_sail["1425"]["helm_id"] == 21172
    assert by_sail["1368"]["helm"] == "Benjamin Hudson" and by_sail["1368"]["helm_id"] == 22171


def test_sonnet_hobie_dabchick_sails_not_times():
    import json
    sonnet = json.loads((ROOT / "sailingsa/deploy/parse_2026-12-05-hyc-club-racing-sonnet.json").read_text())
    hobie = json.loads((ROOT / "sailingsa/deploy/parse_2026-12-05-hyc-club-racing-hobie.json").read_text())
    dab = json.loads((ROOT / "sailingsa/deploy/parse_2026-12-05-hyc-club-racing-dabchick.json").read_text())
    assert [r["sail"] for r in sonnet["rows"]] == ["580", "587", "589", "553"]
    assert sonnet["rows"][0]["helm_id"] == 3484 and sonnet["rows"][0]["nett"] == 3.0
    assert sonnet["rows"][2]["helm"] == "Gordon Guthrie"
    assert [r["sail"] for r in hobie["rows"]] == ["108604", "75148", "75831", "90050"]
    assert hobie["rows"][0]["helm_id"] == 25451 and hobie["rows"][0]["nett"] == 4.0
    assert dab["rows"][0]["sail"] == "3432" and dab["rows"][0]["helm_id"] == 24649
    src = (ROOT / "js/midmar-leaderboard.js").read_text()
    assert "hobie: 'Hobie 16'" in src
    ingest = (ROOT / "sailingsa/deploy/create_2026_12_05_hyc_club_racing.py").read_text()
    assert "Hobie-16-Class-Logo.png" in ingest
    assert "Windsurfer-LT-Class-Logo.png" in ingest
    assert "json_paths = upsert_header_json()" in ingest
    lt = json.loads((ROOT / "sailingsa/deploy/parse_2026-12-05-hyc-club-racing-lt-windsurfer.json").read_text())
    assert lt["rows"][0]["helm"] == "Birgitta Weaving" and lt["rows"][0]["helm_id"] == 27159
    assert lt["rows"][0]["nett"] == 3.0 and lt["fleet"]["sailed"] == 3
