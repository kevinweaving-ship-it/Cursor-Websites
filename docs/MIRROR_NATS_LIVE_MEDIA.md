# Mirror Nationals 2026 — live media (do not break this)

**Event:** `https://sailingsa.co.za/regatta/2026-12-13-ldyc-mirror-nationals`  
**RID:** `2026-12-13-ldyc-mirror-nationals`

This page uses the shared Event Reels card (`midmar-live-media.js` + `mm-lipton-reels-card.js`). HYC club-racing / Midmar / Sonnet rules are **not** Mirror rules. Copying those sorts or gates onto this RID hides the card or hides the newest photo.

## Why the card vanished (14 Dec 2026)

Someone overwrote live `/js/midmar-live-media.js` **without** `isMirrorNats()`. Then `onMidmar()` was false, the host never mounted, and the rail disappeared even though `/api/regatta/2026-12-13-ldyc-mirror-nationals/mm-clips` still had photos.

**Never strip `isMirrorNats()` from that file.** Never deploy a shared JS copy that only knows HYC / Midmar / Dart.

Required in `js/midmar-live-media.js` (and the `sailingsa/frontend/js/` copy):

- `function isMirrorNats()` returns RID `2026-12-13-ldyc-mirror-nationals`
- `onMidmar()` includes `isMirrorNats()`
- `makeMmCard()` mounts Event Reels for Mirror, `data-mm-poll="1"`
- brand is `/artwork/Class%20Logo/Mirror-Class-Logo.png`
- Super Admin add-clip card stays off (`sa = isHycVenue() || isMirrorNats() ? null`)
- cache-bust: load `/js/mm-lipton-reels-card.js?v=mirrormm5` (bump the query if you change the file; nginx caches JS for a day)

## Newest clip is always LEFT

**Most recent `started_at` is the first thumb after the class logo. Always. Left side. No exceptions.**

Older clips sit to the right. The `›` arrow is only for older clips. The newest clip must never sit off-screen to the right so the user has to scroll to find it.

Do **not**:

- reuse HYC club-racing sort (`pinned` then `seq`) on Mirror — that parked Ziptrak on the left and shoved today’s WhatsApp photos to the right
- pin Ziptrak (or any sponsor still) as the first public clip on this RID
- auto-scroll the rail to the end
- put newest-last / RTL / `row-reverse` on this rail

Do:

- `sortVideos`: `if (isMirrorNats()) { list.sort(byRecent); return list; }` **before** `isHycClubRacing()`
- API `public_payload` for this RID: newest-first, ignore `pinned` / `seq`
- after paint / after a new clip poll: `scrollLeft = 0` (`pinRailStart`)
- poll `/api/regatta/{rid}/mm-clips` every 2s on this RID, not the Facebook live feed

## WhatsApp auto for new clips

Keep this running through 18:00 Africa/Johannesburg on **15 Dec 2026**:

| Piece | Path | Role |
| --- | --- | --- |
| Cron every 2 min | `/opt/arial-whatsapp-poc/look_mirror_class_whatsapp.py` | bind RSA Mirror Class + 2026 Mirror Nationals LDYC, history/backfill |
| Ingest `--watch` | `event-whatsapp-ingest.service` → `event_whatsapp_ingest.py` | photo/video → `mm_event_clips` on this RID |
| Groups | `27721416961-1634487911@g.us` (RSA mirror class), `120363428550172928@g.us` (2026 Mirror Nationals LDYC) | do not unbind |

Repo copy of the looker: `sailingsa/deploy/look_mirror_class_whatsapp.py`.

Do not stop the cron, skip the live window, or drop those JIDs from the allow-list. New WhatsApp media must land on the rail without a manual upload.

## Results — always check Windsail

**Canonical live results URL (do not lose this):**  
`https://www.windsail.co.za/resultsseries.php?sid=572`

Poll this on every looker run (`look_mirror_class_whatsapp.py` → `apply_mirror_windsail_572.py`). When the HTML fingerprint changes, apply:

- race scores R1…Rn from the series table
- Appendix A discards as parentheses (`"(4.0)"`, `"(27.0 DNC)"`)
- `races_sailed` / `discard_count` / `to_count` on the Mirror block
- rank, total, nett
- missing boat / helm / crew (skip empty and `Tba`; keep SAS IDs and SAS-linked names)

Do not go back to a 3-race sheet while Windsail has more races.

