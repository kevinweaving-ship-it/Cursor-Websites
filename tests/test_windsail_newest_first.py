"""Windsail harvest: newest CLEAR first, SAS/club origin, family classes not guessed."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "sailingsa" / "deploy"))

SPEC = importlib.util.spec_from_file_location(
    "windsail_auto_harvest",
    ROOT / "sailingsa" / "deploy" / "windsail_auto_harvest.py",
)
w = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(w)


def test_origin_sas_or_club():
    assert w.origin_for("J22 Nationals") == "sas"
    assert w.origin_for("Interior Construction Summer Series") == "club"
    assert w.origin_for("Western Cape Championships") == "sas"


def test_newest_clear_sids_newest_first():
    rows = [
        {"sid": "10", "parse_ready": "YES", "already_have_status": "CLEAR", "end_date": "2020-01-01"},
        {"sid": "90", "parse_ready": "YES", "already_have_status": "CLEAR", "end_date": "2026-12-01"},
        {"sid": "50", "parse_ready": "YES", "already_have_status": "REVIEW", "end_date": "2026-11-01"},
        {"sid": "80", "parse_ready": "YES", "already_have_status": "CLEAR", "end_date": "2025-06-01"},
    ]
    assert w.newest_clear_sids(rows) == [90, 80, 10]


def test_family_class_not_guessed():
    row = {"class_original": "Optimist"}
    assert w.map_row(None, None, None, row, []) is None
    row = {"class_original": "ILCA"}
    assert w.map_row(None, None, None, row, []) is None
