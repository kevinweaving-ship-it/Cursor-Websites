import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sailingsa" / "deploy"))
from result_finality import source_result_label, resolve_result_finality


class FinalityTests(unittest.TestCase):
    def setUp(self):
        self.today = date(2026, 12, 26)
        self.end = date(2019, 1, 6)
        self.full = dict(
            latest_source_verified=True,
            completed_scope_verified=True,
            completion_evidence="organiser final results post",
            today=self.today,
        )

    def test_typo_and_provisional(self):
        self.assertEqual(source_result_label("Provisionl Results as of 14h50 on 6 Jan 2019"), "Provisional")
        self.assertEqual(source_result_label("Results are provisional as of 11h00"), "Provisional")
        self.assertEqual(source_result_label("Results are final as of 15h45"), "Final")

    def test_old_provisional_full(self):
        x = resolve_result_finality("Provisional", self.end, **self.full)
        self.assertEqual(x["effective_status"], "Final")
        self.assertEqual(x["source_label"], "Provisional")
        self.assertTrue(x["promoted"])

    def test_old_unlabelled_full(self):
        self.assertEqual(resolve_result_finality(None, self.end, **self.full)["effective_status"], "Final")

    def test_known_incomplete_never_promotes(self):
        self.assertEqual(
            resolve_result_finality("Provisional", self.end, known_incomplete=True, **self.full)["effective_status"],
            "Provisional",
        )
        self.assertEqual(
            resolve_result_finality("Final", self.end, known_incomplete=True, **self.full)["effective_status"],
            "Provisional",
        )

    def test_age_alone_insufficient(self):
        self.assertEqual(
            resolve_result_finality("Provisional", self.end, today=self.today)["effective_status"],
            "Provisional",
        )

    def test_active_not_promoted(self):
        self.assertEqual(resolve_result_finality("Provisional", self.today, **self.full)["effective_status"], "Provisional")

    def test_missing_evidence_not_promoted(self):
        self.assertEqual(
            resolve_result_finality(
                "Provisional",
                self.end,
                latest_source_verified=True,
                completed_scope_verified=True,
                today=self.today,
            )["effective_status"],
            "Provisional",
        )

    def test_explicit_final(self):
        self.assertEqual(resolve_result_finality("Final", self.end, today=self.today)["effective_status"], "Final")


if __name__ == "__main__":
    unittest.main(verbosity=2)
