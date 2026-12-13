import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARSE = ROOT / "sailingsa/deploy/parse_2026-12-13-ldyc-mirror-nationals.json"
LOADER = ROOT / "sailingsa/deploy/create_2026_12_13_ldyc_mirror_nationals.py"
RID = "2026-12-13-ldyc-mirror-nationals"


def test_parse_is_provisional_not_final():
    data = json.loads(PARSE.read_text())
    fleet = data["fleet"]
    assert fleet["result_status"] == "Provisional"
    assert fleet["as_at_time"] == "2026-12-13 17:14:00+02"
    assert fleet["sailed"] == 3
    assert fleet["discards"] == 0
    assert fleet["entries"] == 26
    assert fleet["penalty_points"] == 27.0
    assert "H/C unused" in fleet["scoring_note"] or "ignore H/C" in fleet["scoring_note"]


def test_parse_rows_match_windsail_sid_572():
    data = json.loads(PARSE.read_text())
    rows = data["rows"]
    assert len(rows) == 26
    assert [r["rank"] for r in rows] == list(range(1, 27))
    lead = rows[0]
    assert lead["sail"] == "70846"
    assert lead["helm"] == "Grant Ekermans"
    assert lead["helm_id"] == 324
    assert lead["crew"] is None
    assert lead["nett"] == 4.0
    assert lead["scores"] == {"R1": "2.0", "R2": "1.0", "R3": "1.0"}
    second = rows[1]
    assert second["helm"] == "Mark Hawksworth"
    assert second["crew"] == "Mika Malan"
    assert second["nett"] == 7.0
    flack = next(r for r in rows if r["sail"] == "69522")
    assert flack["rank"] == 4
    assert flack["scores"]["R1"] == "1.0"
    assert data["checksums"]["netts"]["70846"] == 4.0
    assert data["checksums"]["netts"]["70825"] == 81.0
    for r in rows:
        assert abs(float(data["checksums"]["netts"][r["sail"]]) - r["nett"]) < 0.01
        assert "handicap" not in r


def test_loader_keeps_provisional_and_existing_parent():
    src = LOADER.read_text()
    assert RID in src
    assert 'result_status' in src
    assert '"Provisional"' in src or "'Provisional'" in src
    assert "windsail_sid_572" in src
    assert "Does not rewrite origin" in src
    assert "CREATE TABLE" not in src
