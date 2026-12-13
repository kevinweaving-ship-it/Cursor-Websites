# Event + fleet header logos — left and right are the same box

Gold is the **mobile-portrait event card**: event / class logo LEFT and host club logo RIGHT are the **same size**. Copy that box on **ML, desktop, parent event URLs, and child class/fleet headers**.

Do not claim this is fixed from a CSS grep. Open the live page at **844×390 landscape**, measure both images with `getBoundingClientRect()`, and screenshot. If the host flag is taller or wider than the left logo, it is not fixed.

## The box (non-Lipton)

Applies to:

- Parent event header: `.regatta-page .header` (`.regatta-header-left-logo-img` + `.regatta-header-club-logo-img`)
- Every fleet / class child header: `.regatta-page .class-header--with-logos` (`.class-header-logo-img` + club col `img`)
- Standalone child URL `/regatta/{slug}/class-{class}` uses the same markup

| Token | Value |
| --- | --- |
| Grid | `72px minmax(0,1fr) 72px` |
| Both columns | **72×52px**, `overflow: hidden` |
| Both images | **max 72×52px**, `object-fit: contain` |

Left and right columns are the same box. A wide burgee uses the width; a square class mark uses the height. Neither side gets a 180px desktop-only size.

Do not touch `.site-header` / master nav (locked). Do not restyle Lipton (`.header--lipton`).

## Why ML exploded (13 Dec 2026)

1. `css/main.css` had `@media (min-width: 769px)` that set **only the host** to `max-height: min(34vw, 180px)` / `max-width: min(62vw, 440px)` and the fleet host to `120×160`. iPhone landscape is **~844px wide**, so that query is ML, not “desktop”.
2. That selector (`.regatta-page .header:not(.header--lipton) .regatta-header-club-logo-img`) beat the gold inline style, which lacked `.regatta-page` + `img`.
3. The 52px gold column still grew to **186px tall** because the image was 180px and the column had no `max-height`.

Never again: a host-only size at `min-width: 769px`. If you change one side, change the other to the **same numbers**. Verify ML **and** a child `/class-*` page in the browser before saying it is fixed.

## Code

- `css/main.css` / `sailingsa/frontend/css/main.css` — screen lock, no 769px host blowup
- `api.py` `_REGATTA_HEADER_LOGO_GOLD_SCREEN_CSS` (`#ssa-header-logo-gold`) after print CSS, higher specificity than `main.css`

Print compact CSS stays inside `@media print`. Never `max-width: none` on `.regatta-header-club-logo-img` for screen.

See also `docs/EVENT_URL_PUBLIC_RULES.md`.
