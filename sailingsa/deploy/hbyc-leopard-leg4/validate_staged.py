#!/usr/bin/env python3
"""Validate staged Leopard Challenge Leg 4 parse JSON. Does not write the database."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARSE = HERE / "parse_2026-12-12-hbyc-leopard-challenge-leg-4.json"


def score_value(raw: str) -> float:
    return float(str(raw).strip().split()[0])


def main() -> int:
    data = json.loads(PARSE.read_text(encoding="utf-8"))
    fleet = data["fleet"]
    rows = data["rows"]
    errs: list[str] = []
    if fleet["sailed"] != 4 or fleet["discards"] != 0 or fleet["to_count"] != 4:
        errs.append("fleet sailed/discards/to_count")
    if len(rows) != 7:
        errs.append("expected 7 rows, got %s" % len(rows))
    ranks = [r["rank"] for r in rows]
    if ranks != list(range(1, 8)):
        errs.append("ranks %s" % ranks)
    for row in rows:
        scores = row["scores"]
        if list(scores) != ["R1", "R2", "R3", "R4"]:
            errs.append("R%s score keys %s" % (row["rank"], list(scores)))
        total = sum(score_value(v) for v in scores.values())
        if abs(total - float(row["total"])) > 0.05:
            errs.append("R%s total cells %s vs sheet %s" % (row["rank"], total, row["total"]))
        if abs(float(row["total"]) - float(row["nett"])) > 0.05:
            errs.append("R%s total!=nett with 0 discards" % row["rank"])
        if not row.get("helm"):
            errs.append("R%s missing helm" % row["rank"])
        if not row.get("boat"):
            errs.append("R%s missing boat" % row["rank"])
    if rows[0]["helm_id"] != 8683 or rows[0]["crew_id"] != 21172:
        errs.append("rank 1 SAS IDs")
    if rows[0]["boat"] != "Let's Boogie":
        errs.append("rank 1 boat")
    print("rows", len(rows), "entries", fleet["entries"])
    for e in errs:
        print("CHECK", e)
    if errs:
        return 1
    print("all checksums match")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
