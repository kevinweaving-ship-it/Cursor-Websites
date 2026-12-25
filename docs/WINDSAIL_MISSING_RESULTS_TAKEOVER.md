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
- Batch 1 later published 9 SAS sheets live. Sid 361 then published live as Optimist A. Remaining SAS staged hold: 22.
- SAS batch 2 published 6 more sheets live. Four batch-2 sheets stayed hold. Remaining SAS staged hold: 16.
- The four batch-2 holds were later published as mixed handicap divisions. Remaining SAS staged hold: 12.
- Sid 51 Flying Fifteen KZN Provincials was reclassified from club to SAS and staged
- SAS batch 3 published 8 sheets live. Sid 77 and sid 37 stayed manual hold. Remaining SAS after that batch: 4.
- Sid 23 Tiger Nationals 2014 then went live. Sid 16 J22 Nationals was held at first because Windsail prints no host club, then published with host left blank.
- Club batch of the newest 10 published sid 561 only. The other 9 are mixed club handicap sheets with unmapped boat classes and are manual hold.
- Next 25 club sheets: 9 published live where every class already mapped. 16 stayed manual hold.
- Last club batch published 28 more sheets live where every class mapped, dates and host were on Windsail, and SSA did not already have the event. Remaining club sheets are manual hold.

Already on SSA:

| sid | Why |
| --- | --- |
| 442 | Same 2023 Hobie Tiger FS Provincials, matching skippers and sails |
| 352 | 2022 75th anniversary nationals already on SSA |
| 307 | Same 2022 Freestate Dinghy Provincials, matching helms |
| 291 | Same 2021 L26 Nationals, matching boats and helms |

Club pass followed SAS, newest first. Light name/year check found no club sheet already on SSA.

Current live / hold after the last batch on 25 Dec 2026:

| Bucket | Count |
| --- | ---: |
| SAS published live | 30 |
| SAS already on SSA | 4 |
| SAS staged hidden | 2 |
| Club published live | 39 |
| Club manual hold | 115 |

## How to continue

SAS and club staging are done. SAS batch 1 was re-gated on 25 Dec 2026 under the Windsail-truth rule. Nine sheets went live first. Sid 361 later went live after bare `Optimist` was stored as `Optimist A`. SAS batch 2 then published 6 more sheets.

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

`results_staging` exists and is currently empty. Publication gate:

- confirmed missing
- Windsail race-page dates and host/venue are the event truth
- Windsail ranks, scores, total, nett, and discard header are the result truth
- class labels mapped to an exact `classes.class_name` or `class_aliases` row
- if Windsail lists only `Optimist` with no A/B, or ILCA/Laser with no 4/6/7, keep one fleet and assign the designation that more than 50% of those sailors normally sail
- mixed Grand Slam / open divisions are divisions, not one-design fleets; keep the Windsail division and store `TIME_HANDICAP` when the header is TCF or Portsmouth
- copy the format of a previous same-name or same-type event where it fits
- add a temp race class only when nothing close already exists
- sailor IDs resolved to SAS when unique; otherwise left unmatched on purpose
- matched sailors stored with the SAS recorded name and spelling
- ranks and scores copied from the Windsail sheet
- do not invent an as-at time when Windsail does not print one

Never guess SAS IDs. Never change `api.py`, headers, or live homepage for this job.

## Access

REA on GoWifi and SailingSA is the server path. See `docs/REA_CHATGPT_ACCESS.md` and `sailingsa/deploy/SSH_LIVE.md`.

If named `ops_*` tools are missing, run:

```text
/opt/rea/ops/bin/rea-admin sailingsa -- capabilities
```

Then use only authorised verbs. Do not use Box MCP.

## SAS batch 1 (newest 10) — 25 Dec 2026

Windsail event/results are the published truth. SAS names are used when a sailor is uniquely matched. Windsail printed no as-at time, so `as_at_time` was left null.

