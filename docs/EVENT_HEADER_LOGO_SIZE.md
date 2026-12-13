# Event URL header logos — event and host are the same box

Gold: **mobile portrait** on `/regatta/{id}` (see the Mirror Nationals MP header). Event logo LEFT and host club logo RIGHT are the **same size**. Copy that box on **ML and desktop**. Do not invent a bigger host flag because the phone is sideways.

## The box (non-Lipton)

| Token | Value |
| --- | --- |
| Screen lock (`#ssa-header-logo-gold`, after print CSS) | Columns **72px**, both images **max 52×72px**, `object-fit: contain`, `overflow: hidden` on the columns |
| Grid (inline sheet CSS) | `minmax(0, min(22vw, 72px)) 1fr minmax(0, min(22vw, 72px))` |
| Both images | `max-height: min(14vw, 52px)`; `max-width: min(20vw, 80px)`; `object-fit: contain` |
| Landscape | Use **vh** instead of vw (`min(14vh, 52px)` / `min(20vh, 80px)` / `min(22vh, 72px)` columns) so iPhone ML (width ~844, height ~390) does not treat 22vw as a giant column |

Print compact CSS (`regatta_print_compact_css.py`) must stay inside `@media print`. Never `max-width: none` on `.regatta-header-club-logo-img` for screen. The gold screen style is injected **after** the print stylesheet so a leak cannot blow the host flag.

Left class: `.regatta-header-left-logo-img` (event / class). Right class: `.regatta-header-club-logo-img` (host). Same max-height **and** max-width. Never give the host `min(34vw, 180px)` / `min(62vw, 440px)` while the event logo stays compact.

## Why ML used to explode

MP gold lives in `@media (max-width: 768px)` and `@media (max-width: 768px) and (max-aspect-ratio: 1/1)`. iPhone landscape is **wider than 768** and wider than it is tall, so those queries **do not apply**. The default then used `max-height: min(34vw, 180px)` on `.regatta-header-club-logo-img`. A wide club flag fills that 180px box; the square event logo does not look the same. That is a bug, not a desktop enhancement.

`@media (min-width: 769px)` must **not** restyle only the host logo larger. If you change one side, change the other to the same numbers.

## Do not

- Size host from intrinsic SVG width
- Use vw-only max sizes in landscape
- Touch Lipton (`.header--lipton`) or the site master header
- Make MP larger to “match” a broken ML

Fleet `.class-header--with-logos` uses the same 72px columns and 52×80 image box.

See also `docs/EVENT_URL_PUBLIC_RULES.md`, `docs/DESIGN_MOBILE_MASTER_VS_CLASS.md`.
