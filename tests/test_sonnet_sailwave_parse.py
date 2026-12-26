import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sailingsa" / "deploy"))
from sonnet_sailwave_parse import extract_section, parse_table, validate_rows

ROOT = Path("/tmp/sonnet-backfill")
STAGING = Path("/var/lib/sailingsa-results-backfill/sonnet-facebook-20261226/documents")


def _text(name: str, sha_txt: str) -> str:
    for p in (ROOT / name, STAGING / sha_txt):
        if p.exists():
            return p.read_text(encoding="utf-8", errors="replace")
    raise unittest.SkipTest("source extract %s not present" % name)


class SonnetParseTests(unittest.TestCase):
    def test_fb001_30x12(self):
        text = _text(
            "fb001.txt",
            "d69314d13893feb2ed1f2a3c91a1eb84d26112f4f52d1e0251eb2b33baadc55d.txt",
        )
        meta, rows = parse_table(text)
        self.assertEqual(meta["entries"], 30)
        self.assertEqual(meta["sailed"], 12)
        self.assertEqual(validate_rows(meta, rows), [])
        self.assertEqual(rows[0]["helm_name"], "Malcolm Hall")
        self.assertEqual(rows[0]["sail_number"], "552")
        self.assertEqual(rows[0]["nett"], "20.0")
        self.assertEqual(rows[1]["race_scores"]["R7"], "(31.0 OCS)")
        self.assertEqual(rows[-1]["rank"], 30)

    def test_fb002_31x10(self):
        text = _text(
            "fb002.txt",
            "9df976ddda0a62331c18b3a82dc489b2927cd018be88901472aba9fde3b8c428.txt",
        )
        meta, rows = parse_table(text)
        self.assertEqual(meta["entries"], 31)
        self.assertEqual(meta["sailed"], 10)
        self.assertEqual(validate_rows(meta, rows), [])
        self.assertEqual(rows[0]["helm_name"], "Stephen Du Toit")
        self.assertEqual(rows[0]["race_scores"]["R10"], "(32.0 DNS)")
        self.assertEqual(rows[17]["helm_name"], "Peter Du Preez")
        self.assertEqual(rows[-1]["rank"], 31)
        self.assertFalse(" " in rows[0]["nett"])

    def test_web001_16x8(self):
        text = _text(
            "web001.txt",
            "f6d37df6c6fe8bfdf317f91a70da058ae3a02aa628d65d47f4246c98a4046b7e.txt",
        )
        meta, rows = parse_table(extract_section(text, "Sonnet Fleet"))
        self.assertEqual(meta["entries"], 16)
        self.assertEqual(meta["sailed"], 8)
        self.assertEqual(validate_rows(meta, rows), [])
        self.assertEqual(rows[0]["sail_number"], "555")
        self.assertEqual(rows[14]["helm_name"], "???????")
        self.assertEqual(rows[-1]["rank"], 16)


if __name__ == "__main__":
    unittest.main()