| sid | Event | Result |
| --- | --- | --- |
| 538 | 2026 Hunter 19 FS Provincials | Live `2026-04-12-ldyc-hunter-19-fs-provincials`. 7 boats. Dates 10–12 Apr 2026 LDYC. |
| 489 | 2025 Stadt 23 FS Provincials | Live `2025-08-10-ldyc-stadt-23-fs-provincials`. 10 boats. Windsail dates 9–10 Aug 2025. |
| 361 | 2023 Free State Dinghy Provincials | Live `2023-03-18-ldyc-free-state-dinghy-provincials`. 27 boats. Race date 18 Mar 2023 LDYC. Bare Optimist stored as Optimist A because all 13 Optimist sailors normally sail A. Laser rows stored as Ilca 7 from the race-page Laser Standard label. |
| 332 | 2022 SAS Northern Region Keelboat | Live `2022-08-07-ldyc-sas-northern-region-keelboat-championships`. 15 boats, 3 fleets. |
| 266 | 2021 L26 Northern Region Championship | Live `2021-03-20-ldyc-l26-northern-region-championship`. Published Windsail sheet, all DNC. |
| 211 | 2019 Hobie 16 Northern Region Provincials | Live `2019-11-24-ldyc-hobie-16-northern-region-provincials`. `H16` maps to Hobie 16. |
| 208 | 2019 Hobie Tiger Northern Region Provincials | Live `2019-11-10-ldyc-hobie-tiger-northern-region-provincials`. Dates 9–10 Nov 2019. |
| 206 | 2019 SASNR Hobie 14 Provincials | Live `2019-11-02-ldyc-sasnr-hobie-14-provincials`. Race page class is Hobie 14. |
| 203 | 2019 Stadt 23 National Championships | Live `2019-10-27-ldyc-stadt-23-national-championships`. Windsail dates 25–27 Oct 2019. |
| 182 | 2019 Hunter Nationals | Live `2019-03-22-wyac-hunter-nationals`. Race pages R1–R3, 21–22 Mar 2019 WYAC. |

Backup before batch 1 publish: `/root/windsail-missing-stage-20261225/backup/pre_batch1_publish.sql`

Backup before sid 361 publish: `/root/windsail-missing-stage-20261225/backup/pre_sid361_publish.sql`

Unmatched on sid 361, left without a SAS ID on purpose: Robert Clark, Michael Bill, Rudolph Holm, and crew names Michael, Glen, Sandra.

## SAS batch 2 — 25 Dec 2026

Next 10 SAS sheets, newest first. Windsail dates, scores, ranks, and nett were stored as printed. `as_at_time` left null.

| sid | Event | Result |
| --- | --- | --- |
| 157 | H14 Nationals | Live `2018-09-23-ldyc-hobie-14-nationals`. 20 boats. 22–23 Sep 2018 LDYC. |
| 156 | H14 Northern Region Provincials | Live `2018-09-02-ldyc-hobie-14-northern-region-provincials`. 14 boats. 1–2 Sep 2018 LDYC. |
| 150 | 2018 Interclub Youth Keelboat Championships | Live `2018-07-29-ldyc-interclub-youth-keelboat-championships`. 5 J22s. 28–29 Jul 2018 LDYC. |
| 148 | 2018 SASNR Combined Keelboat provincials | Live `2018-08-09-ldyc-sasnr-combined-keelboat-provincials`. 39 boats, 6 fleets. 9 Aug 2018 LDYC. |
| 141 | L26 Nationals 2018 | Live `2018-05-01-ldyc-l26-nationals`. 10 boats. 27 Apr–1 May 2018 LDYC. |
| 136 | 2018 SASNR Autumn Grand Slam | Live `2018-04-21-syc-sasnr-autumn-grand-slam`. 64 boats. Mixed TCF divisions. 21 Apr 2018 SYC. |
| 118 | 2017 SASNR Summer Grand Slam | Live `2017-10-28-byc-sasnr-summer-grand-slam`. 36 boats. Portsmouth mixed divisions. 28 Oct 2017 BYC. |
| 114 | SASNR Spring Grand slam 2017 | Live `2017-09-10-ldyc-sasnr-spring-grand-slam`. 74 boats. 9–10 Sep 2017 LDYC. |
| 100 | Dolphin National Champs 2017 | Live `2017-03-18-psc-dolphin-national-champs`. 55 boats. Extra unnamed TCF divisions stored as Open Fleet 1–3. 18 Mar 2017 PSC. |
| 91 | 2016 Northern Region Hobie Tiger Provincials | Live `2016-11-05-ldyc-northern-region-hobie-tiger-provincials`. 15 boats. 5 Nov 2016 LDYC. |

