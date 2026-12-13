# Heimstaden listing scope and setup messages

Proposed 13 December 2026. A listing elsewhere in Sweden should be able to change its ID format without interrupting the Stockholm digest. Stockholm listings filed under a known locality should still appear.

1. Compare the November fixture's explicit districts with its area and city fields. Check the December fixture for corroborating and conflicting labels. Keep the explicit district authoritative when present.
2. Write failing parser tests for an unfamiliar ID outside Stockholm, empty and duplicate IDs nationwide, an unfamiliar ID inside Stockholm, a changed area separator, and Stockholm localities such as Märsta and Tumba. Cover an ambiguous location and conflicting evidence. Use explicit, tested municipality or locality matches. Raise a diagnostic when the available fields cannot establish scope.
3. Update the parser and compare included listing IDs on both saved pages before and after the change. Account for each difference.
4. Add a failing setup-message test and point Heimstaden district errors to config.yaml. Run the full repository check.

## Needs your call

Default to surfacing ambiguous geography as a source error so a Stockholm listing cannot silently disappear. Approve this milestone before implementation.
