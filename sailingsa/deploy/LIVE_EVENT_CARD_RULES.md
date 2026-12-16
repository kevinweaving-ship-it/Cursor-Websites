# Live event cards — upcoming, live, ended, full results, final

**Read this before changing a homepage card, the All Regattas list, Interested, or a results sheet on a new event.** These rules are general. Do not hardcode one regatta. TSC Cape Classic only proved them.

The **All Regattas list card is the source of truth.** The landing card for the same event is that same card (same dates, entries, class row, button). Do not invent a second layout, a shorter date, or a different button on the landing page.

The homepage column is the next **4** events that have not started, soonest start date first. Do not clone a season series onto that column as Live because its `end_date` is months away. A landing live card is a race-week event (start to end **14 days or less**). Trophy Series / club series spanning months stay in All Regattas; they are not Live on the landing. Do not pin a later event above an earlier one. Each card shows the start–end date and the entries icon and count, including **0 Entries**. Do not strip that line when the count is zero. The days-to-go pill has left padding so the number is not against the pill edge. The host line is the club code, then the full club name on one line under that code, sized to fit. Do not ellipsize it to one letter and do not wrap it one word per line. Beside the roundup, show only as many cards as fit that card’s height.

Timezone for every rule below is **Africa/Johannesburg (SAST, UTC+2)**.

---

## Stages

One event moves through these stages. The button and the word on the card must match the stage. Never mix them.

| Stage | When | Button | Must not say |
|---|---|---|---|
| **Upcoming** | Start date is still in the future | Upcoming event | Live, Full Results |
| **Live** | Start date has arrived, and the live window below is still open | Live Event | Upcoming |
| **Racing** | Live window is open and the live board says RACING | Racing | Upcoming |
| **Postponed** | Live window is open and the live board says POSTPONED | Postponed | Upcoming |
| **Ended, results known** | Live window has closed and a results table exists (entries counted, or `as_at_time` set) | **Full Results** | Live, Upcoming |
| **Final** | The issued sheet is the final sheet (`result_status` final / completed) | Full Results, and the results page says Final | Live, Upcoming, Provisional |

**Upcoming is only for an event that has not started** (`start_date` > today). The moment the start date is today or earlier, it is never Upcoming again. A closed event is not an upcoming event.

The Upcoming button and days-to-go pill are always the orange `--upcoming` chrome. Do not paint a later upcoming card navy `--later` because it is more than 7 days out. POYC West Coast Cruise on the landing column is upcoming the same as Youth Nationals.

Every upcoming / list card shows a host club logo. The event-logo slot is a named Event Logo, else the sole class logo, else the host club logo. Do not leave that slot empty. Class/fleet chips still only appear when fleets are staged or sailed. Add that strip **below** the standard card chrome (logo / title / host / Upcoming), still inside the same card — do not restyle the rest of the card. Each chip is logo + `(n)` like All Regattas. Do not hide landing upcoming cards to fit the roundup column height.

**Full Results** is the closed-event button whenever results are known. That includes a provisional sheet. Provisional describes the sheet, not the button. Do not put the event back to Live or Upcoming because the sheet is still provisional.

**Final** is a results-sheet status, not a reason to change the card shape. The card is still Full Results. The results page title and status line say Final only when the source sheet is final.

Default the list button to **Full Results**. Then:

- Live Event, Racing, or Postponed only while the live window is open.
- Upcoming only when the event has not started.
- Anything that has started and whose live window is closed stays **Full Results**.

Do not treat the text `FULL RESULTS` (all capitals) as the only closed label. The button text is `Full Results`. A case-sensitive check leaves the landing card marked upcoming.

`results_cta_label` for a provisional sheet stays **PARTIAL RESULTS** on the results page. Do not change that function to say Full Results. The list button and the closed landing card say Full Results on their own.

---

## Live window

- Before the start date: not live.
- From the start date through the day **before** the last day: live **all day**, including after 18:30.
- On the **last day**: live until **18:29**. At **18:30** the event is closed.
- Any day after the end date: closed.

A multi-day event does not die at 18:30 on day one. Only the last day has the 18:30 cutoff.

After close:

- `is_live` is false.
- The card must not say Live.
- The card must not say Upcoming.
- If results are known, the button is Full Results.
- On the host club URL (`/club/{slug}`) and on `/events`, the event is a **past** event. It is not left in Upcoming or Live because `end_date` is still today. Past Events / Regattas Hosted is where it belongs, with Full Results when a results table exists. A multi-day event stays live on the days before the last day, including after 18:30. An event that has not started stays upcoming.

The clock check uses the real Johannesburg today. Do not apply 18:30 to a historical date inside a unit test, or old fixtures that are “still that day” will flip closed.

Code: `_event_in_live_window` / `_saEventLiveWindowClosed` in `api.py` and the homepage list script, and `last_day_live_has_ended` in `sailingsa/backend/event_page_seo.py`. No regatta id is special-cased.

---

## Same card on the landing page and in the list

The landing featured card is the compact landing shell. `_saMirrorLandingCards` copies dates, entries, host, button and chips from the matching All Regattas card **into that shell**. Do not `cloneNode` / `replaceChild` a list card onto the landing column, and do not prepend `data-sa-live-clone` orphans. That 4-column 96px list layout is not the landing format.

