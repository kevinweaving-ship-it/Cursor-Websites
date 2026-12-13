from pathlib import Path
import json

from utils.roundup_traffic_date import card_display_date


def test_live_event_uses_updated_at_not_monday_folder(tmp_path: Path):
    folder = tmp_path / "2026-12-14"
    folder.mkdir()
    (folder / "issue.json").write_text(
        json.dumps(
            {
                "title": "Live Event",
                "edition_label": "Special",
                "updated_at": "2026-12-13",
            }
        )
    )
    assert card_display_date("2026-12-14", tmp_path, "2026-12-13") == "2026-12-13"


def test_future_monday_folder_clamps_to_today(tmp_path: Path):
    folder = tmp_path / "2026-12-14"
    folder.mkdir()
    (folder / "issue.json").write_text(json.dumps({"title": "Weekly Roundup"}))
    assert card_display_date("2026-12-14", tmp_path, "2026-12-13") == "2026-12-13"


def test_past_weekly_keeps_folder_date(tmp_path: Path):
    folder = tmp_path / "2026-12-07"
    folder.mkdir()
    (folder / "issue.json").write_text(json.dumps({"title": "Weekly Roundup"}))
    assert card_display_date("2026-12-07", tmp_path, "2026-12-13") == "2026-12-07"