Backup before batch 2 publish: `/root/windsail-missing-stage-20261225/backup/pre_batch2_publish.sql`

Backup before the four division holds were published: `/root/windsail-missing-stage-20261225/backup/pre_held_division_publish.sql`

Temp classes added only where nothing close existed: RS100, Quagga, Regatta, F30 Scape, Melges 24, J27, Hobie 23.

## SAS batch 3 — 25 Dec 2026

Next 10 SAS sheets, newest first. Too-hard sheets were left for manual later.

| sid | Event | Result |
| --- | --- | --- |
| 87 | Hobie 16 SA Nationals 2016 | Live `2016-10-20-ldyc-hobie-16-sa-nationals`. 41 boats. 20 Oct 2016 LDYC. |
| 86 | Hobie 16 NR Provincials 2016 | Live `2016-10-16-ldyc-hobie-16-nr-provincials`. 28 boats. 15–16 Oct 2016 LDYC. |
| 83 | SASNR Hobie 14 Provincials | Live `2016-09-25-ldyc-sasnr-hobie-14-provincials`. 16 boats. 24–25 Sep 2016 LDYC. |
| 77 | SASNR Spring Grand Slam 2016 | Manual hold. Series is `0.0 ENT` and race pages have no finish times. |
| 51 | Flying Fifteen KZN Provincials | Live `2015-06-14-pyc-flying-fifteen-kzn-provincials`. 8 boats. 13–14 Jun 2015 PYC. |
| 37 | 2014 SAS Youth Nationals | Manual hold. Series sheet is ENT-only. |
| 31 | KZN Youth Provincial 2014 | Live `2014-09-14-pyc-kzn-youth-provincial`. 37 boats. Bare Optimist stored as Optimist A. Hobie Dragoon added as temp class. 13–14 Sep 2014 PYC. |
| 29 | Hobie 14 Nationals 2014 | Live `2014-06-13-elyc-hobie-14-nationals`. 21 boats. Open Fleet kept as mixed Dart/Tiger. 13 Jun 2014 ELYC. |
| 25 | Ladies Hobie 16 Nationals | Live `2014-05-06-lyc-ladies-hobie-16-nationals`. 10 boats. 6 May 2014 LYC. |
| 24 | South Africa Mirror Nationals | Live `2014-05-06-tsc-south-africa-mirror-nationals`. 30 boats. 6 May 2014 TSC. |

Backup before batch 3 publish: `/root/windsail-missing-stage-20261225/backup/pre_batch3_publish.sql`

## Last SAS sheets and first club batch — 25 Dec 2026

| sid | Event | Result |
| --- | --- | --- |
| 23 | South African Tiger Nationals 2014 | Live `2014-05-06-lyc-south-african-tiger-nationals`. 19 boats. 6 May 2014 LYC. |
| 16 | J22 Nationals | Later published live as `2014-04-20-j22-nationals` with host left blank, because Windsail printed `seriesorganiser` only. |
| 561 | 2026 Youth LDYC Fun Regatta | Live `2026-08-02-ldyc-youth-fun-regatta`. 12 boats. Oppi A / Oppi B kept. 1–2 Aug 2026 LDYC. |
| 584, 566, 564, 559, 548, 546, 540, 535, 533 | Newest club sheets | Manual hold. Mixed club handicap divisions with unmapped boat classes such as Seacart, Hunter, Tornado 24m2 Spinnaker, JS9000. |

Backup before sid 23: `/root/windsail-missing-stage-20261225/backup/pre_sid23_publish.sql`

Backup before sid 561: `/root/windsail-missing-stage-20261225/backup/pre_sid561_publish.sql`

## Club batch of 25 — 25 Dec 2026

