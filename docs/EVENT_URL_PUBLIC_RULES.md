# Event URL public page — what the public may see

Canonical example: `https://sailingsa.co.za/regatta/{id}` (any slug, including live events such as `2026-12-13-ldyc-mirror-nationals`).

The event page is a **public** results + media + sponsor page. It is not an admin console and it is not a backend explainer.

## Must never appear for public / non-admin sessions

See **`docs/ADMIN_CHROME_PUBLIC_LOCK.md`**. Public | Super Admin (edit) | News type only for a real logged-in admin or super_admin, on **any** `/regatta/…` URL. Public view hides that chrome.

## Public copy

- Sailing story, results, photos, sponsor. Nothing else.
- **Never** explain how the page, card, roundup, or ingest works. Banned examples: “It stays on this URL and expands in place”, “that is why this is a Special Live Event edition”, “Results are not on the SailingSA card yet”, “It does not invent a winner”, Windsail `sid=`, “SailingSA event” source lists.
- No `<ul class="sources">` of internal endpoints.

## Results

- One class board. Do not inject a second “Live standings” board when a class board already exists.
- Compact 3-row leader snapshot when that is the gold sibling; full fleet table below.
- **Never overlap text.** Rank, points, sail, club, helm must not sit on top of each other. Ellipsis the long field; do not shrink two fields into the same pixels. See **`docs/LEADERBOARD_NO_OVERLAP.md`**.
- **Mirror compact leader board:** no boat name. Standard dinghy line is rank | points | sail no | club | helm (& crew). Boat names belong on keelboat / named-yacht boards, not Mirrors.
- Status line: `Results are [Provisional|Final] as at DD Month YYYY at HH:MM` (`docs/RESULTS_HTML_STATUS_LINE_RULE.md`).

## Header logos (event vs host)

Gold is **MP**: event logo left and host logo right are the **same 72×52 box**. Same on ML, desktop, parent `/regatta/{id}` **and** child `/regatta/{id}/class-*` fleet headers. Do not let `min-width: 769px` blow only the host to 180×440 — that query is iPhone landscape. Measure both logos in the browser at 844×390 before calling it fixed. Full lock: **`docs/EVENT_HEADER_LOGO_SIZE.md`**.

## Media

- Event Reels / media card shows **all** of that event’s WhatsApp/media clips. Do not ship an empty “No media yet” card when files exist.
- Compact, 16:9, MP 390×844 first.

## Sponsors

Gold: TSC Cape Classic (`.regatta-sponsors-label` + `.regatta-sponsors-row` + `.regatta-sponsors-logo--headline`).

- Label **Sponsors** (Headline sponsor is the large logo).
- Official logo file + public sponsor URL (`/sponsors/{slug}` and/or the sponsor’s site).
- Sit at the **bottom of the results block**, same as other events — not a new invented strip, not in the admin bar.

## Locked files

Do not edit `class-results.html` / `results.html` without the user writing `override lock`. Do not touch the master header. Do not clobber live `api.py`.
