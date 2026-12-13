import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARSE = ROOT / "sailingsa/deploy/parse_2026-12-13-ldyc-mirror-nationals.json"
LOADER = ROOT / "sailingsa/deploy/create_2026_12_13_ldyc_mirror_nationals.py"
RID = "2026-12-13-ldyc-mirror-nationals"


def _loader():
    spec = importlib.util.spec_from_file_location("mirror_nats_loader", LOADER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_parse_is_provisional_not_final():
    data = json.loads(PARSE.read_text())
    fleet = data["fleet"]
    assert fleet["result_status"] == "Provisional - Day 1 of 3"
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
    assert "Provisional - Day 1 of 3" in src
    assert "windsail_sid_572" in src
    assert "Does not rewrite origin" in src
    assert "CREATE TABLE" not in src
    assert "rematch_rows" in src
    assert "sail number alone" in src
    assert "claimed club" in src
    assert "fleet.get(\"sailed\")" in src or "fleet.get('sailed')" in src


def test_parse_known_sas_rematch_ids():
    data = json.loads(PARSE.read_text())
    by_sail = {r["sail"]: r for r in data["rows"]}
    assert by_sail["70822"]["crew_id"] == 29358
    assert by_sail["70843"]["crew_id"] == 29943
    assert by_sail["54843"]["crew_id"] == 29859
    assert by_sail["7084"]["helm_id"] == 28173
    assert by_sail["69488"]["helm_id"] == 12512
    assert by_sail["69488"]["crew_id"] == 28508
    assert by_sail["69640"]["crew_id"] is None
    assert by_sail["54901"]["helm_id"] == 2337
    assert not by_sail["70412"]["helm"]
    assert not by_sail["70412"]["helm_id"]


def test_rematch_known_and_amended_names():
    mod = _loader()
    sas = [
        {"sa_sailing_id": 29358, "full_name": "Smith, Cody", "first_name": "Cody", "last_name": "Smith"},
        {"sa_sailing_id": 29943, "full_name": "Abrahams, Ameera", "first_name": "Ameera", "last_name": "Abrahams"},
        {"sa_sailing_id": 29859, "full_name": "Jones, Zaydee", "first_name": "Zaydee", "last_name": "Jones"},
        {"sa_sailing_id": 12512, "full_name": "Athenkosi Mahluma", "first_name": "Athenkosi", "last_name": "Mahluma"},
        {"sa_sailing_id": 28173, "full_name": "Luke Groenrwaldt", "first_name": "Luke", "last_name": "Groenrwaldt"},
        {"sa_sailing_id": 28508, "full_name": "Cassidy Comberg", "first_name": "Cassidy", "last_name": "Comberg"},
        {"sa_sailing_id": 28121, "full_name": "Jaden Arendse", "first_name": "Jaden", "last_name": "Arendse"},
        {"sa_sailing_id": 28864, "full_name": "Fuzz Goble", "first_name": "Fuzz", "last_name": "Goble"},
        {"sa_sailing_id": 29946, "full_name": "geldenhuys, zoe", "first_name": "zoe", "last_name": "geldenhuys"},
        {"sa_sailing_id": 2337, "full_name": "Barry Hundley", "first_name": "Barry", "second_name": "Yestin", "last_name": "Hundley"},
        {"sa_sailing_id": 29198, "full_name": "Barry Hundley", "first_name": "Barry", "last_name": "Hundley"},
        {"sa_sailing_id": 16875, "full_name": "Eleanor Hundley", "first_name": "Eleanor", "last_name": "Hundley"},
        {"sa_sailing_id": 23604, "full_name": "Luke Liebrecht", "first_name": "Luke", "last_name": "Liebrecht"},
        {"sa_sailing_id": 19639, "full_name": "Cassidy Adams", "first_name": "Cassidy", "last_name": "Adams"},
        {"sa_sailing_id": 10166, "full_name": "Fatier Yon", "first_name": "Fatier", "last_name": "Yon"},
    ]
    mirror = [
        {"sas": 28508, "name": "Cassidy Comberg", "club": "IZI"},
        {"sas": 19639, "name": "Cassidy Adams", "club": "SBYC"},
        {"sas": 12512, "name": "Athenkosi Mahluma", "club": "IZI"},
        {"sas": 28173, "name": "Luke Groenrwaldt", "club": "IZI"},
        {"sas": 23604, "name": "Luke Liebrecht", "club": "TSC"},
        {"sas": 10166, "name": "Fatier Yon", "club": "IZI"},
    ]
    matcher = mod.SasMatcher(sas, mirror)

    rows = [
        {"helm_name": "Luke Groenewaldt", "helm_id": None, "crew_name": "Jayden Arendse", "crew_id": None, "club": "IZI"},
        {"helm_name": "Athenkosi Mahlumba", "helm_id": None, "crew_name": "Cassidy Cornberg", "crew_id": None, "club": "IZI"},
        {"helm_name": "Kimberly Dube", "helm_id": 29361, "crew_name": "Cody Smith", "crew_id": None, "club": "IZI"},
        {"helm_name": "Bradwin Fritz", "helm_id": 28120, "crew_name": "Ameerah Abrahams", "crew_id": None, "club": "IZI"},
        {"helm_name": "Zubair Davids", "helm_id": 10167, "crew_name": "Zydee Jones", "crew_id": None, "club": "IZI"},
        {"helm_name": "Duncan Hawksworth", "helm_id": 1186, "crew_name": "Zoë Goble", "crew_id": None, "club": "HMYC"},
        {"helm_name": "Yestin Hundley", "helm_id": None, "crew_name": "Eleanor Hundley", "crew_id": 16875, "club": "ESC"},
        {"helm_name": "", "helm_id": None, "crew_name": "", "crew_id": None, "club": "", "sail_number": "70412"},
        # Tomorrow: blank boat gets a name; spelling correction on Ameera
        {"helm_name": "Fatier Yon", "helm_id": None, "crew_name": "Ameera Abrahams", "crew_id": None, "club": "IZI"},
    ]
    mod.rematch_rows(rows, matcher)
    assert rows[0]["helm_id"] == 28173
    assert rows[0]["crew_id"] == 28121
    assert rows[1]["helm_id"] == 12512
    assert rows[1]["crew_id"] == 28508
    assert rows[1]["crew_name"] == "Cassidy Comberg"
    assert rows[2]["crew_id"] == 29358
    assert rows[3]["crew_id"] == 29943
    assert rows[3]["crew_name"] == "Ameera Abrahams"
    assert rows[4]["crew_id"] == 29859
    assert rows[4]["crew_name"] == "Zaydee Jones"
    assert rows[5]["crew_id"] is None
    assert rows[6]["helm_id"] == 2337
    assert rows[6]["helm_name"] == "Yestin Hundley"
    assert rows[7]["helm_id"] is None
    assert rows[8]["helm_id"] == 10166
    assert rows[8]["crew_id"] == 29943


def test_rematch_claimed_club_similar_name():
    """Ambiguous similar names: claimed club is the extra check."""
    mod = _loader()
    sas = [
        {
            "sa_sailing_id": 111,
            "full_name": "Alex Petersen",
            "first_name": "Alex",
            "last_name": "Petersen",
            "club_1": "IZI",
        },
        {
            "sa_sailing_id": 222,
            "full_name": "Alex Peterson",
            "first_name": "Alex",
            "last_name": "Peterson",
            "club_1": "HMYC",
        },
        {
            "sa_sailing_id": 28864,
            "full_name": "Fuzz Goble",
            "first_name": "Fuzz",
            "last_name": "Goble",
            "club_1": "HMYC",
        },
    ]
    matcher = mod.SasMatcher(sas, [])
    assert matcher.resolve("Alex Petersn", "IZI") == 111
    assert matcher.resolve("Alex Petersn", "HMYC") == 222
    assert matcher.resolve("Alex Petersn", "") is None
    assert matcher.resolve("Zoë Goble", "HMYC") is None


def test_rematch_second_name_used_as_sheet_first():
    """Registry first+second (Barry Yestin) must match sheet first Yestin."""
    mod = _loader()
    sas = [
        {
            "sa_sailing_id": 2337,
            "full_name": "Barry Hundley",
            "first_name": "Barry",
            "second_name": "Yestin",
            "last_name": "Hundley",
            "club_1": "EDYC",
        },
        {
            "sa_sailing_id": 29198,
            "full_name": "Barry Hundley",
            "first_name": "Barry",
            "last_name": "Hundley",
        },
        {
            "sa_sailing_id": 444,
            "full_name": "Peter Smith",
            "first_name": "Peter",
            "second_name": "James",
            "last_name": "Smith",
        },
    ]
    matcher = mod.SasMatcher(sas, [])
    assert matcher.resolve("Yestin Hundley", "ESC") == 2337
    assert matcher.resolve("Yestin Hindley", "") == 2337
    assert matcher.resolve("Yestin Hudley", "") == 2337
    assert matcher.resolve("Barry Hundley", "ESC") == 2337
    assert matcher.resolve("James Smith", "") == 444


def test_duplicate_barry_hundley_prefers_real_sas_2337():
    """Scrape duplicate 29198 must not win the exact 'Barry Hundley' key."""
    mod = _loader()
    sas = [
        {
            "sa_sailing_id": 29198,
            "full_name": "Barry Hundley",
            "first_name": "Barry",
            "last_name": "Hundley",
        },
        {
            "sa_sailing_id": 2337,
            "full_name": "Barry Hundley",
            "first_name": "Barry",
            "second_name": "Yestin",
            "last_name": "Hundley",
            "club_1": "EDYC",
        },
    ]
    matcher = mod.SasMatcher(sas, [])
    assert matcher.resolve("Barry Hundley", "") == 2337
    assert matcher.resolve("Yestin Hundley", "") == 2337
