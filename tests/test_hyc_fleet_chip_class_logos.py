from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _js_sources():
    return [
        ROOT / "js/hub-regatta-list.js",
        ROOT / "sailingsa/frontend/js/hub-regatta-list.js",
        ROOT / "js/extracted/index-script-b6cfa28521.js",
        ROOT / "sailingsa/frontend/js/extracted/index-script-b6cfa28521.js",
    ]


def test_chip_js_uses_class_logos_not_event_sub_names():
    for path in _js_sources():
        src = path.read_text(encoding="utf-8")
        assert "Carioca-Class-Logo.png" in src, path
        assert "ILCA-Class-Logo.png" in src, path
        assert "Windsurfer-LT-Class-Logo.png" in src, path
        assert "carioca schultz single handed" in src, path
        assert "ilca club champs" in src, path
        assert "fleetChipClassDisplayName(chipName)" in src, path
        assert "ch.fleet_label || ch.search_label" in src, path


def test_api_chip_helper_maps_event_sub_names():
    src = (ROOT / "api.py").read_text(encoding="utf-8")
    assert "def _class_logo_for_fleet_chip" in src
    assert "Event sub-names are not class names" in src
    assert src.count("cls_lp = _class_logo_for_fleet_chip") >= 1
