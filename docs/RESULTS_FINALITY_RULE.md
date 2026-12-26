# Result finality — source label vs published status

**Applies to every event and every source** (SAS PDF, Sailwave, Windsail, club site, Facebook/group file, image, or other authorised original). This rule is permanent. Do not treat a Sailwave/PDF heading of “Provisional” as a publication blocker.

## Rule

1. **Scoring truth** remains the original published standings. Never invent races or scores.
2. **Identity truth** remains verified SAS IDs and canonical sailor names.
3. **Source label** is whatever the document actually says (`Provisional`, including typos such as “Provisionl”, or `Final`). Store it with the artifact: URL, timestamp, SHA-256, and source-version history. Do not rewrite the file.
4. **Published `regattas.result_status`** for a **completed** event is **Final** when all of the following are true:
   - the event end date has passed (Africa/Johannesburg);
   - the latest available source is verified (checksum / archive);
   - the **completed scoring scope** is verified (all races that count, full entry list, totals/nett/ranks);
   - there is non-empty **completion evidence** (organiser post calling the attached sheet final; “event is over” with that sheet; identical SAS and group PDFs; Sailwave “results are final”; or equivalent).
5. An organiser’s post that describes an attached provisional-labelled document as the final results **is** valid evidence of finality. Do **not** require an amended PDF or an explicit Final heading.
6. **Never** promote a known incomplete snapshot: Day 1, intermediate, “one race still to go”, Saturday-only of a two-day event, or a penultimate-race sheet, merely because the event has since ended.
7. If corrected results appear later, ingest them as a **new source version**. Do not duplicate the event or overwrite the archived original.

## Display

The public status line stays:

`Results are [Provisional|Final] as at DD Month YYYY at HH:MM`

Use the **effective** status word (`Final` after a valid promotion) and the source **as at** timestamp. Do not substitute today’s date.

Tool: `sailingsa/deploy/result_finality.py` (`source_result_label`, `resolve_result_finality`). Tests: `tests/test_result_finality.py`.

## Conflicting legacy notes

Ignore older lines that store status as `P`/`F` only, or that refuse import because the sheet header says Provisional. Live `regattas.result_status` uses the full words `Provisional` and `Final`.
