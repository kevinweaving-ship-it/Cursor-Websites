import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARSE = ROOT / "sailingsa/deploy/parse_2026-12-30-hyc-sonnet-nationals.json"
SCRIPT = ROOT / "sailingsa/deploy/create_2026_12_30_hyc_sonnet_nationals.py"
PII_RE = re.compile(
    r"(?i)(@[a-z0-9.-]+\.[a-z]{2,}|gmail\.com|hotmail\.com|posteo\.net|\+27\d{8,}|cellphone)"
)


def _parse():
    return json.loads(PARSE.read_text(encoding="utf-8"))


def test_seventeen_pre_event_rows():
    data = _parse()
    rows = data["rows"]
    assert len(rows) == 17
    assert data["fleet"]["entries"] == 17
    assert data["fleet"]["sailed"] == 0
    assert data["fleet"]["result_status"] == "Provisional"


def test_no_contact_pii_in_parse_or_script():
    blob = PARSE.read_text(encoding="utf-8") + "\n" + SCRIPT.read_text(encoding="utf-8")
    assert not PII_RE.search(blob)


def test_every_helm_has_sas_id_and_ids_are_unique():
    ids = [int(r["helm_id"]) for r in _parse()["rows"]]
    assert all(ids)
    assert len(ids) == len(set(ids))


def test_sail_585_is_flagged_duplicate():
    rows = _parse()["rows"]
    two = [r for r in rows if str(r.get("sail")) == "585"]
    assert {r["helm"] for r in two} == {"Timothy Weaving", "Sean Kavanagh"}
    notes = " ".join(_parse()["notes"])
    assert "585" in notes


def test_known_sas_aliases_are_documented():
    rows = {r["helm"]: r for r in _parse()["rows"]}
    by_crew = {r["crew"]: r for r in _parse()["rows"]}
    assert rows["Thomas Henshilwood"]["helm_id"] == 9612
    assert rows["Tim Deverson"]["helm_id"] == 6148
    assert by_crew["Emma Rocke"]["crew_id"] == 26243
    assert by_crew["Jacqui Low"]["crew_id"] == 3549
    assert by_crew["Julie Walton"]["crew_id"] == 24649
    assert by_crew["Harry Hudson"]["crew_id"] == 22172
    assert by_crew["HarriBen Hudson"]["crew_id"] == 22171
    assert by_crew["Hellen Haering"]["crew_id"] is None
    assert by_crew["Cheryl Deverson"]["crew_id"] is None
    assert by_crew["Achmat Davis"]["crew_id"] is None


def test_placeholder_crew_and_missing_sails():
    rows = _parse()["rows"]
    james = next(r for r in rows if r["helm"] == "James Rae")
    mornay = next(r for r in rows if r["helm"] == "Mornay Harding")
    dylan = next(r for r in rows if r["helm"] == "Dylan Hall")
    assert james["sail"] == "TBA"
    assert mornay["sail"] == ""
    assert mornay["club"] == "ZVSC"
    assert dylan["crew"] == "TBC"
    assert dylan["crew_id"] is None


def test_placeholder_crew_names_are_blanked_in_script():
    src = SCRIPT.read_text(encoding="utf-8")
    assert "PLACEHOLDER_CREW" in src
    assert 'crew_name = ""' in src


def test_ingest_script_is_provisional_and_idempotent():
    src = SCRIPT.read_text(encoding="utf-8")
    assert "result_status=Provisional" in src or '"Provisional"' in src
    assert "never invents SAS IDs" in src.lower() or "Never invents SAS IDs" in src
    assert "Does not wipe race" in src
    assert "Does not delete extra entries" in src
    assert RID_SNIPPET in src
    assert "MATCH_CONFIRMED_EXACT" in src
    assert "--dry-run" in src


RID_SNIPPET = "2026-12-30-hyc-sonnet-nationals"


def test_clubs_are_hyc_or_zvsc_only():
    clubs = {r["club"] for r in _parse()["rows"]}
    assert clubs <= {"HYC", "ZVSC"}
    assert "ZVSC" in clubs
