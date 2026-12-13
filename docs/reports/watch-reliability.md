# Watch reliability

Simon approved the [six fixes](../plans/watch-reliability.md) together on 13 December 2026. Each uses the existing watch workflow or runner. The feature branch starts at the merged Heimstaden commit `7614474`. BF research downloads run in a separate process and directory.

## Verification

The full local check passed on the combined branch. Ruff verified 109 files, pytest reported **1,065 passed**, and gitleaks passed. Offline regressions exercise shrink-before-send, all three detail selectors, setup failure → recovery → recurrence, redirected GETs, duplicate and delayed Sunday runs, and queued cancellations versus job timeouts. Review caught a delayed-backup edge case and a gap between job start and first step. Both have regression coverage.

A read-only check of the GitHub creation-time query returned the 03:07 UTC watch run on 13 December. Scheduled execution of the new code awaits merge. Sunday maintenance uses the original run creation time, with first attempts eligible through Sunday and reruns checked against their original slot. Failure detection uses the explicit job timeout when available, or a cancelled job with executed steps and at least 15 minutes on its runner.

## Evidence from saved data

- **Flag order.** Public history snapshot `9811f46` covers 26 November through 13 December at 16:07 UTC. Across 11,967 SSSB observations of 163 listing IDs, all 11,804 adjacent same-ID pairs retained identical flags. 5,733 observations had multiple flags. This sample gives no reason to change flag comparison.
- **Relistings.** Publication dates changed ten times across nine IDs. Nineteen cached snapshots confirmed eight removal-and-return events across digest boundaries. Two further republications fell within one digest interval, but the snapshots did not capture an intervening removal. A missing weekly winning-days range could not be established.
- **BF landlord conditions.** The [youth fixture](../../tests/fixtures/bf/2026-11-26-detail-202618022-ungdom.html) specifies ages 18–25 and minimum annual income of SEK 285,000. The [student fixture](../../tests/fixtures/bf/2026-11-26-detail-202619429-studentkorridor.html) requires proof of eligible studies in specified locations, with at least 15 credits per term for university studies or alternative half-time study routes. The [Bostad snabbt fixture](../../tests/fixtures/bf/2026-11-26-detail-202601471-bostad-snabbt.html) specifies disposable income after rent and which incomes applicants can combine. These are listing-specific conditions.
