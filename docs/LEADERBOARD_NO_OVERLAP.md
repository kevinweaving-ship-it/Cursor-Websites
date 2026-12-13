# Leader boards — no overlapping text

**Never stack two values in the same pixels.** If a row is too wide for MP, ellipsis the long field. Do not let boat name run over sail number, or helm over club.

Gold compact line (dinghy / Mirror):

`medal + rank | points | sail no | club logo + abbrev | helm & crew`

## Mirror / unnamed dinghies

**No boat name** on the compact 3-row Leader Board (`#midmar-leaderboard`, `.midmar-lb-row`). Mirror sail numbers are the identity. Putting “White Lightning” next to `48530` on a nowrap MP row is how the 13 Dec 2026 overlap happened.

Boat names stay on keelboat / named-yacht boards (Hunter, Midmar, etc.) and on the full results table when that column exists.

Roundup gold 3-row (`Mirror · 26 entries`) is Rank | Helm | Crew | Club | Sail No | Nett — no boat-name column.

## CSS

- Row: `overflow: hidden`. Do not `position: absolute` rank/sail/boat on top of each other.
- Sail number, rank, points: `flex: 0 0 auto` (never shrink under the next field).
- Boat name (when present): `min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap` and a max width.
- Helm/crew: ellipsis if the row is nowrap.

Code: `sailingsa/frontend/js/midmar-leaderboard.js` (`isMirrorNats()`, `boatHtml`, `.midmar-lb-row`). Bump `?v=` on that script in `api.py` after an edit.

See also `docs/EVENT_URL_PUBLIC_RULES.md`, `docs/RESULTS_TABLE_RENDER_RULES.md`.
