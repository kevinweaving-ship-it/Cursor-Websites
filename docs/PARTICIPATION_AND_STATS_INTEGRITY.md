# Participation flags and shared statistics (integrity)

**Date:** 26 December 2026 (Africa/Johannesburg)  
**Canonical code:** `sailingsa/backend/participation.py`  
**Repair:** `scripts/repair_participation_flags.py`  
**Tests:** `tests/test_participation_flags.py`

This runbook is the permanent record of the 2026 database integrity repair.
Do not set `results.raced = TRUE` because `races_sailed > 0`. That column is often
the fleet or series race count, not individual participation.

## Independent baseline (live DB, 26 Dec 2026, before repair)

Confirmed on production, not taken from the GPT prompt:

| Metric | Live value | Notes |
|---|---|---|
| Regatta records | 613 | `COUNT(regattas)` |
| Calendar events | 1,379 | `COUNT(events)` |
| Result rows | 12,987 | |
| Regattas with any result row | 558 | |
| Regattas counted as sailed (`raced IS TRUE`) | 505 | dashboard ring |
| Regattas with zero result rows | 55 | |
| `raced TRUE / FALSE / NULL` | 11,289 / 341 / 1,357 | |
| Rows `races_sailed>0` and raced not TRUE | 1,646 | overlaps other buckets |
| Zero-raced-TRUE events with positive `races_sailed` | 50 | |
| Mixed raced flags in one event | 65 | GPT said 64 |
| Exclusive DNS/DNC among `raced TRUE` | 702 | matches GPT |
| Dashboard active sailors | 2,627 | helm+crew, raced, dated regatta |
| Distinct result SAS IDs (any raced flag) | 2,813 | public `/stats` sailors |
| Classes in results (not Unknown) | 188 | dashboard did **not** filter raced |
| Classes with raced TRUE | 184 | |
| Total classes | 211 | |
| Clubs | 86 | |
| Dashboard `races_raced` | 3,684 | **result-row count**, not races |
| `SUM(regatta_blocks.races_sailed)` | 7,647 | includes scheduled/unscored |
| Unique `(regatta, block, Rkey)` on raced TRUE | 6,633 | closer to real races |

GPT headline counts matched live except mixed-flag events (65 vs 64).

## Participation rules (do not guess)

`classify_result_participation(row)` is the only function that may set `raced`.

**TRUE**

- Numeric finish, including discarded `"(11.0)"`.
- DNF, RET, RAF, OCS, DSQ, BFD, UFD, TLE, SCP, ZFP, DPI, NSC, DGM, RDG/RDGa/RDGb, DNE.
- Mix of those with DNS/DNC in other races.
- Timed / elapsed / corrected / laps evidence (offshore, pursuit, handicap, distance).
- Published total/nett points when JSON `race_scores` is empty (source format without cells).

**FALSE**

- Every populated cell is DNC and/or DNS and/or ENT.
- Entries-only placeholder (empty scores, no rank, no points, no times, `races_sailed` 0).

**QUEUE (leave flag unchanged)**

- Unknown scoring codes.
- Rank or `races_sailed` without scores, times or points.
- Contradictory / incomplete records.

Do **not** infer DNC from a high numeric score with no code.

Audit tables:

- `participation_flag_audit` — every flip, old and new value.
- `participation_validation_queue` — unresolved rows, `status=OPEN`.

## Events marked complete with no direct result rows (11)

These were **not** duplicated. Classification:

| Regatta | Status | Finding |
|---|---|---|
| 2025 KZN Regionals | Final | Parent. Results in child ILCA / Dabchick / Optimist (and overlapping L26 Nationals week). |
| 2025 Mpumalanga Regional Champs | Final | Parent. Results in oppies / ILCA / dabbies children. |
| 2025 HYC Cape Classic | Final | Parent. Results in class children (Sonnet, ILCA, Mirror, Optimist, …). |
| 2024 Youth Nationals | Final | Parent. Results in class children. |
| 2024 Gimco | Final | Parent. Results in C31 / Orca children. |
| 2024 West Coast Offshore | Provisional | Parent. Results in class A/B/C/multi children. |
| 2026 Ullman Day 1 (`…-results`) | published | Duplicate slug of `…-day-1`; both have 0 result rows. Queue — source not parsed onto this id. |
| 2025 Ullman Women’s Series | published | No direct results; 2025 day shells are `event_page`. Queue. |
| 2024 Triple Crown | Provisional | No children, no results. Queue. |
| 2023 IOM Nationals (Original Illegible) | Final | Source captured, not parsed. Queue. |
| 2021 VLC Winter Challenge | Final | No children, no results. Queue. |

Repair the canonical parent; do not create another event.

## Empty `/regatta/` URLs from staging (do not publish)

Staging may insert a `regattas` row (`import_status=pending` / `result_status=event_page`) for:

* an **upcoming** calendar event that has not happened and has no entries, or
* a **past** source whose scores were never parsed.

Those rows must stay staged and hidden. Public `/regatta/{id}` is **404** until the event has entries, parsed results, or is a parent hub whose merged child fleets contain rows. Upcoming listing stays on `/events`. Do not delete the staged row.

Independent live check (26 Dec 2026): 32 upcoming 2027 pending shells, 14 past empty shells (Ullman `event_page`, Triple Crown, IOM illegible, VLC Winter, …) were returning HTTP 200 empty pages (~245 KB). Parent hubs and Sonnet Nationals (21 entries) stay public.

