# Youth Nationals 2026 — WhatsApp Event Reels

RID: `2026-12-16-ldyc-sa-sailing-youth-national-championship`

Two groups feed live media. Photos and videos only — no notices, stickers, voice or PDFs.

| Group | Status | JID |
| --- | --- | --- |
| Youth Nationals - LDYC 2026 | Member | `120363422398685299@g.us` |
| 2026 Youth Nationals ONB | Waiting for approval | bind when the sailing box is added |

`event_whatsapp_groups.media_only` is on for both rows. Ingest (`event_whatsapp_ingest.py`) and archive (`event_group_archive.js`) skip anything that is not a photo or video. Super Admin can still hide a clip on the Event Reels card.

When ONB approves the add, refresh-groups fills the empty ONB row. Do not overwrite the LDYC JID.
