import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAL = ROOT / "sailingsa/deploy/sssa_2027_calendar.json"
SCRIPT = ROOT / "sailingsa/deploy/create_sssa_2027_calendar.py"


def test_sssa_2027_calendar_matches_poster_and_skips_year_end():
    spec = json.loads(CAL.read_text(encoding="utf-8"))
    assert spec["source"] == "SSSA"
    assert spec["host_club_id"] == 168
    dates = [e["date"] for e in spec["events"]]
    assert dates == [
        "2027-01-16",
        "2027-02-06",
        "2027-03-06",
        "2027-04-10",
        "2027-05-29",
        "2027-06-26",
        "2027-07-17",
        "2027-08-21",
        "2027-09-18",
        "2027-10-16",
        "2027-11-20",
    ]
    blob = json.dumps(spec)
    assert "2027-12-04" not in blob
    assert "year end" not in blob.lower()
    kinds = {e["kind"] for e in spec["events"]}
    assert kinds == {"grand-prix", "canyon-cup", "magellan-cup", "dassen-island"}
    canyon = next(e for e in spec["events"] if e["kind"] == "canyon-cup")
    assert canyon["event_name"] == "Canyon Cup 100"
    dassen = next(e for e in spec["events"] if e["kind"] == "dassen-island")
    assert dassen["regatta_id"] == "2027-11-20-sssa-dassen-island-race"
    rids = [e["regatta_id"] for e in spec["events"]]
    assert len(rids) == len(set(rids))
    for e in spec["events"]:
        assert e["regatta_id"].startswith(e["date"])
        assert date.fromisoformat(e["date"]).year == 2027


def test_ingest_script_is_idempotent_and_uses_existing_sssa_pattern():
    src = SCRIPT.read_text(encoding="utf-8")
    assert "ON CONFLICT (source, source_event_id)" in src
    assert "ON CONFLICT (regatta_id)" in src
    assert "sssa-%s-%s" in src
    assert "today+10" in src
    assert "year-end" in src
    assert "ops_ingest" in src
    assert "sas_scrape" in src


if __name__ == "__main__":
    test_sssa_2027_calendar_matches_poster_and_skips_year_end()
    test_ingest_script_is_idempotent_and_uses_existing_sssa_pattern()
    print("ok")
