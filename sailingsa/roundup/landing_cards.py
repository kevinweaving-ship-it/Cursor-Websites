"""Repair landing upcoming-card HTML.

The first upcoming card (Youth Nationals) was baked with one extra
``</div>`` before ``.landing-event-card-hit``. HTML5 then closes
``.container``, so Cape 31 / Soling / West Coast leak out of
``#temp-landing-hero-image`` and render as an unstyled MP list.
"""

from __future__ import annotations

# Balanced cards close actions + top (two divs) then the hit link.
# The broken Youth Nationals card closes a third, unmatched, wrapper.
_TRIPLE_BEFORE_HIT = "</div></div></div><a class=\"landing-event-card-hit\""
_DOUBLE_BEFORE_HIT = "</div></div><a class=\"landing-event-card-hit\""


def repair_landing_event_card_html(html: str) -> str:
    if not html or _TRIPLE_BEFORE_HIT not in html:
        return html
    return html.replace(_TRIPLE_BEFORE_HIT, _DOUBLE_BEFORE_HIT)