WhatsApp still grabs extra http(s) results URLs into `whatsapp-results-urls.json`. Those do **not** replace this Windsail source.

## When results or images update — all three surfaces (hard rule)

Same job. Do not leave one surface on the old races / old photo / old date.

| Surface | URL | Must update |
| --- | --- | --- |
| **Event URL** | `https://sailingsa.co.za/regatta/2026-12-13-ldyc-mirror-nationals` | Leader Board, sheet, Event Reels (newest clip left), scores, discards, helm/crew |
| **Roundup URL** | `https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/` | Story, board, date, photos. Keep context; no duplicate podium/hero. Do not mint a second slug |
| **Landing** (while this issue is live) | `https://sailingsa.co.za/` Weekly Roundup card | Headline, **today’s date**, hero from `feed.json` `date_line` + image |

Results change (new races, discards, helm/crew, rank) **or** better/new images → patch event URL **and** the live roundup **and** the landing card together. Script for the special: `sailingsa/deploy/update_mirror_live_roundup.py`.

## Live roundup follows results

When Windsail / live scores add races, this live special must be rebuilt in the same job as the event URL and the landing card.

After 8 races (Day 2 of 3, 1 discard, as at 14 Dec 2026 19:02 SAST):

- Grant Ekermans 11, Mark Hawksworth / Mika Malan 13, Max Malan 26
- Keep Sunday’s three-race, no-discard lead (Grant 2,1,1 for 4) as **context**, then tell Monday’s five races
- Edition lead is a one-line pointer. The Mirror article tells the story **once**. The board is the table. No second podium paragraph, no repeated hero.jpg
- Keep Day 1 photos 2–10. Add Day 2 Johan Van Dyk shots as 11.jpg (article hero) and 12.jpg. Masthead keeps the original launch hero
- Landing card date is **today** (`14 December 2026`), from `feed.json` `date_line` — not the 13 Dec Day 1 deck and not the ISO `2026-12-14` stamp
- Every event story on this issue needs **at least one hero image**. Leopard Challenge Leg 4 uses `media/2026-12-12-hbyc-leopard-challenge-leg-4-1st.jpg` (Hayden Miller and Timothy Weaving). Do not leave that block as copy-only.

## Leader Board — no boat names

This RID must not show boat names on the Leader Board (`Soul Surfer`, `Manresa 2`, etc.). Rank, nett, sail number, club, helm and crew stay. Do not strip boats on Midmar / HYC / Dart / other URLs.

- `js/midmar-leaderboard.js` `boatHtml()` returns empty when `isMirrorNats()`
- CSS hide `.midmar-lb[data-regatta-id="2026-12-13-ldyc-mirror-nationals"] .midmar-lb-boat`
- live `live_google_index._row_html` skips boat for this RID (first paint)
- Mirror page does **not** load the shared `mmlb18bottle` extra copy (api.py already injects the board script)

## Files you may touch for this RID

- `js/midmar-live-media.js` + `sailingsa/frontend/js/midmar-live-media.js`
- `js/mm-lipton-reels-card.js` + `sailingsa/frontend/js/mm-lipton-reels-card.js`
- `js/midmar-leaderboard.js` + `sailingsa/frontend/js/midmar-leaderboard.js` (boat names off)
- `sailingsa/backend/mm_clip_order.py` (newest-first contract)
- `sailingsa/deploy/look_mirror_class_whatsapp.py`
- `sailingsa/deploy/apply_mirror_windsail_572.py`
- `sailingsa/deploy/update_mirror_live_roundup.py`
- live `/sailing-roundup/issues/2026-12-14/` (HTML, issue.json, cards.json, feed.json, media)
- this README

## Files you must not touch “while fixing Mirror media”

- Sonnet 2026 URL / leaderboard / HYC cam unless the user names that URL
- locked headers / gold-header / `class-results.html` / `results.html`
- live `api.py` wholesale overwrite (Gold lock). A one-line cache-bust of `mirrormmN` on the Mirror script tag is the only api.py string this job needs.

## Verify

1. Event URL — LB / sheet / reels match the new races; first thumb after the Mirror logo is the latest `started_at`
2. Roundup URL — same races/story/date/photos; no duplicate podium or hero
3. Landing (if live) — same headline, **today’s date**, matching hero
4. Cron + ingest still active; looker log shows refresh/backfill, not “window closed” during racing
5. `python3 -m pytest tests/test_mirror_nats_live_media.py tests/test_hyc_sonnet_nats_live_cards.py -q`