Newest remaining club sheets after sid 561. Published only where every Windsail class already mapped to a live class or alias. Mixed sheets with unmapped boat names stayed manual hold.

| sid | Event | Result |
| --- | --- | --- |
| 532 | 2026 NKS 100 Miler GP09 | Live `2026-03-07-ldyc-nks-100-miler-gp09`. 4 boats. 7 Mar 2026 LDYC. |
| 519 | 2025-6 LDYC Summer Series | Live `2025-11-30-ldyc-summer-series`. 8 boats. 30 Nov 2025 LDYC. |
| 509 | 2025 LDYC Ladies RTIR | Live `2025-12-16-ldyc-ladies-rtir`. 7 boats. 16 Dec 2025 LDYC. |
| 473 | 2025 Mint Interiors Brass Monkey Series | Live `2025-08-24-ldyc-mint-interiors-brass-monkey-series`. 7 boats. 25 May–24 Aug 2025 LDYC. |
| 465 | 2025 LDYC Round the Clubs | Live `2025-04-19-ldyc-round-the-clubs`. 12 boats. 19 Apr 2025 LDYC. |
| 457 | Margo MacKay Night Race | Live `2025-03-15-vca-margo-mackay-night-race`. 12 boats. 15 Mar 2025 VCA. |
| 453 | 2025 100 Miler LDYC GP8 | Live `2025-02-22-ldyc-100-miler-gp8`. 7 boats. 22 Feb 2025 LDYC. |
| 447 | 2024-5 Picolinos Summer Series | Live `2025-03-25-ldyc-picolinos-summer-series`. 6 boats. 15 Dec 2024–25 Mar 2025 LDYC. |
| 444 | 2024 Stadt 23 Owners Challenge | Live `2024-11-17-ldyc-stadt-23-owners-challenge`. 4 boats. Dated races 16–17 Nov 2024 LDYC. |
| 522, 521, 515, 498, 494, 478, 466, 460, 450, 446, 432, 429, 424, 416, 410, 404 | Mixed or incomplete club sheets | Manual hold. Unmapped boat classes, blank class, Laser 2, T7, or the J22 Test date order. |

Backup before this club publish: `/root/windsail-missing-stage-20261225/backup/pre_club9_publish.sql`

## Last club batch — 25 Dec 2026

Published every remaining club sheet that had mapped classes, Windsail dates, a printed host, and no SSA duplicate. Sid 122 bare Optimist went to Optimist A because 6 of 10 matched sailors usually sail A.

