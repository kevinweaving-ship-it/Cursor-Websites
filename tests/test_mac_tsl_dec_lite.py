from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
RID = "2026-12-06-mac-tsl"
LIVE = "2026-10-17-mac-tsl-wc-team-sailing"
PARSE = ROOT / "sailingsa/deploy/parse_2026-12-06-mac-tsl.json"
INGEST = ROOT / "sailingsa/deploy/create_2026_12_06_mac_tsl.py"


def test_mac_tsl_lite_parse_from_scoresheet():
    data = json.loads(PARSE.read_text())
    assert data["fleet"]["sailed"] == 6
    assert data["fleet"]["entries"] == 4
    assert data["fleet"]["race_column_labels"] is None
    assert data["fleet"]["scoring_system"] == "Team Racing"
    boats = [r["boat"] for r in data["rows"]]
    assert boats == ["USYC", "MAC A", "MAC B", "UCT"]
    clubs = [r["club"] for r in data["rows"]]
    assert clubs == ["USYC", "MAC", "MAC", "UCT"]
    wins = {r["boat"]: r["wins"] for r in data["rows"]}
    assert wins == {"USYC": 3, "MAC A": 2, "MAC B": 1, "UCT": 0}
    scores = {r["boat"]: r["race_scores"] for r in data["rows"]}
    assert scores["USYC"] == {"R2": "W", "R3": "W", "R6": "W"}
    assert scores["MAC A"] == {"R1": "W", "R3": "L", "R5": "W"}
    assert scores["MAC B"] == {"R1": "L", "R4": "W", "R6": "L"}
    assert scores["UCT"] == {"R2": "L", "R4": "L", "R5": "L"}
    assert [r["n"] for r in data["races"]] == [1, 2, 3, 4, 5, 6]
    assert data["races"][0]["winner"] == "MAC A"
    assert data["races"][2]["winner"] == "USYC"
    src = INGEST.read_text()
    assert f'RID = "{RID}"' in src
    assert "mac-tsl-live-cards" not in src
    assert "mac-tsl-admin" not in src
    assert "TSL-Team-Sailing.png" in src
    assert "TSL_CLASS_ID = 148" in src
    assert "origin" in src and '"club"' in src.replace(" ", "")
    assert "def _row_race_scores" in src
    assert "json.dumps(scores)" in src
    assert "json.dumps([])" not in src


def test_mac_tsl_lite_reuses_team_column_not_live_page():
    for rel in ("api.py", "api/api.py"):
        src = (ROOT / rel).read_text()
        assert 'MAC_TSL_LITE_RID = "2026-12-06-mac-tsl"' in src
        assert "def _regatta_is_tsl_team_sheet" in src
        assert '_boat_lab = "Team" if _regatta_is_tsl_team_sheet(_rid_ft)' in src
        assert "if _regatta_is_tsl_team_sheet(_rid_ft):" in src
        assert f'if rid == "{LIVE}":  # TSL_LIVE_PAGE_PDF_v1' in src
        assert f'is_mac_tsl = str(regatta_id) == "{LIVE}"' in src
        assert "mac-tsl-live-cards.js" in src
        assert src.count("mac-tsl-live-cards.js") == 1
        assert 'elif str(regatta_id) == "2026-12-06-mac-tsl":' in src
        assert "mac-tsl-20261206-live.js" in src
        assert src.count("mac-tsl-20261206-live.js") == 1
        lite_media = src.split('elif str(regatta_id) == "2026-12-06-mac-tsl":')[1].split("elif str(regatta_id)")[0]
        assert "mac-tsl-live-cards.js" not in lite_media
        assert "mac-tsl-admin.js" not in lite_media
        live_block = src.split("is_mac_tsl = str(regatta_id) == ")[1].split("mac_tsl_page_attrs")[0]
        assert RID not in live_block
        assert '("mac tsl", "/artwork/Event Logo/TSL-Team-Sailing.png"' in src
        assert '("2026 12 06 mac tsl", "/artwork/Event Logo/TSL-Team-Sailing.png"' in src
        assert "if _regatta_is_tsl_team_sheet(_rid_ft) and key in (\"sail_no\", \"helm\", \"crew\", \"class\"):" in src
        assert "if _fleet_has_race_scores or _tsl_standings:" in src
        assert "code and label.upper().startswith(code.upper())" in src
        assert "{m.group(1)}{img}{m.group(2)}{m.group(3)}" in src
        assert 'linked.replace(' in src
        assert "and not _regatta_is_tsl_team_sheet(regatta_id)" in src
        assert src.count("and not _regatta_is_tsl_team_sheet(regatta_id)") >= 1
        assert "def _regatta_skips_club_score_edit" in src
        assert 'DASSEN_ISLAND_RID = "2026-11-28-sssa-dassen-island-race"' in src
        assert 'HYC_DEC_CLUB_RID = "2026-12-05-hyc-club-racing"' in src
        assert "and not _regatta_skips_club_score_edit(regatta_id)" in src
        assert "landing-score-v4" in src


