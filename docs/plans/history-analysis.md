# Plan: history-analysis

Goal: put our own data (26 Nov – today: 167 closed SSSB periods, 82 BF listings with top queue dates, 5 FV listings with top points) next to the history in `research/history/`, and answer three questions: (1) what queue time wins, per area and type, now vs. before; (2) is it trending up or down; (3) is summer harder than winter (PRD §1). Local data only: no requests to any live site.

## Steps
1. `research/analysis/` (new): one loader per source reading the public `history.sqlite` (via `scripts/fetch-data.sh`) and the history CSVs, then pure functions:
   - **SSSB:** winning days per closed period (last `top_days` before `removed_at`), by area × type group. Compared with SSSB's own 12-month averages (`sssb_area_kotid`, 2016–2025) and the archive snapshots (lower bound, flagged). Season: vacancies by month (`sssb_vacancies`, 2007–2026) and snapshot top days by month where there are enough.
   - **BF:** top-3 queue years at close for 1-room flats by stadsdel, vs. `bf_perflat_agg` median/quartiles by let year (trend 1994–2026) and let month where per-flat data allows; BF's similar-flat Q1/Q3 (`bf_ads`) as a cross-check.
   - **FV:** top points seen vs. `fv_avg_points_2018_2025` (thin: 5 listings, reported as such).
   - SBS, Heimstaden: supply counts only.
2. Public report `docs/reports/history-analysis.md`: Markdown tables, each with n and caveats; cells under 5 are shown as n only.
3. Private part: "which areas and types my days/BF date/FV points win today, and when BF becomes realistic", from the Keychain like `digest_md`, written only to `~/Documents/Personal/Housing/_claude/history-analysis.md`. Never in git or logs.

## Tests first
- Made-up SQLite/CSV fixtures: winning days = last observation of each period (relisting = two periods); month grouping across the UTC/Stockholm boundary; BF queue years from top dates; small-cell suppression.
- Same public report for two different queue-day / BF-date / FV-point inputs (like `test_public_traces_do_not_depend_on_queue_days_or_bookings`).
- Then `./scripts/check.sh`, fresh review subagent, report, branch `history-analysis` pushed; merge needs your yes.

## Needs your call
1. Tables only, no charts (no new dependency); the history dashboard stays in the backlog. Default: yes.
2. Your personal "what I can win" part goes only to the Mac file above, via the Keychain. Default: yes.
3. It's 23:00: approve now, I run it in a fresh session tomorrow. Default: yes.
