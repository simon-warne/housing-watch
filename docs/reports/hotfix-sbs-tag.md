# Report: hotfix-sbs-parse (2026-12-19)

## Done
- **SBS parses again.** Every SBS fetch from 15 Dec 18:07 UTC failed with `ParseError(tag)` (14 in a row; the last good one was 12:07 that day). SBS dropped its "Studentbostad" and "Korttidkontrakt – Student" type tags, so 7 of the 11 Stockholm cards had none. Only "Student & Ungdom" is left. Nothing else on the cards changed.
- A card with no tag now reads as `tag=""`. Still strict: two tags, an empty tag, or a tag with nested markup raise `ParseError`. No schema change (`sbs_listings.tag` stays `NOT NULL` and holds "").
- Today's page (one GET via `sbs_get`, logged in `evidence/M6-requests.log`) is saved as `tests/fixtures/sbs/2026-12-19-lediga-stockholm-no-tag.html`. Tests first: the new fixture test failed with the live error, then passed. `check.sh` green, 1,344 tests.

## Decided by Simon
- Fix the parser (19 Dec).

## Decided by Claude (reversible)
- A missing tag reads as "" rather than `None`: no history schema change, and `short_term` stays False.

## Lost
- The "short-term" mark in the SBS digest: the list no longer shows "Korttidkontrakt", so short-term SBS flats (e.g. nekvagen-3-lgh-1103) look like ordinary ones. Getting it back would need the detail pages (BACKLOG).

## Open for Simon
- Done 19 Dec: merged into main (Simon).

## Not verified
- A live run on main: after the merge, the next SBS-due run should log `sbs ok: 11` or so. SBS is in back-off (one attempt every 6 h), so it may take up to 6 h.
