# History analysis, session D2: writing up "what makes a listing cheaper" (16 Dec 2026)

## Done
- **§4.7 written** in [the report](history-analysis.md), from the D1 tables and figures only. It covers the design, the ground-floor result, the leads that did not hold, the expected nulls (as "not detected", with the bounds of each interval), and the descriptive patterns. The result is also carried into the Abstract, Key finding 8, §1 (question 7), §3 (method), §5, §6, §7 and Appendices A/B. The pre-registration is unchanged, and D2 added no confirm tests.
- **Internal review:** a fresh Sonnet 5.5 subagent reviewed the section, with [its report and point-by-point responses](history-analysis-review-D.md). It recommended minor revision: 4 major and 10 minor points, and no wrong number except one range.
- **Fixes from the review:**
  - The ground-floor result now rests on **two** independent sources: the archive (22 studios) and BF student flats. 2026 is consistent with them but not independent.
  - The nulls are worded as "not detected".
  - Adjusted p-values are also given with the registered family sizes. The code leaves untestable tests out of Holm, so these values are higher, but no verdict changes.
  - The status-line range is corrected, and so is the count for the entry rule (eight met it, six entered family N).
  - The mechanism claims are removed.
  - The figure is retitled "Ground-floor student studios…".
- **Revision check:** a second fresh subagent compared every response with the diff and recomputed the Holm values; it found no wrong numbers. It found five slips, among them a range that was still incomplete and a response that overstated. All are fixed and logged at the end of the review file.
- **Code:** one figure title (`figures.py`). Rebuilding with `--confirm` gives byte-identical tables, and the only figure that changes is `d_ground_floor.svg`.
- **Checks:** ruff, 1,206 tests and gitleaks over the full history all pass ([evidence](evidence/history-analysis-D2-check.txt)). I searched the branch history for private queue values and real unit numbers and found none. The only id-shaped string is a made-up one in a test.
- **Private note** in the Housing home (outside git). It has a new section on which listings to target: corridor rooms are chosen by area and month only; being 2nd–3rd is worth a booking; studios at Strix and Flemingsberg, ground floor first, are within reach from summer 2027.

## Decided by Simon
The D2 plan, with its defaults: a Sonnet reviewer, majors and cheap minors fixed, and the merge asked about at the end.

## Open for Simon
1. **Merge `listing-features` into main?** The branch history holds no private value, so it can be a plain fast-forward.
2. The private note suggests adding studios at Strix and Flemingsberg to the watch shortlist from about May 2027. That is your call, and a separate change.

## Not verified
- Why ground-floor studios are cheaper.
- A bootstrap that also resamples each cell's baseline (in BACKLOG).
- Whether the ground-floor effect holds at Strix specifically. It is a median across areas.