First paint in `index.html` must already be those four cards in compact chrome. Do not leave past events (USSA / Mirror) in the static slots as a fallback. Do not inject All Regattas 4-column 96px CSS onto landing cards — scope list CSS to `.sa-home-regatta-wrap`. If the static slot already matches a list card, do not rewrite its innerHTML (that flash is the double render).

That copy includes:

- Date line `28 Nov 2026 → 29 Nov 2026` (full start, arrow, full end). Not `28–29 Nov 2026`.
- Entry count.
- Host club.
- The same button for the stage above.
- The class/fleet row when more than one class has sailed.

Do not keep a second date format, a second button, or a second class row in the static hero. Do not move the club block up into the title to make room for Interested. That is what made the landing card stop matching the list.

The homepage list is `renderRegattasTable` in `js/extracted/index-script-b6cfa28521.js`. It is not `js/hub-regatta-list.js`. Editing the hub script does not change the phone list.

Extracted JS is cached for a year. After any edit, change the `?v=` on that script in `index.html`. `index.html` itself is `Cache-Control: no-store`.

---

## Classes sailed

Once a results table exists, the classes and the entry counts are known. Show them **even while the event is still live**, as soon as at least one race is scored. Do not wait for the final sheet.

- **Two or more classes:** one row inside the card, each class as its own logo with the entry count next to the logo. No “Or view results by class/fleet” label. Same row on the landing card and the list. Upcoming events show the parent total entries; do not invent per-class counts before those fleets have entries.
- **One class:** one chip beside the button. No multi-class row.
- **Upcoming staged fleets** (Event URL already has child fleet shells, even at 0 entries): show those class logos on the landing card and the list. When GPT/club adds another fleet, the row updates from the Event URL. Do not wait for a scored race.
- **No fleets staged and no results yet:** no class row.

An event logo is not a class logo. A club logo is not a class logo. Never paint the event sail on a fleet chip.

`Open`, `Open Fleet`, `Open1`, `Open2`, and `Overall` are scored fleets, not classes. Do not show the words “open fleet”. Split that shell into the classes that actually sailed, and link each chip to the fleet results page when that shell exists (`/regatta/{id}-open1`, and so on). A made-up class slug such as `…-505` 404s. Use the real fleet shell.

If the list would otherwise show no chip, or only one generic Open/Overall shell, and the results table has two or more real class names, show one chip per class. Leave an event alone when it already has two or more real named fleet chips (Fast/Slow, Class A/B/C, and a full set of class fleets). Do not flatten those into a second set of chips.

Code: `_ensure_multi_class_result_chips` and `_open_fleet_class_chips` in `api.py`, called before logos are attached. After a change, delete `/var/tmp/sailingsa_regatta_with_counts.json` and restart `sailingsa-api`. The empty-search list is cached for 120 seconds and will keep the old chips until that file is gone. `api.py` is immutable: `chattr -i`, edit, `python3 -m py_compile`, `chattr +i`, then restart.

---

## Interested

**+ Interested** is only for an event that is still open for interest: start is more than one Johannesburg day away, no Event URL fleets are staged yet, and the card still shows 0 entries.

Hide the whole Interested control (button, count, interest logos) when:

- The event has started, is live, or is about to go live (`start_date` is today or tomorrow in Johannesburg).
- Registration is already happening (entries on the card, or `entry_open` closed).
- Real Event URL classes/fleets are on the card. Those logos replace Interested.

Interest logos are not the classes that sailed. They must not cover the entry count or stand in for the class row.

Code: `interestOpen` in `js/event-interest.js`. Bump the `?v=` on `event-interest.js` and `event-interest.css` in `index.html` after an edit.

---

## Results sheets — provisional, then final

The first sheet loaded for an event is the original. Keep that file read-only (`chattr +i`) so a later correction or a final sheet cannot overwrite it. Put originals under `data/regatta-pdfs/_originals/{regatta-id}-provisional-{date}/`.

A final sheet is a **new** file. It does not replace the provisional original.

While the sheet is provisional:

- The results page says Provisional.
- The live window still closes at 18:30 on the last day.
- The card button is Full Results, not Live and not Upcoming.

When a final sheet is issued and `result_status` is final:

- The results page says Final.
- The card stays Full Results.
- It still must not say Live or Upcoming.

Do not write scraped or replacement results straight over the live rows for a sheet that is already locked. Stage the new sheet, keep the original, then publish the final as its own update.

---

## New event checklist

1. Dates are real start and end, Johannesburg. No hardcoded id to force Live or Upcoming.
2. Before start: Upcoming, Interested shown, no class row.
3. During the event, before 18:30 on the last day: Live (or Racing / Postponed). Interested hidden. Class row shown as soon as one race is scored and two or more classes have results.
4. At 18:30 on the last day, or any later day: not Live, not Upcoming. Full Results if any results exist.
5. Landing card matches the list card after refresh. Bump the list-script `?v=` if the renderer changed.
6. Provisional original is read-only. Final arrives as a new sheet and flips the page to Final, not the card back to Live.
