"""Host, origin, and scored-sheet filters for GLYC Sailwave harvest."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "sailingsa" / "deploy"))

SPEC = importlib.util.spec_from_file_location(
    "glyc_sailwave_harvest",
    ROOT / "sailingsa" / "deploy" / "glyc_sailwave_harvest.py",
)
h = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(h)


def test_detect_host_kyc_mbsc_glyc():
    assert h.detect_host({"url": "https://www.glyc.org.za/kyc_open_2023.htm", "label": "KYC Open"})[1] == "KYC"
    assert h.detect_host({"url": "https://www.glyc.org.za/mbsc_2024.htm", "label": "MBSC Interschools"})[1] == "MBSC"
    assert h.detect_host({"url": "https://www.glyc.org.za/sothebys.htm", "label": "Sothebys Trophy"})[1] == "GLYC"


def test_origin_sas_or_club():
    cal = {"kind": "interclub", "year": 2023}
    assert h.origin_for({"url": "x", "label": "Interclub"}, {}, cal) == "sas"
    assert (
        h.origin_for(
            {"url": "https://www.glyc.org.za/eden_schools_2023.htm", "label": "Eden District Inter Schools"},
            {"title": "Eden District Inter Schools"},
            None,
        )
        == "sas"
    )
    assert h.origin_for({"url": "https://www.glyc.org.za/sothebys.htm", "label": "Sothebys Trophy"}, {}, None) == "club"


def test_has_real_scores_skips_ent_only():
    assert h.has_real_scores([{"race_scores": {"R1": "0.0 ENT"}, "nett": 0, "total": 0}]) is False
    assert h.has_real_scores([{"race_scores": {"R1": "1.0"}, "nett": 1, "total": 1}]) is True
    assert h.has_real_scores([{"race_scores": {"R1": "DNF"}, "nett": 8, "total": 8}]) is True


def test_want_item_all_collects_scored_club_sheets():
    item = {"url": "https://www.glyc.org.za/sothebys_2022.htm", "label": "Sothebys"}
    meta = {"year": 2022}
    assert h.want_item(item, meta, None, "catalog", 2022) is False
    assert h.want_item(item, meta, None, "all", 2022) is True
    assert h.want_item(item, meta, {"kind": "interclub"}, "calendar", 2022) is True


def test_newest_first_sort():
    items = [
        {"url": "https://www.glyc.org.za/old.htm", "label": "2019 Trophy", "year": 2019},
        {"url": "https://www.glyc.org.za/new.htm", "label": "2026 Trophy", "year": 2026},
        {"url": "https://www.glyc.org.za/mid.htm", "label": "2023 Trophy", "year": 2023},
    ]
    got = [x["year"] for x in h.sort_newest_first(items)]
    assert got == [2026, 2023, 2019]


def test_accuracy_requires_explicit_class_and_helm():
    good = {
        "helm_name": "Jane Sailor",
        "rank": 1,
        "class_label": "Dart 18",
        "race_scores": {"R1": "1.0"},
        "nett": 1,
        "total": 1,
    }
    assert h.accuracy_issues([good], {"py": True, "entries": 1}, "fast") == []
    family = dict(good, class_label="Optimist")
    assert any("class_guess" in x for x in h.accuracy_issues([family], {"py": False}, "junior"))
    no_helm = dict(good, helm_name="")
    assert any("missing_helm" in x for x in h.accuracy_issues([no_helm], {"py": True}, "fast"))


def test_class_needs_guess_family_only():
    assert h.class_needs_guess("Optimist", py=False, fleet="junior") is True
    assert h.class_needs_guess("Optimist A", py=False, fleet="junior") is False
    assert h.class_needs_guess("ILCA 7", py=False, fleet="ilca") is False
    assert h.class_needs_guess("", py=True, fleet="fast") is False
    assert h.class_needs_guess("", py=False, fleet="overall") is True