| sid | Event | Result |
| --- | --- | --- |
| 584 | 2026 John Lee Ultra Flag Officers Cup | Live `2026-10-10-ldyc-john-lee-ultra-flag-officers-cup`. 6 boats. 9–10 Oct 2026 LDYC. |
| 566 | 2026 LDYC Spring Series Keelers | Live `2026-10-19-ldyc-spring-series-keelers`. 8 boats. 13 Sep–19 Oct 2026 LDYC. |
| 548 | 2026 Mint Interiors Brass Monkey Series Keeler | Live `2026-08-23-ldyc-mint-interiors-brass-monkey-series-keeler`. 8 boats. 24 May–23 Aug 2026 LDYC. |
| 535 | 2026 LDYC Ancient Mariners | Live `2026-03-21-ldyc-ancient-mariners`. 9 boats. 21 Mar 2026 LDYC. |
| 349 | 2022 Ultra Round The Island | Live `2022-11-26-ldyc-ultra-round-the-island`. 6 boats. 26 Nov 2022 LDYC. |
| 325 | Texwise Brass Monkey Series | Live `2022-09-04-ldyc-texwise-brass-monkey-series`. 17 boats. 22 May–4 Sep 2022 LDYC. |
| 300 | 2021 LDYC Ladies RTIR | Live `2021-12-16-ldyc-ladies-rtir`. 7 boats. 16 Dec 2021 LDYC. |
| 297 | 2021 LDYC 100 Miler/24 HR | Live `2021-11-20-ldyc-100-miler-24-hr`. 7 boats. 20 Nov 2021 LDYC. |
| 264 | 2021 Ancient Mariners | Live `2021-03-06-ldyc-ancient-mariners`. 5 boats. 6 Mar 2021 LDYC. |
| 255 | 2020 LDYC Ladies RTIR | Live `2020-12-16-ldyc-ladies-rtir`. 5 boats. 16 Dec 2020 LDYC. |
| 253 | 2020 LDYC 100 Miler | Live `2020-12-03-ldyc-100-miler`. 4 boats. 28 Nov–3 Dec 2020 LDYC. |
| 250 | 2020 LDYC Night Race | Live `2020-10-31-ldyc-night-race`. 6 boats. 31 Oct 2020 LDYC. |
| 228 | LDYC VR Winter Series | Live `2020-05-24-ldyc-vr-winter-series`. 25 boats. 24 May 2020 LDYC. |
| 213 | 2019 LDYC Ladies Round the Island | Live `2019-12-16-ldyc-ladies-round-the-island`. 8 boats. 16 Dec 2019 LDYC. |
| 188 | 2019 LDYC Easter Warmup | Live `2019-04-19-ldyc-easter-regatta-warmup`. 7 boats. 19 Apr 2019 LDYC. |
| 159 | 2018 LDYC 100 Miler | Live `2018-10-28-ldyc-100-miler`. 7 boats. 27–28 Oct 2018 LDYC. |
| 123 | 2017 LDYC Night Race | Live `2017-12-02-ldyc-night-race`. 8 boats. 2 Dec 2017 LDYC. |
| 122 | VLC Cup 2017 | Live `2017-12-02-vlc-cup`. 37 boats. 2 Dec 2017 VLC. Optimist A. |
| 119 | 2017 LDYC 100 Miler | Live `2017-10-28-ldyc-100-miler`. 10 boats. 28 Oct 2017 LDYC. |
| 107 | 2017 LDYC Easter Regatta | Live `2017-04-18-ldyc-easter-regatta`. 11 boats. 14–18 Apr 2017 LDYC. |
| 96 | 2016 LDYC Ladies RTIR | Live `2016-12-16-ldyc-ladies-rtir`. 9 boats. 16 Dec 2016 LDYC. |
| 95 | Hobie GP 5 | Live `2016-12-04-ldyc-hobie-gp-5`. 8 boats. 3–4 Dec 2016 LDYC. |
| 94 | 2016 LDYC Night Race | Live `2016-12-04-ldyc-night-race`. 5 boats. 3–4 Dec 2016 LDYC. |
| 88 | 2016 LDYC 100 Miler | Live `2016-11-13-ldyc-100-miler`. 7 boats. 12–13 Nov 2016 LDYC. |
| 85 | Hobie GP 2 2016 | Live `2016-10-01-ldyc-hobie-gp-2`. 16 boats. 1 Oct 2016 LDYC. |
| 52 | 2015 J22 Youth Inter Club | Live `2015-06-16-tyc-j22-youth-inter-club-regatta`. 12 boats. 13–16 Jun 2015 TYC. |
| 30 | PYC Bay Winter Series 2014 | Live `2014-08-24-pyc-bay-winter-series`. 14 boats. 23–24 Aug 2014 PYC. |
| 26 | South African Hobie 14 Open Class | Live `2014-05-06-lyc-south-african-hobie-14-open-class`. 4 boats. 6 May 2014 LYC. Race 1 undated. |

Held from this last pass:

| sid | Event | Why |
| --- | --- | --- |
| 424 | 2024 J22 Test | 1 boat, and race dates run 9 Aug then 7 Aug 2024. |
| 115 other club sheets | Mixed club results | At least one boat class does not match a live class or alias. Some also still have ENT leftover rows. Sid 424 J22 Test stays hold: 1 boat and dates run 9 Aug then 7 Aug 2024. |

Backup before this last publish: `/root/windsail-missing-stage-20261225/backup/pre_rest_publish.sql`

## Minor Windsail host gap — 25 Dec 2026

Windsail printed `seriesorganiser` and no host club. Scores, ranks, and dates were complete, so both sheets went live. Stored host stays blank until the real host club is found.

