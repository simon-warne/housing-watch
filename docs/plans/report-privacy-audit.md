# Privacy audit of the published report tables (plan, for Simon's approval)

## Context
The M8 review showed that two published cells over almost the same homes give single homes away: with n and quartiles for both, a difference of 1–4 listings can be solved for (n=5 and n=6 nested: the sixth value is 2·median₆ − x₃). The dashboard now passes every cell through a difference guard (`dashboard_tables.guarded_ranges`), but the history report's own ~40 tables, and the committed `bf_perflat_agg.csv` / `bf_perflat_month_agg.csv`, were never checked against each other. Two known gaps: `bf_perflat_agg` shows quartiles from 5 flats (the BF rule since 16 Dec is 10), and a year × type cell can differ from a district cell by one letting. The repo is public, so the audit finds and closes these before the dashboard grows into the public website idea.

## Scope
Only sources whose single rows must not be recoverable:
- **sssb-stats** (Svadola, unlicensed: only aggregates may be published): `sssb_level_*` (source `sssb-stats`), `sssb_win_share`, `sssb_level_month_fixed_area`, `sssb_status_*`, `sssb_within_listing`, `sssb_relisting`, `sssb_open_days`, `routes` (SSSB rows), `validity_*`, every `d_*` table with set `sssb-stats`, `dashboard_sssb_ranges`.
- **Nästet** (unlicensed): `validity_*`.
- **BF per-flat** (tenants' individual lettings with queue dates): `bf_perflat_agg`, `bf_perflat_month_agg`, `bf_level`, `bf_level_area`, `bf_trend_year_type`, `bf_trend_fixed_mix`, `bf_season_month`, `routes` (BF rows), `d_*` with set `bf`, `dashboard_bf_ranges`.

Out of scope (public already): our own watch (`data` branch), the Wayback SSSB archive, Förvaltaren's published averages, SSSB's own area averages.

## Method
1. **Tracing** (`research/analysis/trace.py`, new): a context manager that, while on, makes `agg.summarise`, `agg.win_shares`, `agg.agreement`, `features.compare`, `features.win_share` and `features.tail_share` record, for every figure they return, the table name, the cell key and the set of source row ids behind it. Off by default; output bytes unchanged (a test builds the report both ways and compares).
2. **Rebuild in tracing mode** on the Mac, from `~/Documents/Personal/Housing/history-raw`: the report (`build_report.py`), the two `bf_perflat_*agg.csv` builders (`research/history/bf_perflat.py`) and the dashboard tables (`dashboard_tables.py`).
3. **Check, per source**, with the guard's rule (`apart` in `guarded_ranges`): two published cells with quartiles or a median fail if their row sets differ by 1 to k−1 rows (k = 5 SSSB, 10 BF); a figure from fewer than k rows fails on its own. Shares and counts (`le_90`, `overtaken`) are checked the same way, since a share difference of one row can reveal whether that row was ≤ 90.
4. **Report** per table: how many cells fail and why (pair, or too small). Never print a value that could be recovered.
5. **Fix**: raise BF to 10 in both `bf_perflat_*agg.csv`; for each failing pair blank the smaller cell's figures (n stays), biggest kept first like the guard; repeat until clean; then rebuild the dashboard tables against the new report cells.
6. **Report prose**: every number `history-analysis.md` quotes from a blanked cell is reworded or replaced. A test lists the quoted numbers that must still exist in the tables.
7. Pairwise only, as in the dashboard (see open question 1).

## Tests first (made-up rows)
- Tracing returns the right row sets for a small made-up table, and the report's bytes are the same with tracing on and off.
- The checker finds a planted nested pair (n=5 inside n=6), a 5-flat BF cell, and a one-row share difference; and passes cells differing by 0 or ≥ k.
- After the fix: a test runs the checker over every committed table in scope (from saved row-set fingerprints, no raw data in git) and expects zero failures.

## Deliverables
`research/analysis/trace.py`, a checker (`research/analysis/privacy_audit.py`), updated tables and report text, `docs/reports/report-privacy-audit.md` (counts per table, before and after), evidence (red tests, check output), DECISIONS lines, STATUS.

## Open for Simon
1. **Three-way combinations**: also check A − B − C? The number of triples is large. Default: pairwise only, plus a sampled three-way check whose result goes in the report.
2. **Git history**: the old tables stay in the public history unless main is rewritten. Rewriting main is Simon's call. Default: no rewrite (the realistic risk is low: recovering a value needs the raw-table logic and gives a queue time without an address).
3. Merge waits for Simon's yes, as usual.
