# Admin chrome lock — never show on public pages

**Read this before touching any Public / Super Admin (edit) / News type control, on any URL.**

Public visitors and logged-in users who are **not** a real site **admin** or **super_admin** must never see:

- `Public` / Super Admin (edit) toggle
- News type
- Live video / Feed source / Facebook clip admin fields
- any other Super Admin edit bar

This applies to **every URL type**: event `/regatta/…`, fleet child, hub, landing, roundup, club, class, sailor, `/dev1/`, query strings, hashes. Path does not grant the bar. **Session role does.**

Club admin, sailor, officer, WhatsApp-only, and anonymous sessions are not enough.

## Default is Public

Even for a logged-in admin / super_admin:

1. The bar starts **off** (Public). Do not default the checkbox on. Do not treat missing `localStorage` as edit-on.
2. In Public view, Super Admin (edit), News type, and the rest of the admin widgets are **not visible**. A tiny switch may remain so the admin can turn edit back on.
3. Super Admin (edit) + News type appear only when the toggle is **on**.

A phone screenshot that still shows Sign Up / Login must not show Super Admin (edit). If it does, the lock is broken.

## How it is enforced (do not weaken)

| Layer | Rule |
| --- | --- |
| Server (`api.py`) | Emit `#regattaSaModeWrap` and `regatta-sa-toolbar.js` only when `_session_may_see_admin_chrome(request)` is true (role `admin` / `super_admin`, or SAS `21172`). |
| CSS | `#regattaSaModeWrap` is `display:none` until `.regatta-sa-mode-wrap--ok`. Public (toggle off) hides every child except the switch. |
| JS (`regatta-sa-toolbar.js`) | Fetch `/auth/session` with credentials. If not admin / super_admin, **remove the wrap from the DOM**. Default `checked = false` unless `localStorage === '1'`. |

Never:

- `is_sa = True` without a real admin/super_admin session
- ship the toolbar HTML “hidden” only by CSS opacity
- mock Super Admin on live `/auth/session` (that mock is local-dev `public/js/api.js` only)
- show the bar because a URL is a “pilot”, “WC”, “live event”, or “special”

Hub `/blank.html` (and `blank69.html` if used): `#blankHubSaViewBar` stays `hidden` until `/auth/session` says super_admin / admin. Default view is Public.

## Related public-page rules

- Event URLs: `docs/EVENT_URL_PUBLIC_RULES.md`
- Roundup: `docs/ROUNDUP_PUBLIC_COPY_RULES.md`
- Landing / cards: `sailingsa/deploy/LIVE_EVENT_CARD_RULES.md`