| sid | Event | Result |
| --- | --- | --- |
| 16 | J22 Nationals 2014 | Live `2014-04-20-j22-nationals`. 32 boats. 18–20 Apr 2014 Vaal Dam. |
| 18 | J22 Worlds 2014 | Live `2014-05-01-j22-worlds`. 43 boats. 24 Apr–1 May 2014 Vaal Dam. |

Backup: `/root/windsail-missing-stage-20261225/backup/pre_j22_nohost_publish.sql`

Staged and hidden. These events exist. Do not publish them until another real results source is found.

| sid | Event | Known facts | Why hidden |
| --- | --- | --- | --- |
| 77 | SASNR Spring Grand Slam 2016 | 17 Sep 2016, AYC, Vaal Dam, 48 boats. Stage `/root/windsail-missing-stage-20261225/77/`. | Windsail entry list only. All `0.0 ENT`, no places or times. |
| 37 | 2014 SAS Youth Nationals | 13 Dec 2014, VLC, Vaal Dam, 88 boats. Stage `/root/windsail-missing-stage-20261225/37/`. | Windsail series unscored. Race page places blank. |

## Catch-up check — 25 Dec 2026

Windsail currently ends at sid 604. Sid 605 and above are empty.

Scored or mixed Windsail series are accounted for: already on SSA, published in this job, or held in the register. No scored series is completely absent.

Still not live:

| Bucket | Count | Why |
| --- | ---: | --- |
| SAS staged hidden | 2 | Sid 77 and sid 37. Windsail published no usable scores. |
| Club manual hold | 115 | 114 sheets still have boat class names the mapper does not accept. Sid 424 is a 1-boat J22 Test with dates 9 Aug then 7 Aug 2024. |

Frequent unmapped names include `T7`, `Nacra F20`, `H14`, `Optimist`, `Halcat 2up`, `Stadt 34 Standard Fractional`, `Laser 2`, and `ZZUnknown`. Some are close to an existing class. Some have no class on SSA.

## Auto harvest going forward

Hourly job: `/var/www/sailingsa/deploy/windsail_auto_harvest.py`
Cron: `/etc/cron.d/sailingsa_windsail_harvest` at minute 12, Africa/Johannesburg.
Log: `/var/log/sailingsa-windsail-harvest.log`
State: `/var/lib/sailingsa/windsail-harvest/state.json`

It watches Windsail sids after 604, and retries any later sid it held. It publishes only a scored sheet with dates, complete ranks, and classes that already map. Blank, entry-only, reversed dates, and unmapped classes stay held. Events already on SailingSA are left alone. Host stays blank when Windsail named no club that matches a live club. Historical holds at sid 604 and below are not retried by this job.

Dry run: `sudo -u postgres python3 /var/www/sailingsa/deploy/windsail_auto_harvest.py`
Probe one sid: `python3 /var/www/sailingsa/deploy/windsail_auto_harvest.py --probe 604`

Older discovery tools stay unused for ingest:

- `/var/www/sailingsa/deploy/windsail_catalogue_tool.py` is discovery only. It says never auto-ingest. Last catalogue file is 26 Jul 2026. No cron runs it.
- `/opt/arial-whatsapp-poc/gb_yn_windsail_sync.py` updates Youth Nationals 2026 fleets sid 599–604 only. Cron is every 3 minutes on 20–21 Dec only. Last log line is 21 Dec 2026 23:57 SAST.

## Next action

1. SAS sheets with usable Windsail scores are done. Keep sid 77 and sid 37 staged and hidden until another real results source is found.
2. J22 Nationals 2014 and J22 Worlds 2014 stay live with stored host blank until the real host is found.
3. Club cheap publishes are done. Remaining 115 club sheets need manual class review.
4. Apply the Optimist/ILCA majority-fleet rule on later sheets that print only the family name.
5. Treat later Grand Slam / open sheets as mixed handicap divisions when Windsail prints TCF or Portsmouth.

The live J22 pages currently fill a blank stored host from the most common boat club, so they show TYC. That guess is not the stored host.
