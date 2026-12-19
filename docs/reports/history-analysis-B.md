# history-analysis, session B (2026-12-16)

Questions 3–5, the full report and the private note. Plan: `docs/plans/history-analysis.md`. Report: [history-analysis.md](history-analysis.md).

## Done
- **BF monthly aggregate** `research/history/bf_perflat_month_agg.csv` (5,476 cells: let year × month × area group × type; no addresses; quartiles only from 10 flats), built by `python -m research.history.bf_perflat aggregate-month` (since the privacy audit of 17 December by `research.analysis.privacy_audit`).
- **Eight new tables, three new figures** (`season`, `within_listing`, `routes`): BF season index (year and area group held constant), SSSB vacancies by month 2007–2026, leader gaps from sssb-stats' samples (first leader, 72 … 1 h), our own growth from first to final leader, relisting within 30 days, SSSB's status line against the last leader, open days, and every route in years. Rebuild command unchanged; 26 tables, 11 figures.
- **Tests first** ([red](evidence/history-analysis-B-red.txt), [review fixes red](evidence/history-analysis-B-review-red.txt), [full check](evidence/history-analysis-B-check.txt)): 14 new tests; 1,165 pass in all.
- **Report** written in full (abstract, key findings, method, one section per question, discussion, limitations, references, appendices). Every number is from a generated table.
- **Internal review** by a fresh subagent: no number mismatches; 13 groups of cells recomputed from the raw inputs, all matched. Fixed: 4 major (an August claim in the Discussion, "the leader is the winner" overclaim, a causal "follows supply" sentence, the one-day-a-night ageing rule, now a stated lower bound) and 6 minor (a 40% claim → 30–50%, two counts now in `sssb_open_days.csv` or reworded, small-cell blanking of outcome counts, n ≥ 10 for month quartiles, the ÷ 365 label, two soft overclaims).
- **Private note** `~/Documents/Personal/Housing/_claude/history-analysis.md` (Simon's shortlist against the 2026 levels, linking to the report's sections); Housing `status.md` has a one-line pointer.

## Decided by Simon
- Nothing new this session.

## Open for Simon
1. Session C: peer review in a fresh session (ideally another model) that has not seen A or B. It reads only the report, tables and code and writes `docs/reports/history-analysis-review.md`. Then merge needs your yes.

## Not verified
- The SSSB month pattern (§4.3) and the within-listing shares rest on June–December 2026 only.
- Whether a corridor room has its own bathroom isn't in any table; the private note says so.
- sssb-stats and Nästet clones are from 12 Dec; refreshing them would extend the overlap.
