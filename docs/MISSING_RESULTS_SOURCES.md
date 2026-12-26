# Missing results — Windsail, Sailwave, club pages

**Date:** 26 December 2026 (Africa/Johannesburg)

Keep past events listed as **missing**. Match a real source when it appears.
Do not invent scores. Do not 404 the event URL away.

Upcoming events may have no results. That is expected.

Canonical ingest helpers: `finalize_inserted_result` / `apply_participation_on_insert`.
Collect every scored SA sheet from Windsail, Sailwave, RCYC, GLYC (and KYC/MBSC
HTM hosted on glyc.org.za) onto SailingSA. Mark origin `sas` or `club`.
Skip ENT-only / unscored sheets. Do not invent scores.

GLYC Sailwave harvest: `sailingsa/deploy/glyc_sailwave_harvest.py`
`--mode=all --apply` (optional `--from-catalog`). Newest missing first.
Ingest only 100% accurate parses. Difficult sheets: source file + URL in
`sailingsa/deploy/data/phase2_sources/` and `phase2_queue.json` for a later pass.
Default without `--apply` is catalog only.

Windsail: `sailingsa/deploy/windsail_auto_harvest.py --apply` walks CLEAR
sids newest first. Family-only Optimist/ILCA, ENT-only, rank gaps, unmapped
classes, and assist REVIEW stay in phase 2 with HTML + URL.
RCYC Ullman image PDFs: `sailingsa/deploy/rcyc_phase2_stash.py` saves the
source PDFs for later OCR.

Index of club sheets: https://www.glyc.org.za/racing.htm (seasons 2007/08–2026/27).

## Matched and ingested this pass (GLYC Sailwave)

Calendar events that had no SailingSA results, now imported from glyc.org.za
through the participation classifier. Family-class rows (bare Optimist / ILCA)
were skipped, not invented.

| Event | Slug | Rows | Source |
|---|---|---|---|
| 2019 GLYC Interclub | `/regatta/2019-10-06-glyc-interclubregatta` | 29 | Fast + Slow HTM |
| 2021 GLYC Interclub | `/regatta/2021-10-10-glyc-interclubregatta` | 34 | Fast + Slow HTM |
| 2022 GLYC Interclub | `/regatta/2022-10-09-glyc-interclubregatta` | 26 | Fast + Slow HTM |
| 2023 GLYC Interclub | `/regatta/2023-10-08-glyc-interclubregatta` | 23 | Fast + Slow HTM |
| 2023 Eden Interschools | `/regatta/2023-04-02-glyc-eden-interschools` | 20 | High + Primary HTM |
| 2024 Eden Interschools | `/regatta/2024-03-17-glyc-eden-interschools` | 29 | High HTM (Primary mostly family-class skipped) |
| 2025 GLYC Interclub | `/regatta/2025-10-31-glyc-interclubregatta` | 42 | Fast + Slow HTM |
| 2026 GLYC Interclub Fast | `/regatta/2026-12-06-glyc-interclubregatta` | 33 | Fast HTM (no Slow sheet yet) |

2024 Interclub was already imported (55 rows). Do not duplicate.

2025/2026 Interclub dates used the October window / sheet year until a NOR
gives exact days. Slugs stay stable.

## Still listed as missing (found, not imported)

### GLYC harvest catalog

`sailingsa/deploy/data/glyc_sailwave_catalog.json`: **343** linked sheets.
**192** parse with real scores (**3805** rows). **147** fetch-fail (spaces, XLS, dead links). **4** empty tables.

KYC / MBSC sheets hosted on glyc.org.za **are ingested** with host KYC (15) or
MBSC (126), not as George Lakes. Origin is `sas` for champs/interclub/interschools,
otherwise `club`. Family Optimist → Optimist A (62), ILCA/Laser → Ilca 7 (46),
PY fallback Fast Fleet (33).

**Club trophy series still on glyc.org.za, not in SailingSA** (scored, host GLYC):
Sothebys 2025/26, NYR 2022 and 2026, Frostbite / Verhagen / Commodore / Realty
HomeNet / Kim Cup / Israelson / Bell Langvlei / Double Handed 2025–26, SA Sailing
75th 2022, plus seasons 2007/08–2021/22. Re-run:

`python3 sailingsa/deploy/glyc_sailwave_harvest.py --mode=recent --since=2007 --apply`

Calendar still without a usable sheet: Eden Interschools 2020, Steering the
Course 2023, MBSC Interschools 2025, Interclub 2020 (no HTM).

Sothebys 2026/27 Round 1 is already ingested (12 rows). Round 2/3 are upcoming.
Series parent stays listed until those rounds are sailed.

### RCYC Ullman Women’s Series

Empty shells still listed. Club PDFs exist (image/TopYacht, **no extractable
text** — pdftotext empty). Do not invent scores from those scans.

| Missing SailingSA id | Found club source |
|---|---|
| `2025-10-25-ullman-sails-womens-series-results` | https://rcyc.co.za/ladies-race-results-2025/ and `/website/wp-content/uploads/2025/10/` |
| `2026-05-23-ullman-sails-womens-series-day-1-results` | https://rcyc.co.za/23-05-2026-ullman-sails-series-day-1-results/ and `/website/wp-content/uploads/2026/05/` |
| Day-2 2026 | https://rcyc.co.za/24-10-2026-womens-series-day-2-results/ |
| Day/cruise `event_page` shells (2024–2026) | Club event URLs on the row |

### Windsail

Catalogue: **419** parse-ready; **37** already on SailingSA; **340** CLEAR; **78** REVIEW.
Never auto-ingest the catalogue.

Matched but **entry-only** (`0.0 ENT`) — keep listed, do not import as raced:

- sid **274** `2021-05-16-vlc-winter-challenge` https://www.windsail.co.za/resultsseries.php?sid=274
- sid **413** 2024 VLC Winter Challenge https://www.windsail.co.za/resultsseries.php?sid=413

Prepared SQL under `deploy/windsail_sql/2021-05-16-vlc-winter-challenge/` used
`0.0 ENT` as scores. Do **not** apply it.

Other empty past shells (HMYC Soling/505 Dec 2026, USSA 2026, Overberg, Triple
Crown, KZN/Mpumalanga regionals, Cape Classic 2025, IOM illegible, Gimco PDF,
West Coast, Tour de Vlei) have **no** Windsail CLEAR identity match yet.

## Rule

When a new Windsail / Sailwave / RCYC / GLYC sheet is published, match it to
the existing missing event (same club + dates + name). Import scores only from
that source, through the classifier. If the sheet is entries-only or
unreadable, leave the event **missing**.
