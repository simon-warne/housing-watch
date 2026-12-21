---
author: codex
---

# Dashboard box plots

Show the middle half of queue outcomes and the median on the existing SSSB and BF charts. Förvaltaren publishes averages only.

1. Write failing boundary tests for small groups, an exact single-rank percentile, tied values, and overlapping ranges suppressed by the privacy audit. Test the public payload as well as the renderer.
2. Publish whiskers as a pair only when both tails are supported and the existing difference guard allows the cell. Proposed conservative rule for protected data: at least ten lettings in each tail and suppress the pair if either interpolated percentile uses only a single letting. Preserve suppressed cells and the existing quartile rules.
3. Render the box, median and optional whiskers with a shared scale across compared types, accessible values and a legend. Rebuild the public aggregates through the audit. Run the full check, review the diff, and verify desktop and 375 px layouts.

## Needs your call

Use the conservative whisker rule above? This can leave smaller groups with only the quartile box.
