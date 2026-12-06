from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
RID = "2026-11-28-sssa-dassen-island-race"
PARSE = ROOT / "sailingsa/deploy/parse_2026-11-28-sssa-dassen-island-race.json"
INGEST = ROOT / "sailingsa/deploy/create_2026_11_28_sssa_dassen_island_race.py"
ISSUE = ROOT / "sailing-roundup/issues/2026-11-30/issue.json"


def test_dassen_parse_class_overalls_only():
    data = json.loads(PARSE.read_text())
    tails = [f["tail"] for f in data["fleets"]]
    assert tails == ["class-a", "class-b"]
    by_tail = {f["tail"]: f for f in data["fleets"]}
    assert by_tail["class-a"]["sailed"] == 1 and by_tail["class-b"]["sailed"] == 1
    assert by_tail["class-a"]["discards"] == 0
    a_boats = [r["boat"] for r in by_tail["class-a"]["rows"]]
    b_boats = [r["boat"] for r in by_tail["class-b"]["rows"]]
    assert a_boats == ["Tenacity", "Morgenster", "Banjo"]
    assert b_boats == ["Argyll", "Malalijo", "Apple Pie"]
    b = {r["boat"]: r for r in by_tail["class-b"]["rows"]}
    assert b["Malalijo"]["solo"] is True
    assert b["Malalijo"]["helm"] == "Douw De Jongh" and b["Malalijo"]["helm_id"] == 9581
    assert b["Argyll"]["helm_id"] == 20338
    assert b["Apple Pie"]["helm_id"] == 9305
    a = {r["boat"]: r for r in by_tail["class-a"]["rows"]}
    assert a["Tenacity"]["helm_id"] == 3156 and a["Tenacity"]["class_id"] == 170
    assert a["Morgenster"]["helm_id"] == 9616
    assert a["Banjo"]["helm_id"] is None
    assert all(set(r["scores"]) == {"R1"} for f in data["fleets"] for r in f["rows"])


def test_dassen_ingest_keeps_gold_url_and_overall_only():
    src = INGEST.read_text()
    assert 'RID = "2026-11-28-sssa-dassen-island-race"' in src
    assert "event_id=259710" in src
    assert "sssa_prizegiving_dassen_2026_overall" in src
    assert "duration_time" not in src
    assert "176 guests" not in src
    assert "Robben Island" not in src


def test_weekend_roundup_lists_dassen_class_overalls():
    data = json.loads(ISSUE.read_text())
    lead = data["articles"][0]
    blob = json.dumps(data)
    assert "Other events in the past week were Dassen Island Race." not in blob
    assert lead.get("unlisted_events") == []
    assert data.get("unlisted_events") == []
    assert any(c.get("id") == RID for c in lead.get("week_cards") or [])
    dassen = next(a for a in data["articles"] if a["id"] == RID)
    dassen_blob = json.dumps(dassen)
    text = " ".join(b.get("text") or "" for b in dassen["blocks"] if b.get("type") == "paragraph")
    assert "Argyll" in text and "Tenacity" in text
    assert "solo" in text.lower()
    assert "176 guests" not in dassen_blob
    assert "Robben Island Race" not in dassen_blob
    assert "Garmin" not in dassen_blob
    assert "Dealtry" not in dassen_blob
    assert "lucky-draw" not in dassen_blob.lower()
    assert any(b.get("type") == "results" for b in dassen["blocks"])
    assert "https://sailingsa.co.za/regatta/2026-11-28-sssa-dassen-island-race" in dassen["sources"]
    # TSC article stays the lead photo story.
    assert any(a.get("id") == "2026-11-28-tsc-cape-classic" for a in data["articles"])
    html = (ROOT / "sailing-roundup/issues/2026-11-30/index.html").read_text(encoding="utf-8")
    assert "media/2026-11-28-sssa-dassen-island-race-hero.jpg" in html
    assert html.count("Photo: SSSA") == 1
    assert "SailingSA event media" not in html
    assert dassen["hero_image"]["credit"] == "SSSA"
    assert dassen["layout"] == "photo-led"
    excerpt = (ROOT / "sailing-roundup/latest.json").read_text()
    assert "class overalls only" in excerpt
    assert "Other events in the past week were Dassen Island Race." not in excerpt
