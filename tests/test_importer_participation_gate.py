"""Every INSERT INTO results must go through the participation helper."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSERT_RE = re.compile(r"INSERT\s+INTO\s+(?:public\.)?results\b", re.I)
HELPERS = (
    "apply_participation_on_insert",
    "finalize_inserted_result",
    "raced_decision_for_write",
)
ALLOW = {
    "sailingsa/deploy/export_regatta_385_data.py",  # dump generator, not a live importer
}
SKIP_DIRS = {".git", ".vendor", "node_modules", "__pycache__", ".venv", "venv"}


def _py_files():
    for p in ROOT.rglob("*.py"):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        yield p


def test_every_results_insert_calls_participation_helper():
    offenders = []
    for path in _py_files():
        rel = path.relative_to(ROOT).as_posix()
        if rel in ALLOW:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if not INSERT_RE.search(text):
            continue
        if not any(h in text for h in HELPERS):
            offenders.append(rel)
    assert offenders == [], "INSERT INTO results without participation helper: " + ", ".join(offenders)


def test_ingestion_common_exposes_insert_finalizer():
    text = (ROOT / "results_ingestion_common.py").read_text(encoding="utf-8")
    for name in (
        "finalize_inserted_result",
        "assert_can_publish_results",
        "raced_value_for_new_result",
        "apply_participation_on_insert",
        "validate_results_publish",
    ):
        assert name in text, name
    from sailingsa.backend.participation import raced_decision_for_write

    assert raced_decision_for_write(race_scores={"R1": "1.0"})["stored_raced"] is True
    assert raced_decision_for_write(race_scores={}, rank=4)["stored_raced"] is False
    assert raced_decision_for_write(race_scores={}, rank=4)["queue"] is True