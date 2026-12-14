# Roundup public copy — gold lock

Public roundup HTML (`/sailing-roundup/issues/YYYY-MM-DD/`, landing card, Live Event Special) is **roundup + results + media**. It is not a systems note.

## Edition HTML lock (never replace)

If `/sailing-roundup/issues/YYYY-MM-DD/index.html` already exists with sailing copy, sailor names, or photos, **do not replace the file**.

Allowed on an existing edition:

- Patch new race scores into the boards already on the page
- Add new or larger media files
- Merge extra facts into Live Event `issue.json` without turning it into `Weekly Roundup`
- Refresh PDF / cards / sitemap `lastmod` and ping Google

Forbidden:

- Copy `.stage`, `/opt/sailing-roundup/public`, or a weekly renderer over a live issue
- Rebuild the page as `Weekly Roundup — YYYY-MM-DD` when Day N results are already there
- Swap Live Event Special JSON for a weekly/draft JSON
- Snapshot last-good from a thinner or nameless clone

Keep last-good. If a job would write a weekly stub over a named edition, skip the HTML write. 14 Dec 2026 06:03 SAST did that to Mirror Nationals Day 1; 7 Dec left `.thin-*` clones. That must not happen again.

Code: `sync_issue_dir` / `incoming_html_may_replace` in `sailingsa/deploy/sailing-roundup-app/live_update.py`. Google: `docs/GOOGLE_URL_NOTIFY.md`.

Gold siblings: TSC Cape Classic `2026-11-30`, False Bay `2026-11-16`. One class board (`{Class} · {n} entries`), photos, sailing copy. No “Live standings” duplicate. No laundry. **No overlapping text.** Mirror compact boards: Rank | Helm | Crew | Club | Sail No | Nett — **no boat name**. `docs/LEADERBOARD_NO_OVERLAP.md`.

## Never publish

- How the page/URL/backend works (“expands in place”, “Special Live Event edition, not a Monday-to-Sunday week”, “this story keeps the event URL”, “does not invent a winner”).
- Internal sources: `Windsail sid=…`, “SailingSA event”, `<ul class="sources">`.
- Empty leaderboard rows / a second board when `.board` already exists.
- Events that are not in the allowed live-event set (see `live_event_edition.py` `LIVE_EVENT_SLUGS`).

First-screen copy (gold `h2.edition-headline`, landing card title, `feed.json` / `latest.json` headline) is the Day N result: sailor + event + day. Never a comma-joined event-name list (“Mirror Nationals, SA Sailing Youth Nationals”). Systems notes do not belong in the excerpt/lead.

## Do publish

- Sailing sentences only (“is live…”, “starts at…”).
- Gold headline and landing title: who is leading, which event, which day.
- Hero photo of the event with the most entries, at the top of the edition lead.
- Headline Sponsor: logo + public URL (same Ziptrak/Ranmore pattern as the event page).
- Traffic / card date = Johannesburg **today** for a Live Event `updated_at`, never a future Monday folder date.

Admin chrome does not belong on roundup HTML. **`docs/ADMIN_CHROME_PUBLIC_LOCK.md`**.

Rebuild the existing issue URL in place. Do not duplicate editions.