## Shared statistics

Identical definitions (dashboard rings and `/stats` where labelled the same):

| Name | Definition |
|---|---|
| Total regattas | `COUNT(regattas)` |
| Calendar events | `COUNT(events)` |
| Regattas sailed | distinct `regatta_id` with at least one `raced IS TRUE` row |
| Regattas without results | regattas with zero result rows (includes legitimate parents) |
| Participating / active sailors | distinct SAS IDs from helm + crew + crew2 + crew3 on raced rows of dated regattas |
| Total registered sailors | `COUNT(sas_id_personal)` |
| Classes sailed | distinct `classes.class_name` on raced rows, excluding Unknown |
| Total classes | `COUNT(classes)` |
| Races completed | **Established live formula** `_RACES_HELD_PER_EVENT`: per regatta `COALESCE(NULLIF(MAX(regatta_blocks.races_sailed),0), MAX(results.races_sailed), MAX(JSON R-keys), 0)`, then `SUM` across raced events. Counts each event once — not `COUNT(results)`, not × competitors. Multi-fleet MAX (not SUM of fleets) is the locked definition; do not silently change it. |
| Per-sailor races | unchanged: `SUM` of `race_scores` keys on that sailor’s raced rows (`docs/CLASS_PAGE_RACE_COUNT_VERIFY.md`) |

`SUM(regatta_blocks.races_sailed)` remains the admin list “race slots” figure (fleet rows) and is **not** silently replaced.

## Import pipelines (must not regress)

Every insert or publish path must call `apply_participation_on_insert` /
`finalize_inserted_result` (which classifies, stores raced, and **writes
unresolved rows to `participation_validation_queue`**). Unresolved is stored
`raced=FALSE` and queued — it must not silently disappear as FALSE.

`validate_results_publish` / `assert_can_publish_results` runs all nine checks
before Provisional/Final/published:

1. Source document checksum (`regattas.doc_hash` when `source_url` is set)  
2. Event identity / duplicate sail in one fleet  
3. SAS ID and canonical helm name  
4. Race-score format  
5. Individual participation (NULL raced, classifier mismatch, open queue)  
6. Race and discard counts  
7. Ranking / scoring checksum (unique ranks; nett vs race cells)  
8. Regatta status (no Final/Provisional with zero results and no children)  
9. DB vs public page reconciliation (orphan `block_id`)  

Failed validation blocks publish. Open queue rows block publish of **new**
imports. Historical Final parents with child results stay as-is.

API write paths **hard-fail** (HTTP 503) if the classifier module did not load.
There is no `raced = bool(scores)` fallback.

**Entries Closed** must not render on a fleet that already has completed race
results (`fleet_has_completed_races`). A later source update must not move a
completed event back to pre-event entry status.

Covered call sites (enforced by `tests/test_importer_participation_gate.py`):

- `api.py` SA-pilot INSERT — `raced_decision_for_write` + `apply_participation_on_insert`
- `api.py` `_phase3_insert_result` (entries) — classifier, not hardcoded TRUE
- `api.py` result-status PATCH — `validate_results_publish` required
- `results_ingestion_common.py` — `finalize_inserted_result` / `assert_can_publish_results`
- `sailingsa/deploy/create_2026_12_05_hyc_club_racing.py` — same helpers
- Dump generator `export_regatta_385_data.py` is not a live importer

Inspect the queue (PUBLIC SELECT, including `rea-ro`):

```
python3 scripts/list_participation_queue.py
SELECT * FROM participation_validation_queue_public WHERE status = 'OPEN';
```

## Open queue (live, 26 Dec 2026) — 44 rows

These stayed queued on purpose. Do not guess them to TRUE.

| Count | Why | Events |
|---|---|---|
| 24 | rank, no scores (`ambiguous_incomplete`) | 2026 MAC 24 Hour Challenge |
| 12 | rank + races_sailed, no scores | 2026 PNYC Club Championship |
| 2 | rank, empty scores | Howard Leoto rows (Gimco Mirror / Mirror Africans) |
| 1 | rank, 0 points, no helm | 2026-12-06 MAC TSL |
| 5 | event shells, no result rows | VLC Winter 2021, IOM Nationals illegible, Triple Crown, Ullman 2025 series shell, Ullman 2026 day-1 duplicate slug |

Grant: `GRANT ALL … TO PUBLIC` on the queue and audit tables, plus view
`participation_validation_queue_public`.

## Repair procedure (production)

1. Snapshot: `/root/backups/results_raced_YYYYMMDD.dump` plus `api.py` copy.  
2. `python3 scripts/repair_participation_flags.py --dry-run`  
3. `python3 scripts/repair_participation_flags.py --apply` (transactional, audit rows).  
4. Deploy `sailingsa/backend/participation.py` and patched stats queries.  
5. Invalidate `site_stats` / `public_stats_full_v1` caches (API restart).  
6. Verify `/admin/dashboard` rings and `/stats` participating sailors, regattas sailed, races completed.  
7. pytest `tests/test_participation_flags.py`.

Rollback of flags:

```sql
UPDATE results r
SET raced = a.old_raced
FROM participation_flag_audit a
WHERE a.result_id = r.result_id
  AND a.applied_at > :cutover;
```
