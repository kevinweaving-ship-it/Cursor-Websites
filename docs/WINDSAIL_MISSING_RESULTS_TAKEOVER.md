# Windsail missing results — takeover README

Use this so Grok, GPT, or GPT+REA can continue the same job.

## Goal

Expand SailingSA events/results from Windsail.

- **SAS events are the priority.** Nationals, provincials, regionals, SAS grand slams, youth nationals.
- **Club events are optional.** Add them only if cheap. They are not must-have.
- Use the least effort. Do not deep-parse club sheets unless SAS work is done.
- Stage only events that are really missing. Do not publish live until dates, host, and identities are confirmed.

If SailingSA already has the event/results, leave it alone.

## Current state (25 Dec 2026)

Light pass of Windsail `sid=001` to `sid=604` against live `sailors_master.regattas`:

| Bucket | Count |
| --- | ---: |
| Empty / no results | 119 |
| Entry-only `0.0 ENT` | 273 |
| Scored or mixed | 212 |
| Already on SSA, left alone | 22 |
| Potential missing after name/year match | 190 |
| Of those, SAS-looking | 35 |
| Of those, club | 155 |

Register: `docs/windsail_missing_register.csv`

Newest potential missing start at sid 584 and go back to sid 1.

## SAS vs Club

Mark every row `SAS` or `CLUB`.

**SAS** if the title is a sanctioned championship:

- Nationals / National Championship
- Provincials / Provincial Championship
- Regionals / Regional Championship
- Youth Nationals
- SAS / SA Sailing / SASNR grand slam or keelboat champs
- Free State / FS / KZN / Northern Region champs

**CLUB** if it is a club series or club race:

- LDYC / NKS / DAC series, Easter, Ancient Mariners, Brass Monkey, Night Race, 100 Miler, Round the Clubs, Fun Regatta, Presidents Cup, RTIR club fleets, Commodores Cup

Windsail itself is not the SAS authority. A Windsail sheet can still be a SAS event if the championship is sanctioned.

On the live calendar, `events.source = 'sas'` and categories such as `National Championships` / `Regional Championships` support a SAS mark. Club calendar rows stay `CLUB`.

## What is already confirmed

Leave these alone. SSA already has them:

- 2026 Youth Nationals sids 599–604
- 2026 VLC Cup sid 589
- 2026 Ladies RTIR sid 575
- 2026 Mirror Nationals sid 572
- 2026 FS Youth sid 541
- 2025 Stadt 23 Nationals sid 497
- 2025 J22 Nationals sid 484
- 2025 FS Youth sid 463
- 2024 J22 Nationals sid 426
- 2024 Stadt 23 FS sid 423
- 2024 RTIR sid 394
- 2022 Ladies RTIR sid 340
- 2022 MOD Winter sid 318
- SASNR 2020/2019 sids 220, 195, 193
- 2018 Youth Nationals sid 165

Cheap SAS checks on 25 Dec 2026:

| sid | Type | Status | Why |
| --- | --- | --- | --- |
| 538 | SAS | staged hold | 2026 Hunter 19 FS Provincials. SSA has Hunter Nationals and Mpumalanga, not FS. |
| 489 | SAS | staged hold | Calendar has Stadt 23 FS Provincials 19–20 Jul 2025, but no 2025 results regatta. |
| 361 | SAS | staged hold | Calendar has Free State Dinghy Champs 18–19 Mar 2023, but no 2023 results regatta. |
| 442 | SAS | review | SSA already has 2023 Hobie Tiger FS Provincials, 8 boats. Confirm year before staging. |
| 352 | SAS | review | SSA already has 2022 75th anniversary sheets. |
| 307 | SAS | review | SSA already has 2022 Freestate Dinghy Provincials. |

Batch 1 newest 10: only **538** is SAS. The other nine are club and low priority:

584, 566, 564, 561, 559, 548, 546, 540, 535.

## How to continue

Work SAS first, newest sid first. Batches of 10 only if doing club later.

1. Read `docs/windsail_missing_register.csv`.
2. Take the next SAS rows with status `sas_queue` or `missing_confirmed`.
3. Light check live DB:
   - `regattas.event_name`, `year`, `start_date`, `source_url`, result count
   - `events.event_name`, `start_date`, `source`, `category`, `regatta_id`
4. If SSA already has that championship and year, mark `have` and stop.
5. If missing, stage only. Do not insert live `results` yet.
6. Club rows stay `P3` unless a later pass is cheap.

### Live DB

Host `102.218.215.253`, database `sailors_master`.

Useful checks:

```sql
select regatta_id, event_name, year, start_date, host_club_code, source_url,
       (select count(*) from results r where r.regatta_id = g.regatta_id) as n
from regattas g
where event_name ilike '%hunter%'
order by start_date desc;

select event_id, event_name, start_date, source, category, regatta_id
from events
where event_name ilike '%free state%'
   or event_name ilike '%provincial%'
order by start_date desc;
```

`regattas` has no `venue` column. SAS ID column is `sas_id_personal.sa_sailing_id`. Club name column is `clubs.club_fullname`.

### Windsail source

Series URL: `https://www.windsail.co.za/resultsseries.php?sid=<sid>`

Series pages usually have no race date. Get the date from:

- live `events.start_date` if the calendar row exists
- prior staging `source_index_date` / `last_linked_race_date`
- club calendar only if needed

Do not invent a date. If the date is unknown, stage with `date_unconfirmed` and do not publish.

Use `https://windsail.co.za` if `www` has a certificate mismatch. SSL verify may need to be skipped on that host.

### Staging, not live publish

Private staging only.

Existing older stage: `/root/windsail-backfill-20261220/stage/`  
That pack is hold-only. Do not upload it through club Sailwave ingest.

Current SAS hold stage: `/root/windsail-missing-stage-20261225/`  
Contains sids 538, 489, 361 only. Club sheets were not staged.

New missing SAS rows should be staged as:

- sid, title, `event_type` = `SAS` or `CLUB`
- source URL and HTML checksum
- SSA match result: `have` / `missing` / `review`
- calendar event id if one exists
- date evidence or `date_unconfirmed`

`results_staging` exists and is currently empty. Do not write live `regattas` / `results` until publication gate:

- confirmed missing
- confirmed date and host
- class labels mapped
- sailor IDs resolved or left unmatched on purpose
- checksum of ranks and scores against the Windsail sheet

Never guess SAS IDs. Never change `api.py`, headers, or live homepage for this job.

## Access

REA on GoWifi and SailingSA is the server path. See `docs/REA_CHATGPT_ACCESS.md` and `sailingsa/deploy/SSH_LIVE.md`.

If named `ops_*` tools are missing, run:

```text
/opt/rea/ops/bin/rea-admin sailingsa -- capabilities
```

Then use only authorised verbs. Do not use Box MCP.

## Next action

1. SAS sids **538**, **489**, **361** are staged hold only. Confirm dates/identities before any live publish.
2. Continue remaining `sas_queue` rows, newest first.
3. Club rows only after SAS, and only if cheap.
