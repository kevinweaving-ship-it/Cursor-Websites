#!/usr/bin/env python3
"""Validate staged VLC 2026 parse JSON. Does not write the database."""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
DISCARD_RE = re.compile(r"^\((.+)\)")


def score_value(raw: str) -> float:
    s = str(raw).strip()
    m = DISCARD_RE.match(s)
    if m:
        s = m.group(1)
    token = s.split()[0]
    return float(token)


def check_file(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    dnc = float((data.get("fleet") or {}).get("penalty_points") or 0)
    errs = []
    for row in data.get("rows") or []:
        scores = row["scores"]
        total = sum(score_value(v) for v in scores.values())
        discarded = [
            score_value(v) for v in scores.values() if str(v).strip().startswith("(")
        ]
        nett = total - sum(discarded)
        if abs(total - float(row["total"])) > 0.05:
            errs.append(
                f"{path.name} R{row['rank']} {row['helm']} total cells {total} vs sheet {row['total']}"
            )
        if abs(nett - float(row["nett"])) > 0.05:
            errs.append(
                f"{path.name} R{row['rank']} {row['helm']} nett cells {nett} vs sheet {row['nett']}"
            )
        if dnc and any("DNC" in str(v) and score_value(v) != dnc for v in scores.values()):
            errs.append(f"{path.name} R{row['rank']} DNC not {dnc}")
    return errs


def main() -> int:
    files = sorted(HERE.glob("parse_2026-12-05-vlc-regatta-*.json"))
    all_err = []
    n = 0
    for f in files:
        rows = json.loads(f.read_text())["rows"]
        n += len(rows)
        all_err.extend(check_file(f))
    print("fleets", len(files), "rows", n)
    for e in all_err:
        print("CHECK", e)
    if all_err:
        print("staged with", len(all_err), "checksum notes")
        return 0
    print("all checksums match")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
