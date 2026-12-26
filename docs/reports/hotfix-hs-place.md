# Report: hotfix-hs-place (2026-12-26)

## Done
- **Heimstaden parses again.** Every fetch from 21 Dec 20:07 UTC failed with `ParseError(area_name)`; the last good one was 14:07 that day. One flat in Korsberga (Vetlanda) was in neither place list, and an unknown place rejects the whole page.
- Korsberga is now a known outside place.
- **New unknown towns no longer stop the source if they are far away.** Without a known area or city, a listing more than 150 km from central Stockholm by its own coordinates counts as outside. Nearer ones, and ones with missing, malformed or non-Swedish coordinates, still raise. Coordinates never overrule a known place or a conflict between area and city.
- Today's page (one GET, logged in `evidence/M6-requests.log`) is saved as `tests/fixtures/heimstaden/2026-12-26-sok-lagenhet.html.gz`: 462 listings, 17 in Stockholm County. Tests first: 6 failed with the live error, then passed.

## Decided by Simon
- Both parts of the fix (26 Dec).

## Lost
- Heimstaden's history has a gap from 21 Dec 14:07 UTC until the first good fetch after the merge.

## Known limit
- An unknown town within 150 km (e.g. near Uppsala, Nyköping or Västerås) still stops the source until it is classified. That is intended.

## Not verified
- A live run on main: after the merge, the next Heimstaden fetch should log `hs ok: 17` or so. It is in back-off (one attempt every 6 h; the last was 09:07 UTC on 26 Dec).
