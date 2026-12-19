# history-analysis, session A (2026-12-15)

Loaders, aggregation functions, generated tables and figures for questions 1 (level), 2 (trend) and 6 (validity). No prose report yet: that is session B. Plan: `docs/plans/history-analysis.md`.

## Done
- **Code** in `research/analysis/`: `load.py` (our `history.sqlite`, the history CSVs, sssb-stats, Nästet and BF per-flat read in place), `agg.py` (pure functions), `build_report.py` (18 tables), `figures.py` (8 SVG figures). One command rebuilds everything (docstring of `build_report.py`); two builds give identical bytes.
- **Output** in [`history-analysis/`](history-analysis/): `tables/*.csv`, `figures/*.svg`, and `inputs.csv` (every input with its commit or SHA-256, date range and row count). Our own data is frozen at `data` commit 588d89a (26 Nov–15 Dec, 12,482 observations).
- **Tests first** ([red](evidence/history-analysis-A-red.txt), [full check](evidence/history-analysis-A-check.txt)): 75 new tests on made-up data, covering every item in the plan's list; 1,151 pass in all. The public output is byte-identical for two sets of private values, the analysis code has no route to them (no environment, Keychain, process or socket), and no address, objektNr or single flat's queue time reaches a table or figure.
- **Review** by a fresh subagent, which recomputed 31 table cells from the raw inputs: 3 major and 10 minor findings, all fixed, tests first where a number changed. The main ones: relisted flats were missing from the validity pairs (now joined on objektNr + publication date: 135 pairs, not 126); the 2007–2026 archive series had no mix held constant (now also a fixed-area index over five periods, and the figure says it is no trend estimate on its own); one English type name was mapped wrong; queue years were rounded twice; three figure titles or n promised more than was plotted.

## What the tables show (for session B to write up, each with its limits)
- **SSSB level, Jun–Dec 2026** (sssb-stats, leader's days in the last sample before the deadline): corridor room median 171 days (middle half 91–352, n 1,195), 1 rum & pentry 721 (455–1,029, n 634), 1 rum & kök 148 (90–344, n 494). The measure matters: only samples within 1 h of the deadline give 136 / 693 / 100, and SSSB's status line after the deadline 152 / – / 122 (the studio figure withheld by the privacy audit of 17 December). Our own 26 Nov–15 Dec: 207 (n 75) / 878 (n 29) / 179 (n 42).
- **SSSB trend:** SSSB's own 12-month averages fell for corridor rooms between 2018–20 and 2021 (Kungshamra 334 → 198 days, Lappkärrsberget 288 → 190) and have stayed near 200 since. In the archived listings (leader's days at the last capture, an unknown time before the deadline) the corridor-room index over the same 8 areas goes 517 (2007–10) → 527 → 318 → 242 → 168 (2023–26), n 238–459 per period; season is not held constant there.
- **BF trend:** the median queue time for an ordinary flat fell from 10.1 years (2019) to 8.0 (2026, n 10,874), but in the 79 area × rooms cells let every year since 2010 it stayed at 11.3–11.8 years (since the privacy audit of 17 December: 42 cells, 11.2–11.7): the fall comes from what is let, not from shorter queues. Student flats: 4.4 years in 2026 (n 3,125), student corridor rooms 1.7 (n 141).
- **FV:** average points for 1 room 4,704 (2018, 37 contracts) → 3,969 (2025, 92 contracts).
- **Validity (deadlines 27 Nov–10 Dec):** our final leader days equal Nästet's for 129 of 133 listings, and sssb-stats' for 21 of the 24 it sampled within 1 h of the deadline. sssb-stats' last sample in this window was a median 12 h before the deadline, so over all 135 only 48 match (50 differ by the one day a leader gains overnight). Against SSSB's status line after the deadline 94 of 134 match; in 25 ours is more than 30 days higher, in 8 more than 30 lower.

## Decided by Simon
- Nothing new this session (plan approved 15 Dec).

## Open for Simon
1. Nothing needs you before session B.

## Not verified / for session B
- The leader at the deadline is not always the person who gets the room: the status line after the deadline is more than 30 days below our last value in 25 of 134 listings. It is not the winner's days either (when it was read is not stored). Session B's question 4 should look at this before the report states what "wins".
- Our own level covers three weeks; sssb-stats' final sample is often hours old (1,403 of 2,845 within 1 h, none in December), and the share varies by month, so the "within 1 h" measure is mixed up with season. The pooled Jun–Dec level is not "now": corridor rooms are 205 in December (n 48) against 171 pooled (`sssb_level_month_type.csv`). Medians exclude the listings nobody applied for (68 of 2,845).
- BF and FV figures from our own watch are thin: `bf_level_own` is the longest-queued applicant at our last detail read (not the tenant, often days before the deadline) for 38 of 1,177 closed listings, with our type names, not BF's statistics names; FV has only applicant counts. The BF fixed-mix index starts in 2010 and covers 54% of ordinary lettings then, 29% in 2026. Förvaltaren's 2024 statistics hold only 112 contracts.
- SSSB's published figures by type (`SOURCES.md`) and the press releases are not in a table yet; session B needs them for the trend section.
- The sssb-stats and Nästet clones are from 12 Dec; refreshing them would extend the overlap to 15 Dec.
