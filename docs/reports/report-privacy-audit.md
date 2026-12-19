# Privacy audit of the published report tables (17–19 December 2026)

[Plan](../plans/report-privacy-audit.md) · branch `privacy-audit` · evidence: [before](evidence/privacy-audit-before.txt), [after](evidence/privacy-audit-after.txt), [red tests](evidence/privacy-audit-red.txt), [red tests after the review](evidence/privacy-audit-review-red.txt), [full check](evidence/privacy-audit-check.txt)

## Done
- **Tracing** (`research/analysis/trace.py`): every published figure from sssb-stats, Nästet and BF's per-flat lettings is tied to the exact rows behind it. Tracing is off by default. With it on, the rebuild gave byte-identical copies of all 42 committed report tables, and a test checks the same on made-up data.
- **Checker and fix** (`research/analysis/privacy_audit.py`):
  - A figure fails if it rests on fewer than k rows (5 for SSSB and Nästet, 10 for BF), or if its row set differs from another published figure's by 1 to k−1 rows.
  - Cells are kept in this order: the pre-registered confirm-step tests first, then the biggest. A failing cell keeps only its n.
  - Columns that give each other away are blanked together: a comparison's two medians and its effect, and a confirm family's Holm-adjusted values.
  - One command rebuilds the report, both BF aggregates and the dashboard tables. The dashboard's guard now gets the exact row sets the report kept, instead of hand-written groups.
  - Running `build_report` alone refuses to write the committed folder.
  - `privacy_audit.json` records every audited cell, so a test checks the committed files without the raw data.
- **BF aggregates** show quartiles only from 10 flats. They used to from 5.
- **Prose:**
  - The report's numbers are updated: the BF fixed-mix trend and its coverage, the status-line column of §4.1, and the balanced panel of §4.4. §2 explains the blanks.
  - The session reports keep the numbers they reviewed, with a pointer, and lose any blanked value they quoted.
  - Tests pin 14 headline numbers and the BF coverage to both the tables and the report.
- **Review** by a fresh subagent: no leak found in the committed tables. It found 5 gaps, now fixed test-first:
  - The two sides of a comparison were traced as one set.
  - `validity_timing` wasn't audited.
  - Holm-adjusted values could re-expose a blanked p.
  - `build_report` could bypass the blanks, and so could an audit run without `--confirm`.
  - The three-way sampler's memory grew with the square of nested cells.

| Table | Figure cells | Failing before¹ | Blanked |
|---|---|---|---|
| bf_perflat_agg | 23,166 → 14,452 | 8,714 too small, 34 pairs | 54 (and 8,714 by the rule of 10) |
| bf_perflat_month_agg | 3,071 | 2 pairs | 5 |
| bf_level / bf_level_area / bf_trend_year_type | 43 / 224 / 226 | 12 / 66 / 14 | 6 / 40 / 14 |
| sssb_level_type / _area_type / _month_type | 29 / 157 / 143 | 51 / 47 / 49 | 6 / 30 / 21 |
| sssb_within_listing | 110 | 140 | 62 |
| sssb_status_vs_leader, routes, d_area_distance | 10, 11, 24 | 39, 3, 32 | 0, 0, 0 (their partners were blanked) |
| sssb_win_share | 72 | 0 | 1 |
| d_explore² / d_win_share / d_status_lower / d_tail / d_cluster_90 | 312 / 137 / 137 / 78 / 98 | 138 / 24 / 72 / 25 / 22 | 38 / 10 / 10 / 1 / 2 |
| d_confirm / d_confirm_win_share | 28 / 20 | 1 / 0 | 0 / 1 (H2's raw win share, so that H2 stays) |
| dashboard_sssb_ranges / dashboard_bf_ranges | 492 / 7,458 | 51 / 0 | rebuilt: 507 / 7,827 cells shown |
| **All** | | **9,459** | **301 + the BF rule of 10**; after: **0** |

¹ Each failing pair is counted once, under one of its two tables. The committed tables were checked before the review fixes (9,459 failures), so the finer tracing's extra cells are counted in this column from the final run. ² Each comparison now has three traced groups: the two sides, and the rest. The dashboard shows more cells than before: exact row sets are less cautious than the old hand-written groups.

## Decided by Simon
- The plan, with its defaults: pairwise checks, a sampled three-way count, no rewrite of git history.
- **Strict rule:** all figures of one source are compared, whatever they measure. As a result the status-line and last-hour medians for most types, months and areas are blanked.
- **The new BF trend is accepted:** 42 cells instead of 79.
  - Ordinary flats: 5.6 → 11.4 → 11.7 years (was 5.5 → 11.3 → 11.8).
  - Student flats: 6.7 → 4.3 in 2021 (was 6.8 → 4.6).
  - Coverage: 19–38% of ordinary lettings (was 29–54%). The conclusions hold.
- **Confirm-step tests go first.** H2 keeps −1 day [−77, 36], and its raw win-share row shows only n.

## Open for Simon
**Decided 20 Dec 2026 (Simon, DECISIONS):** the three-way combinations wait until before any public website; counts keyed by a protected value are accepted; the pre-registration has a dated note at its end; git history stays as is.

- **Three-way combinations remain.** The sample found 1,808 of 45,931 BF triples and 103 of 51,864 SSSB triples where two cells inside a third leave 1 to k−1 of its rows. These are only counted, not fixed, as agreed.
  - Using them needs both inner sets disjoint and fully published, plus their whole distributions. That is harder than the pairwise attack, but possible for shares and counts.
  - A fix is a rule over triples and would blank many more cells. Worth deciding before the public-website idea.
- **Counts keyed by a protected value are not audited.** Examples: listings per band of final applicants in `d_relisting` and `d_cluster_90`; `no_leader` in `sssb_within_listing`. A count can show that some listings of a type fall in a band, though not which ones. Shares of exactly 0% or 100% are not checked either. Both are attribute disclosure, outside this plan.
- **The pre-registration is unchanged** (`d-hypotheses.md`). It is the record of the confirm step, so I left it alone. Two consequences:
  - It still says 104 comparisons were informative and 24 had p < 0.05, but `d_explore.csv` now withholds some of them.
  - "Corridor rooms with no lift … the interval touches 0" still hints at a blanked interval end.
- **Git history still holds the old tables** (no rewrite, your default). Merging also waits for your yes.

## Not verified
- The dashboard page wasn't opened in a browser after the rebuild; only its tests ran.
- The audit needs the raw sources, so CI can only check the committed tables against `privacy_audit.json`, not re-run the pair check.