def test_club_score_edit_skips_dassen_and_public_rplus():
    for rel in ("js/club-score-edit.js", "sailingsa/frontend/js/club-score-edit.js"):
        src = (ROOT / rel).read_text()
        assert "/regatta/2026-11-28-sssa-dassen-island-race" in src
        assert "/regatta/2026-12-05-hyc-club-racing" in src
        assert "if (!saEditOn()) return;" in src
        assert "function removeRaceSteppers()" in src
        assert ".regatta-page:has(#regattaSaEditToggle:not(:checked)) .club-race-step{display:none!important}" in src


def test_roundup_mac_tsl_uses_clickable_club_codes():
    html = (ROOT / "sailing-roundup/issues/2026-12-07/index.html").read_text()
    assert 'href="/club/usyc">USYC</a>' in html
    assert 'href="/club/mac">MAC A</a>' in html
    assert 'href="/club/uct">UCT</a>' in html
    assert "<td>SU</td>" not in html
    assert "Stellenbosch (SU)" not in html
    data = json.loads((ROOT / "sailing-roundup/issues/2026-12-07/issue.json").read_text())
    mac = next(a for a in data["articles"] if a.get("id") == "2026-12-06-mac-tsl")
    assert "USYC take" in mac["headline"]
    assert "SU take" not in mac["headline"]
    assert "SU take" not in html


def test_mac_tsl_dec_live_js_is_compact_media_slot():
    for rel in ("js/mac-tsl-20261206-live.js", "sailingsa/frontend/js/mac-tsl-20261206-live.js"):
        src = (ROOT / rel).read_text()
        assert 'var RID = "2026-12-06-mac-tsl";' in src
        assert "mac-tsl-live-cards" not in src
        assert "mac-tsl-admin" not in src
        assert "TSL-Team-Sailing.png" in src
        assert "data-mm-poll" in src
        assert "/js/mm-lipton-reels-card.js" in src


def test_club_score_edit_skips_tsl_and_keeps_official_standings():
    js = (ROOT / "js/club-score-edit.js").read_text()
    front = (ROOT / "sailingsa/frontend/js/club-score-edit.js").read_text()
    for src in (js, front):
        assert "/regatta/2026-12-06-mac-tsl" in src
        assert "fleetHasStandings" in src
        assert "Server A8 / Team Racing wins" in src


def test_whatsapp_ingest_binds_dec_tsl():
    ingest = (ROOT / "sailingsa/deploy/whatsapp/event_whatsapp_ingest.py").read_text()
    look = (ROOT / "sailingsa/deploy/whatsapp/look_mac_media_whatsapp.py").read_text()
    assert 'MAC_WA_RID = "2026-12-06-mac-tsl"' in ingest
    assert "2026-12-06-mac-tsl" in ingest
    assert 'RID = "2026-12-06-mac-tsl"' in look
    assert "2026-10-17-mac-tsl-wc-team-sailing" in ingest
