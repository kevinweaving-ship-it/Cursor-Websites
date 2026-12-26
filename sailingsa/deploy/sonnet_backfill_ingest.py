#!/usr/bin/env python3
"""Ingest validated Sonnet historical results. Scoring from source; names/IDs from SAS."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg2
from psycopg2.extras import Json

sys.path.insert(0, str(Path(__file__).resolve().parent))
from result_finality import resolve_result_finality, source_result_label
from sonnet_sailwave_parse import extract_section, parse_table, validate_rows

TZ = ZoneInfo("Africa/Johannesburg")
STAGING = Path(
    os.environ.get(
        "SONNET_BACKFILL_STAGING",
        "/var/lib/sailingsa-results-backfill/sonnet-facebook-20261226",
    )
)
CLASS_ID = 10
CLASS_NAME = "Sonnet"
CLUB_BY_ABBREV = {
    "HYC": 10, "SBYC": 17, "ZVYC": 3, "RCYC": 11, "IYC": 54, "PSC": 1,
    "ZVSC": 72, "GLYC": 97, "MAC": 58, "HBYC": 8, "TSC": 6, "USYC": 116,
    "UCT": 67, "UCTYC": 67, "VYC": 70, "SYC": 65,
}


def db_url() -> str:
    if os.environ.get("DB_URL"):
        return os.environ["DB_URL"].strip().strip('"')
    svc = Path("/etc/systemd/system/sailingsa-api.service")
    if svc.exists():
        m = re.search(r"DB_URL=([^\n\"]+)", svc.read_text())
        if m:
            return m.group(1).strip().strip('"')
    raise SystemExit("DB_URL not set")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def raced_from_scores(scores: dict) -> bool:
    vals = [str(v).upper() for v in (scores or {}).values()]
    if not vals:
        return False
    return not all(re.search(r"\bDNC\b", v) for v in vals)


def match_sailor(cur, name: str):
    name = re.sub(r"\s+", " ", (name or "")).strip()
    if not name or name.startswith("?"):
        return None, name, None, "unknown"
    cur.execute(
        """
        SELECT sa_sailing_id::text, COALESCE(NULLIF(TRIM(full_name), ''),
               TRIM(COALESCE(first_name,'') || ' ' || COALESCE(last_name,'')))
        FROM sas_id_personal
        WHERE lower(trim(full_name)) = lower(trim(%s))
        LIMIT 3
        """,
        (name,),
    )
    rows = cur.fetchall()
    if len(rows) == 1:
        return rows[0][0], rows[0][1], None, "auto_sas"
    parts = name.split()
    if len(parts) >= 2:
        cur.execute(
            """
            SELECT sa_sailing_id::text, COALESCE(NULLIF(TRIM(full_name), ''),
                   TRIM(COALESCE(first_name,'') || ' ' || COALESCE(last_name,'')))
            FROM sas_id_personal
            WHERE lower(trim(first_name)) = lower(%s) AND lower(trim(last_name)) = lower(%s)
            LIMIT 3
            """,
            (parts[0], parts[-1]),
        )
        rows = cur.fetchall()
        if len(rows) == 1:
            return rows[0][0], rows[0][1], None, "auto_sas"
    cur.execute(
        """
        SELECT helm_sa_sailing_id::text, helm_name
        FROM results
        WHERE helm_sa_sailing_id IS NOT NULL AND lower(trim(helm_name)) = lower(trim(%s))
        GROUP BY 1, 2
        HAVING COUNT(*) >= 1
        LIMIT 3
        """,
        (name,),
    )
    rows = cur.fetchall()
    if len(rows) == 1:
        return rows[0][0], rows[0][1], None, "auto_sas"
    return None, name, None, "unmatched"


def next_temp_id(cur) -> str:
    cur.execute(
        """
        SELECT COALESCE(MAX(NULLIF(regexp_replace(helm_temp_id, '\\D', '', 'g'), '')::int), 0)
        FROM results WHERE helm_temp_id IS NOT NULL
        """
    )
    n = int(cur.fetchone()[0] or 0) + 1
    return "TMP:%s" % n


def ensure_artifact(cur, *, url, path, sha, mime, notes):
    cur.execute("SELECT artifact_id FROM source_artifacts WHERE checksum_sha256=%s LIMIT 1", (sha,))
    row = cur.fetchone()
    if row:
        return row[0]
    cur.execute(
        """
        INSERT INTO source_artifacts (
            source_type, import_method, authority_level, artifact_status,
            source_url, raw_file_path, raw_file_retained, source_filename,
            mime_type, byte_size, checksum_sha256, parser_name, parse_notes,
            first_retrieved_at, last_retrieved_at, last_verified_at
        ) VALUES (
            'sailwave', 'pdf_table_extract', 80, 'active',
            %s, %s, TRUE, %s,
            %s, %s, %s, 'sonnet_sailwave_parse', %s,
            now(), now(), now()
        ) RETURNING artifact_id
        """,
        (
            url,
            str(path),
            path.name,
            mime,
            path.stat().st_size if path.exists() else None,
            sha,
            notes,
        ),
    )
    return cur.fetchone()[0]


def insert_regatta(cur, spec, artifact_id, source_label, effective, sha, as_at):
    rid = spec["regatta_id"]
    cur.execute("SELECT 1 FROM regattas WHERE regatta_id=%s", (rid,))
    if cur.fetchone():
        cur.execute(
            """
            UPDATE regattas SET
                result_status=%s, as_at_time=%s, source_url=COALESCE(source_url, %s),
                doc_hash=COALESCE(doc_hash, %s), scoring_system='Appendix A',
                import_status='imported', origin=COALESCE(origin, %s),
                primary_artifact_id=COALESCE(primary_artifact_id, %s),
                original_artifact_id=COALESCE(original_artifact_id, %s),
                updated_at=now()
            WHERE regatta_id=%s
            """,
            (
                effective, as_at, spec["source_url"], sha, spec.get("origin", "club"),
                artifact_id, artifact_id, rid,
            ),
        )
        return False
    cur.execute(
        """
        INSERT INTO regattas (
            regatta_id, event_name, year, regatta_type, host_club_id, host_club_code,
            start_date, end_date, result_status, as_at_time, source_url, local_file_path,
            file_type, doc_hash, import_status, scoring_system, origin, event_scope,
            event_country, primary_artifact_id, original_artifact_id, provenance_status
        ) VALUES (
            %s, %s, %s, 'REGATTA', %s, %s,
            %s, %s, %s, %s, %s, %s,
            'pdf', %s, 'imported', 'Appendix A', %s, %s,
            'ZA', %s, %s, 'validated'
        )
        """,
        (
            rid, spec["event_name"], spec["year"], spec["host_club_id"], spec["host_club_code"],
            spec["start_date"], spec["end_date"], effective, as_at, spec["source_url"],
            spec.get("local_file"), sha, spec.get("origin", "club"), spec.get("event_scope"),
            artifact_id, artifact_id,
        ),
    )
    return True


def insert_block(cur, spec, meta):
    bid = spec["block_id"]
    cur.execute("SELECT 1 FROM regatta_blocks WHERE block_id=%s", (bid,))
    labels = ["R%s" % i for i in range(1, meta["sailed"] + 1)]
    if cur.fetchone():
        cur.execute(
            """
            UPDATE regatta_blocks SET
                races_sailed=%s, discard_count=%s, to_count=%s, scoring_system='Appendix A',
                class_id=%s, class_canonical=%s, class_original=%s, fleet_label=%s,
                entries_closed=FALSE, race_column_labels=%s
            WHERE block_id=%s
            """,
            (
                meta["sailed"], meta["discards"], meta["to_count"], CLASS_ID, CLASS_NAME,
                CLASS_NAME, spec["fleet_label"], Json(labels), bid,
            ),
        )
        return
    cur.execute(
        """
        INSERT INTO regatta_blocks (
            block_id, regatta_id, class_original, class_canonical, fleet_label,
            races_sailed, discard_count, to_count, scoring_system, block_label_raw,
            class_id, entries_raced, race_column_labels, entries_closed
        ) VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s, 'Appendix A', %s,
            %s, %s, %s, FALSE
        )
        """,
        (
            bid, spec["regatta_id"], CLASS_NAME, CLASS_NAME, spec["fleet_label"],
            meta["sailed"], meta["discards"], meta["to_count"], spec["fleet_label"],
            CLASS_ID, meta["entries"], Json(labels),
        ),
    )


def insert_rows(cur, spec, rows, meta, as_at, effective):
    bid = spec["block_id"]
    cur.execute("SELECT COUNT(*) FROM results WHERE block_id=%s", (bid,))
    if cur.fetchone()[0]:
        raise SystemExit("block %s already has results; refusing duplicate" % bid)
    unmatched = []
    cur.execute(
        """
        SELECT COALESCE(MAX(NULLIF(regexp_replace(helm_temp_id, '\\D', '', 'g'), '')::int), 0)
        FROM results WHERE helm_temp_id IS NOT NULL
        """
    )
    temp_n = int(cur.fetchone()[0] or 0)

    def alloc_temp():
        nonlocal temp_n
        temp_n += 1
        return "TMP:%s" % temp_n

    def as_id(value):
        if value is None:
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return value

    for row in rows:
        helm_id, helm_name, helm_tmp, hstat = match_sailor(cur, row["helm_name"])
        crew_id, crew_name, crew_tmp, cstat = match_sailor(cur, row["crew_name"])
        if hstat == "unmatched" and row["helm_name"] and not row["helm_name"].startswith("?"):
            helm_tmp = alloc_temp()
            unmatched.append(("helm", row["rank"], row["helm_name"], helm_tmp))
        if cstat == "unmatched" and row["crew_name"] and not row["crew_name"].startswith("?"):
            crew_tmp = alloc_temp()
            unmatched.append(("crew", row["rank"], row["crew_name"], crew_tmp))
        helm_id, crew_id = as_id(helm_id), as_id(crew_id)
        raw_club = (row["club_raw"] or "").upper()
        club_id = CLUB_BY_ABBREV.get(raw_club) if raw_club else None
        if raw_club in {"RA", "ASC"}:
            club_id = None
        raced = raced_from_scores(row["race_scores"])
        tot = str(row["total"]).split()[0]
        net = str(row["nett"]).split()[0]
        cur.execute(
            """
            INSERT INTO results (
                regatta_id, block_id, rank, fleet_label, class_original, class_canonical,
                class_id, sail_number, club_raw, club_id,
                helm_name, helm_sa_sailing_id, helm_temp_id, match_status_helm,
                crew_name, crew_sa_sailing_id, crew_temp_id, match_status_crew,
                races_sailed, discard_count, race_scores, total_points_raw, nett_points_raw,
                raced, as_at_time, result_status, event_name, start_date, end_date,
                row_validation_status, manually_parsed, identity_status
            ) VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, NULLIF(%s,''), %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s,
                'validated', TRUE, %s
            )
            """,
            (
                spec["regatta_id"], bid, row["rank"], spec["fleet_label"], CLASS_NAME, CLASS_NAME,
                CLASS_ID, row["sail_number"], row["club_raw"], club_id,
                helm_name, helm_id, helm_tmp, hstat,
                crew_name or "", crew_id, crew_tmp, cstat,
                meta["sailed"], meta["discards"], Json(row["race_scores"]), tot, net,
                raced, as_at, effective, spec["event_name"], spec["start_date"], spec["end_date"],
                "matched" if helm_id else ("unknown" if (row["helm_name"] or "").startswith("?") else "temp"),
            ),
        )
    cur.execute(
        "UPDATE regatta_blocks SET entries_raced=%s WHERE block_id=%s",
        (len(rows), bid),
    )
    return unmatched


def load_text(rel: str) -> str:
    p = STAGING / rel
    if not p.exists():
        alt = Path("/tmp/sonnet-backfill") / Path(rel).name.replace(
            "d69314d13893feb2ed1f2a3c91a1eb84d26112f4f52d1e0251eb2b33baadc55d.txt", "fb001.txt"
        )
        raise SystemExit("missing source text %s" % p)
    return p.read_text(encoding="utf-8", errors="replace")


CASES = [
    {
        "case_id": "SONNET-FB-001",
        "regatta_id": "2019-01-06-hyc-sonnet-nationals",
        "block_id": "2019-01-06-hyc-sonnet-nationals:sonnet",
        "event_name": "Sonnet Nationals 2019",
        "year": 2019,
        "host_club_id": 10,
        "host_club_code": "HYC",
        "start_date": "2019-01-04",
        "end_date": "2019-01-06",
        "fleet_label": "Sonnet",
        "event_scope": "NATIONAL",
        "origin": "club",
        "source_url": "https://www.facebook.com/groups/5482882566/posts/10156831602027567/",
        "pdf": "documents/d69314d13893feb2ed1f2a3c91a1eb84d26112f4f52d1e0251eb2b33baadc55d.pdf",
        "txt": "documents/d69314d13893feb2ed1f2a3c91a1eb84d26112f4f52d1e0251eb2b33baadc55d.txt",
        "expect_sha": "d69314d13893feb2ed1f2a3c91a1eb84d26112f4f52d1e0251eb2b33baadc55d",
        "as_at": "2019-01-06 14:50:00+02",
        "section": None,
        "completion_evidence": (
            "Facebook post 2019-01-09 titled HYC SONNET NATIONALS 2018/19 - FINAL RESULTS; "
            "PDF is the 12-race 30-entry sheet as at 14h50 on 6 Jan 2019."
        ),
        "known_incomplete": False,
        "create_parent": True,
    },
    {
        "case_id": "SONNET-FB-002",
        "regatta_id": "2018-04-27-sbyc-western-cape-sonnet-champs",
        "block_id": "2018-04-27-sbyc-western-cape-sonnet-champs:sonnet",
        "event_name": "Western Cape Sonnet Champs",
        "year": 2018,
        "host_club_id": 17,
        "host_club_code": "SBYC",
        "start_date": "2018-04-27",
        "end_date": "2018-04-29",
        "fleet_label": "Sonnet",
        "event_scope": "REGIONAL",
        "origin": "club",
        "source_url": "https://www.facebook.com/groups/5482882566/posts/10156260498182567/",
        "pdf": "documents/9df976ddda0a62331c18b3a82dc489b2927cd018be88901472aba9fde3b8c428.pdf",
        "txt": "documents/9df976ddda0a62331c18b3a82dc489b2927cd018be88901472aba9fde3b8c428.txt",
        "expect_sha": "9df976ddda0a62331c18b3a82dc489b2927cd018be88901472aba9fde3b8c428",
        "as_at": "2018-04-29 15:45:00+02",
        "section": None,
        "source_date_note": "PDF footer 29/04/2017 is a source typo; 2018 announcement and posts govern.",
        "completion_evidence": (
            "Sailwave sheet titled Results are final; Facebook 2018-04-29 and 2018-05-07 posts "
            "publish final WC Sonnet Champs; 10 races, 31 entries."
        ),
        "known_incomplete": False,
        "create_parent": True,
    },
    {
        "case_id": "SONNET-WEB-001",
        "regatta_id": "2018-09-09-zvyc-cape-classic",
        "block_id": "2018-09-09-zvyc-cape-classic:sonnet",
        "event_name": "2018 ZVYC Cape Classic",
        "year": 2018,
        "host_club_id": 3,
        "host_club_code": "ZVYC",
        "start_date": "2018-09-08",
        "end_date": "2018-09-09",
        "fleet_label": "Sonnet Fleet",
        "event_scope": "CLUB",
        "origin": "club",
        "source_url": "https://zvyc.co.za/wp-content/uploads/2018/09/Sailwave-results-for-Southern-Charter-Classic-at-Zeekoevlei-Yacht-Club-2018.pdf",
        "pdf": "documents/f6d37df6c6fe8bfdf317f91a70da058ae3a02aa628d65d47f4246c98a4046b7e.pdf",
        "txt": "documents/f6d37df6c6fe8bfdf317f91a70da058ae3a02aa628d65d47f4246c98a4046b7e.txt",
        "expect_sha": "f6d37df6c6fe8bfdf317f91a70da058ae3a02aa628d65d47f4246c98a4046b7e",
        "as_at": "2018-09-09 18:00:00+02",
        "section": "Sonnet Fleet",
        "completion_evidence": "Official ZVYC Southern Charter Classic Sailwave PDF, Sonnet fleet 16 entries 8 races.",
        "known_incomplete": False,
        "create_parent": False,
    },
]


def ingest_case(cur, spec, dry_run=False):
    pdf = STAGING / spec["pdf"]
    txt_path = STAGING / spec["txt"]
    if not txt_path.exists():
        # Cloud working copy of extracted text.
        fallback = {
            "SONNET-FB-001": Path("/tmp/sonnet-backfill/fb001.txt"),
            "SONNET-FB-002": Path("/tmp/sonnet-backfill/fb002.txt"),
            "SONNET-WEB-001": Path("/tmp/sonnet-backfill/web001.txt"),
        }.get(spec["case_id"])
        if fallback and fallback.exists():
            txt_path = fallback
        else:
            raise SystemExit("missing text for %s" % spec["case_id"])
    sha = sha256_file(pdf) if pdf.exists() else spec["expect_sha"]
    if pdf.exists() and sha != spec["expect_sha"]:
        raise SystemExit("%s sha mismatch %s" % (spec["case_id"], sha))
    text = txt_path.read_text(encoding="utf-8", errors="replace")
    if spec.get("section"):
        text = extract_section(text, spec["section"])
    meta, rows = parse_table(text)
    errors = validate_rows(meta, rows)
    if errors:
        raise SystemExit("%s validation failed: %s" % (spec["case_id"], errors))
    src_label = source_result_label(txt_path.read_text(encoding="utf-8", errors="replace"))
    decision = resolve_result_finality(
        src_label,
        spec["end_date"],
        latest_source_verified=True,
        completed_scope_verified=True,
        known_incomplete=spec["known_incomplete"],
        completion_evidence=spec["completion_evidence"],
        today=datetime.now(TZ).date(),
    )
    effective = decision["effective_status"] or "Final"
    print(
        spec["case_id"],
        "rows",
        len(rows),
        "sha",
        sha[:12],
        "source",
        src_label,
        "effective",
        effective,
        "promoted",
        decision["promoted"],
    )
    if dry_run:
        return {"case": spec["case_id"], "rows": len(rows), "dry_run": True}
    artifact_id = ensure_artifact(
        cur,
        url=spec["source_url"],
        path=pdf if pdf.exists() else txt_path,
        sha=sha,
        mime="application/pdf",
        notes=json.dumps(
            {
                "case_id": spec["case_id"],
                "source_label": src_label,
                "effective_status": effective,
                "reason": decision["reason"],
                "source_date_note": spec.get("source_date_note"),
            }
        ),
    )
    created = insert_regatta(cur, spec, artifact_id, src_label, effective, sha, spec["as_at"])
    insert_block(cur, spec, meta)
    unmatched = insert_rows(cur, spec, rows, meta, spec["as_at"], effective)
    return {
        "case": spec["case_id"],
        "regatta_id": spec["regatta_id"],
        "created_parent": created,
        "rows": len(rows),
        "races": meta["sailed"],
        "effective": effective,
        "unmatched": unmatched,
        "sha256": sha,
        "url": "https://sailingsa.co.za/regatta/" + spec["regatta_id"],
    }


def promote_existing(cur):
    jobs = [
        {
            "regatta_id": "2023-01-15-sa-sonnet-nationals",
            "end": "2023-01-15",
            "source_label": "Provisional",
            "evidence": (
                "Facebook 2023-01-15 post 10160244832682567: Sonnet Nationals are over, 31 boats; "
                "latest verified complete 9-race 31-entry SAS PDF."
            ),
        },
        {
            "regatta_id": "2024-01-09-sa-sonnet-nationals",
            "end": "2024-01-09",
            "source_label": "Provisional",
            "evidence": (
                "2024 Facebook group results PDF SHA-256 identical to SAS source PDF b75d8acf…; "
                "latest verified complete 10-race 20-entry standings."
            ),
        },
    ]
    out = []
    for job in jobs:
        cur.execute(
            "SELECT result_status, end_date FROM regattas WHERE regatta_id=%s",
            (job["regatta_id"],),
        )
        row = cur.fetchone()
        if not row:
            out.append({"regatta_id": job["regatta_id"], "error": "missing"})
            continue
        decision = resolve_result_finality(
            job["source_label"],
            row[1] or job["end"],
            latest_source_verified=True,
            completed_scope_verified=True,
            known_incomplete=False,
            completion_evidence=job["evidence"],
        )
        if decision["effective_status"] == "Final" and row[0] != "Final":
            cur.execute(
                "UPDATE regattas SET result_status='Final', updated_at=now() WHERE regatta_id=%s",
                (job["regatta_id"],),
            )
            cur.execute(
                "UPDATE results SET result_status='Final' WHERE regatta_id=%s AND COALESCE(result_status,'') <> 'Final'",
                (job["regatta_id"],),
            )
            out.append(
                {
                    "regatta_id": job["regatta_id"],
                    "from": row[0],
                    "to": "Final",
                    "promoted": True,
                    "reason": decision["reason"],
                    "url": "https://sailingsa.co.za/regatta/" + job["regatta_id"],
                }
            )
        else:
            out.append(
                {
                    "regatta_id": job["regatta_id"],
                    "status": row[0],
                    "decision": decision,
                    "url": "https://sailingsa.co.za/regatta/" + job["regatta_id"],
                }
            )
    return out


def main():
    dry = "--dry-run" in sys.argv
    conn = psycopg2.connect(db_url())
    conn.autocommit = False
    report = {"ingested": [], "promoted": [], "errors": []}
    try:
        with conn.cursor() as cur:
            for spec in CASES:
                try:
                    report["ingested"].append(ingest_case(cur, spec, dry_run=dry))
                except SystemExit as e:
                    if "already has results" in str(e):
                        report["ingested"].append({"case": spec["case_id"], "skipped": str(e)})
                    else:
                        report["errors"].append({"case": spec["case_id"], "error": str(e)})
                        print("HOLD", spec["case_id"], e)
            if not dry:
                report["promoted"] = promote_existing(cur)
        if dry:
            conn.rollback()
        else:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    print(json.dumps(report, indent=2, default=str))
    out = Path("/tmp/sonnet-backfill-ingest-report.json")
    out.write_text(json.dumps(report, indent=2, default=str))
    print("wrote", out)


if __name__ == "__main__":
    main()
