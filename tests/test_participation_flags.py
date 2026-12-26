"""Canonical participation classifier — regression tests.

These lock the repair rules: RET/DNF raced; exclusive DNS/DNC not raced;
do not trust races_sailed alone; unresolved rows queue.
"""
from sailingsa.backend.participation import (
    classify_result_participation,
    raced_bool_for_insert,
    raced_decision_for_write,
    evaluate_publish_checks,
    PUBLISH_CHECK_NAMES,
    fleet_has_completed_races,
)


def test_numeric_and_discard_are_raced():
    d = classify_result_participation(race_scores={"R1": "1.0", "R2": "(11.0)", "R3": "2.0"})
    assert d["raced"] is True and d["queue"] is False


def test_ret_and_dnf_are_raced():
    d = classify_result_participation(race_scores={"R1": "11.0 RET", "R2": "11.0 DNC"})
    assert d["raced"] is True and d["reason"] == "participating_score"
    d = classify_result_participation(race_scores={"R1": "9.0 DNF"})
    assert d["raced"] is True


def test_ocs_dsq_bfd_are_raced():
    for code in ("OCS", "DSQ", "BFD", "UFD", "TLE"):
        d = classify_result_participation(race_scores={"R1": f"12.0 {code}"})
        assert d["raced"] is True, code


def test_dnc_only_not_raced():
    d = classify_result_participation(
        race_scores={"R1": "11.0 DNC", "R2": "(11.0 DNC)", "R3": "11.0 DNC"}
    )
    assert d["raced"] is False and d["reason"] == "dnc_only"


def test_dns_dnc_only_not_raced():
    d = classify_result_participation(race_scores={"R1": "14.0 DNS", "R2": "14.0 DNC"})
    assert d["raced"] is False and d["reason"] == "dns_dnc_only"


def test_do_not_trust_races_sailed_alone():
    d = classify_result_participation(
        race_scores={"R1": "22.0 DNC", "R2": "22.0 DNC"},
        races_sailed=6,
    )
    assert d["raced"] is False
    d = classify_result_participation(race_scores={}, races_sailed=6, rank=None)
    assert d["queue"] is True and d["raced"] is None


def test_penalty_points_alone_are_not_dnc_guess():
    # A bare 22.0 is a finish, not inferred DNC.
    d = classify_result_participation(race_scores={"R1": "22.0"})
    assert d["raced"] is True


def test_entries_only_empty():
    d = classify_result_participation(race_scores={}, races_sailed=0, rank=None)
    assert d["raced"] is False and d["reason"] == "entries_only"


def test_ent_code_not_raced():
    d = classify_result_participation(race_scores={"R1": "ENT"})
    assert d["raced"] is False


def test_timed_offshore_without_json_scores():
    d = classify_result_participation(
        race_scores={},
        finish_time="16:42:00",
        duration_time="4:12:00",
        rank=2,
    )
    assert d["raced"] is True and d["reason"] == "timed_or_laps"


def test_points_without_json_scores():
    d = classify_result_participation(
        race_scores={},
        total_points_raw=18.0,
        nett_points_raw=18.0,
        rank=4,
        races_sailed=3,
    )
    assert d["raced"] is True and d["reason"] == "points_without_race_scores"


def test_rank_only_queues():
    d = classify_result_participation(race_scores={}, rank=1, races_sailed=0)
    assert d["queue"] is True and d["raced"] is None


def test_rdga_is_raced():
    d = classify_result_participation(race_scores={"R1": "5.0 RDGa", "R2": "11.0 DNC"})
    assert d["raced"] is True


def test_insert_queue_defaults_false():
    assert raced_bool_for_insert(race_scores={}, rank=3) is False
    assert raced_bool_for_insert(race_scores={"R1": "1.0"}) is True
    assert raced_bool_for_insert(race_scores={"R1": "11.0 DNC"}) is False


def test_unresolved_write_decision_is_queued_not_sailed():
    d = raced_decision_for_write(race_scores={}, rank=3)
    assert d["queue"] is True
    assert d["raced"] is None
    assert d["stored_raced"] is False
    assert d["reason"] == "ambiguous_incomplete"


def test_nine_publish_checks_are_named():
    assert len(PUBLISH_CHECK_NAMES) == 9
    bundle = {
        "regatta_id": "test-event",
        "results": [
            {
                "result_id": 1,
                "block_id": "b1",
                "sail_number": "1",
                "helm_name": "Ada",
                "helm_sa_sailing_id": 1,
                "raced": True,
                "race_scores": {"R1": "1.0"},
                "rank": 1,
                "races_sailed": 1,
                "discard_count": 0,
                "nett_points_raw": 1.0,
            }
        ],
        "block_ids": ["b1"],
        "child_result_count": 0,
        "open_queue_count": 0,
        "result_status": "Provisional",
        "source_url": "https://example.test/sheet.pdf",
        "doc_hash": "abc",
    }
    out = evaluate_publish_checks(bundle)
    assert out["failed"] is False
    assert set(out["checks"]) == set(PUBLISH_CHECK_NAMES)


def test_open_queue_blocks_publish():
    out = evaluate_publish_checks(
        {
            "regatta_id": "queued-event",
            "results": [],
            "block_ids": [],
            "child_result_count": 0,
            "open_queue_count": 2,
            "result_status": "Provisional",
            "source_url": "",
            "doc_hash": "",
        }
    )
    assert out["failed"] is True
    assert any("open participation queue" in e for e in out["errors"])


def test_complete_without_results_blocks_publish():
    out = evaluate_publish_checks(
        {
            "regatta_id": "empty-final",
            "results": [],
            "block_ids": [],
            "child_result_count": 0,
            "open_queue_count": 0,
            "result_status": "Final",
            "source_url": "",
            "doc_hash": "",
        }
    )
    assert out["failed"] is True
    assert out["checks"]["regatta_status"] == "fail"


def test_empty_fleets_are_not_public_content():
    from sailingsa.backend.participation import fleets_have_public_content

    assert fleets_have_public_content([]) is False
    assert fleets_have_public_content([{"name": "Open", "rows": []}]) is False
    assert fleets_have_public_content([{"name": "Open", "rows": [{"rank": 1}]}]) is True


def test_entries_closed_hidden_when_completed_races():
    rows = [
        {"raced": True, "race_scores": {"R1": "1.0", "R2": "2.0"}},
        {"raced": False, "race_scores": {"R1": "11.0 DNC"}},
    ]
    assert fleet_has_completed_races(rows) is True
    assert fleet_has_completed_races([{"raced": False, "race_scores": {"R1": "11.0 DNC"}}]) is False
