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
| Of those, SAS | 36 |
| Of those, club | 154 |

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

SAS pass completed 25 Dec 2026, newest first:

- **32 SAS staged hold**, not live
- **4 SAS already on SSA**, left alone: 442, 352, 307, 291
- Sid 51 Flying Fifteen KZN Provincials was reclassified from club to SAS and staged

Already on SSA:

| sid | Why |
| --- | --- |
| 442 | Same 2023 Hobie Tiger FS Provincials, matching skippers and sails |
| 352 | 2022 75th anniversary nationals already on SSA |
| 307 | Same 2022 Freestate Dinghy Provincials, matching helms |
| 291 | Same 2021 L26 Nationals, matching boats and helms |

Club pass followed SAS, newest first. Light name/year check found no club sheet already on SSA. All **154** club sheets are staged hold, not live.

## How to continue

SAS and club staging are done. SAS batch 1 (sids 538, 489, 361, 332, 266, 211, 208, 206, 203, 182) was gated on 25 Dec 2026 and remains hold. Next work is publication only after date, host, class, identities, discard/nett checksum, and as-at all pass.

1. Read `docs/windsail_missing_register.csv`.
2. Publish SAS first, newest sid first.
3. Club publish is optional and later.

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

Current hold stage: `/root/windsail-missing-stage-20261225/`  
SAS sheets are in that folder. All 154 club sheets are in `/root/windsail-missing-stage-20261225/club/`.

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

## SAS batch 1 (newest 10) — 25 Dec 2026

Checked newest first. None of these 10 passed the full publication gate. Nothing from this batch was written live.

| sid | Event | Hold reason |
| --- | --- | --- |
| 538 | 2026 Hunter 19 FS Provincials | Dates/host/race checksum pass. Header Discards:1 but every nett equals total. No Windsail as-at time. |
| 489 | 2025 Stadt 23 FS Champs | Race dates 9–10 Aug 2025. Calendar row 907 says 19–20 Jul 2025. Discards:1 with nett=total. |
| 361 | 2023 Free State Dinghy Provincials | Mixed fleet. `Optimist` is a family class (`is_race_class=false`). Bare `Laser` has no exact class/alias. |
| 332 | 2022 SAS Northern Region Keelboat | Discards:1 with nett=total. Open Class fleet. `F1` alias exists, but discard gate fails. |
| 266 | L26 Northern Region Championship | Title says postponed. All 4 boats are DNC. No boat raced. |
| 211 | Hobie 16 Northern Region Provincials | Discards:1 with nett=total. Class label `H16` has no exact class/alias. |
| 208 | Hobie Tiger Northern Region Provincials | Discards:1 with nett=total. |
| 206 | SASNR Hobie 14 Provincials 2019 | Discards:0 and 4 races checksum internally. Class label `H14` has no exact class/alias. No as-at time. |
| 203 | 2019 Stadt 23 Nationals | Race dates 25 and 27 Oct 2019. Calendar event 110 says 26–27 Oct 2019. Discards:1 with nett=total. |
| 182 | 2019 Hunter Nationals | Header Sailed:1, but series rows have 3 score columns. Rank 1 is `0.0 ENT`. Not on SSA. |

Windsail series pages in this batch never print an as-at time. Do not invent one from the end date.

## Next action

1. SAS batch 1 is gated and still hold. Next SAS batch starts at sid 157.
2. Club: 154 staged hold.
3. Do not publish live until date, host, class, identities, discard/nett checksum, and as-at all pass. Publish SAS before club.
