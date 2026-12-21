# Förvaltaren cleanup and SBS check · 22 December 2026

Simon approved the CSV cleanup, one SBS detail check and the [dashboard plan](../plans/dashboard-sssb-history.md).

## Förvaltaren
The uniqueness test failed on 276 rows with 242 distinct year, area and room-count combinations. All 34 duplicate pairs agreed on contracts and points. Kept the December live capture over the February Wayback copy, matching the report’s latest-capture rule. Updated the input manifest. Before and after, the dashboard rows and report inputs after deduplication matched exactly, as did the level, trend and fixed-mix results.

## SBS
The 26 November Stockholm fixture labels Nekvägen 3 lgh 1103 as short-term. On 19 December the same URL showed Nekvägen 13 lgh 1305. The [single GET](evidence/M6-requests.log) confirmed the latter title and found no `korttid` in the HTML. The original flat’s contract type cannot be inferred from this page.

Keep the digest list-only. Recheck when a known short-term flat can be matched by title and URL. The URL alone is unreliable as a persistent identifier.

## Verification
`./scripts/check.sh` passed (1,464 tests, one empty-legend warning). Review added a cutoff-spanning case to the plan. No current archive row spans that boundary.

## Open for Simon
Review the dashboard plan in the next chat. Simon approved the maintenance merge on 22 December.
