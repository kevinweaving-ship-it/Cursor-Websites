"""Windsail sid=572 apply: 21 boats, drop leftover DNC shells."""
from __future__ import annotations

import importlib.util
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "sailingsa" / "deploy" / "apply_mirror_windsail_572.py"


def _load():
    spec = importlib.util.spec_from_file_location("apply_mirror_windsail_572", MOD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_apply_sql_deletes_sails_not_on_sheet():
    mod = _load()
    as_at = datetime(2026, 12, 15, 13, 20, tzinfo=ZoneInfo("Africa/Johannesburg"))
    series = {
        "sailed": 10,
        "discards": 2,
        "to_count": 8,
        "boats": [
            {
                "rank": 1,
                "boat": "Soul surfer",
                "sail": "70846",
                "club": "TSC",
                "helm": "Grant Ekermans",
                "crew": "Shamier Abrahams",
                "races": ["2.0"] * 10,
                "total": "19.0",
                "nett": "12.0",
            }
        ],
    }
    sql = mod.apply_sql(series, as_at)
    assert "DELETE FROM public.results" in sql
    assert "NOT IN ('70846')" in sql
    assert "helm_name = 'Grant Ekermans'" in sql
    assert "crew_name = 'Shamier Abrahams'" in sql
    assert "boat_name" not in sql
    assert "Provisional - Day 3 of 3" in sql


def test_useful_name_skips_tba():
    mod = _load()
    assert mod.useful_name("Kenwin Daniels")
    assert not mod.useful_name("Tba")
    assert not mod.useful_name("")


def test_want_final_at_20h00_sast():
    mod = _load()
    before = datetime(2026, 12, 15, 19, 59, tzinfo=ZoneInfo("Africa/Johannesburg"))
    at = datetime(2026, 12, 15, 20, 0, tzinfo=ZoneInfo("Africa/Johannesburg"))
    assert not mod.want_final(before)
    assert mod.want_final(at)


def test_apply_sql_final_at_20h00():
    mod = _load()
    as_at = datetime(2026, 12, 15, 20, 0, tzinfo=ZoneInfo("Africa/Johannesburg"))
    series = {
        "sailed": 10,
        "discards": 2,
        "to_count": 8,
        "boats": [
            {
                "rank": 1,
                "boat": "Soul surfer",
                "sail": "70846",
                "club": "TSC",
                "helm": "Grant Ekermans",
                "crew": "Shamier Abrahams",
                "races": ["2.0"] * 10,
                "total": "19.0",
                "nett": "12.0",
            }
        ],
    }
    sql = mod.apply_sql(series, as_at, final=True)
    assert "result_status = 'Final - Day 3 of 3'" in sql
    assert "as_at_time = '2026-12-15 20:00:00+02'" in sql
    assert "Provisional" not in sql
