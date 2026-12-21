# history-research report (2026-12-13)

Collection only: what existed before our watcher started on 26 Nov 2026, cleaned into CSVs. Analysis is a later session. Plan: `docs/plans/history-research.md`. Full catalogue, including the empty sources: `research/history/SOURCES.md`.

## Done
- **Checks:** `./scripts/check.sh` green: ruff, 1,005 passed, gitleaks over full history clean ([output](evidence/history-research-check.txt)). Every archived format got a parser with tests first, against saved Wayback pages in `tests/fixtures/history/`. No `src/` change.
- **Load:** Wayback at 1 request per 3 s, run overnight (finished 23:07 12 Dec). No requests to SSSB's live listings. 1.1 GB raw in `~/Documents/Personal/Housing/history-raw/` (not in git). Two real 404s (one SSSB 2010 page, one BF 2021 detail).
- **Tables** in `research/history/`:

| Source | Table | Rows | Range | Competition figure |
|---|---|---|---|---|
| SSSB list and detail pages | `sssb_snapshots.csv`, `sssb_listings.csv` | 8,892 / 4,216 (4,126 with top days) | 2007–2026 | top days + applicants **at capture** |
| SSSB area averages (`omrade.kotid`) | `sssb_area_kotid.csv` | 498 | 12-month periods to 2016-06 … 2025-04 | SSSB's avg/min/max winning days by area and type |
| SSSB vacancy count | `sssb_vacancies.csv` | 1,091 | Mar 2007 – Jul 2026 | — |
| BF detail pages | `bf_details.csv` | 585 (285 let with winner's queue start) | 2014–2022 | winner's queue start; years to publication (a lower bound, median 7–11 2016–20) |
| BF AllaAnnonser | `bf_ads.csv` | 14,357 | Aug 2021 – Dec 2026 | BF's Q1/Q3 for similar flats (13,879) |
| BF let last month | `bf_let.csv` | 67 | Mar 2023, Aug 2026 | exact queue years |
| BF queue by join year · histograms · headlines | `bf_active_queue.csv` · `bf_histograms.csv` · `bf_headlines.csv` | 43 dates · 66 · 122 | 2014–2026 | queue size; lettings per queue-time band |
| FV average points | `fv_avg_points_2018_2025.csv` | 242 unique (276 captured) | 2018–2025 | avg points by area and rooms |
| FV list captures | `fv_snapshots.csv`, `fv_listings.csv` | 336 / 254 | 2016–2026 | applicants at capture (lower bound) |
| Heimstaden `hose_search` | `hs_listings.csv` | 557 (27 Stockholm region) | May 2022 – Mar 2023 | none |

- **Review** by a fresh subagent: 8 findings, all fixed, tests first (`tests/test_history_builds.py`, the first tests of the build scripts):
  - FV: a listing whose deadline turned into "Nu" became two rows; now one (259 → 254 listings).
  - SSSB: 33 rows repeated within one capture are dropped (8,925 → 8,892); a detail page without a status line gives empty applicants, not 0 (16 rows).
  - SSSB: new column `hours_to_deadline`, reading Wayback's UTC timestamp against SSSB's Stockholm-time deadline.
  - BF: `winner_queue_years` is renamed `winner_years_at_publish` and documented as a lower bound.
  - Report: deadline figures and the vacancy range corrected; two 2012 fixtures had their JSF `ViewState` redacted.
- **BF per-flat statistics (added 15 Dec):** full pull 13–14 Dec, 28,218 pages, no refusals. Every page is present, and each year × band holds exactly BF's total (280,454 rows). 280,440 flats remain after dropping 14 identical rows. `research/history/bf_perflat_agg.csv` has 25,624 cells (let year × kommun × stadsdel × rooms × type; median and quartile queue years, median rent; cells under 5 flats keep only n). Per-flat rows stay outside git.
- **Other people's collectors** (`research/history/repos.md`): sssb-stats has final leader days for 2,845 SSSB listings since 10 Jun 2026 (corridor-room median 152 days); Nästet agrees with it (353 of 484 identical, median diff 0). No licence, so only our summaries are in git.

## Decided by Simon
- Load: ~2–3k Wayback requests at 1 per 3 s; nothing from SSSB's live listings. Cleaned CSVs public in `research/history/`, raw downloads outside git.
- BF per-flat statistics API not pulled in full (~30k requests); the `pageSize` probe stays refused.
- FV "Sista anmälan: Nu" = the last day to apply is now (`days_to_deadline` 0).

## Open for Simon
1. **BF per-flat API:** pull a slice? Default: 1-room, Stockholms stad, 2015–2026; count the pages with one request first, then ask.
2. **HomeQ "Kötider"** is overwritten every quarter: snapshot it from now on (1 GET a quarter)? Default: yes, added to `BACKLOG.md` only.
3. Ask the koderik/SSSB-Data and henkejo/sssbpp authors for their 2021–24 databases? Default: no.

## Not verified / gaps
- **SSSB top days are at capture time, not the final value:** the deadline is known for only 434 snapshots (detail pages: 406 from 2026, 12 from 2025, 16 from 2019–24). Only 18 are within 24 h of it, and 18 more were taken after it. For every other snapshot the distance to the deadline is unknown, so the plan's "flag by closeness to deadline" is only partly met. The area averages (`sssb_area_kotid`) and sssb-stats are the final-value sources.
- Thin years: SSSB 2014 (1 capture), 2015–17 and 2021 (≤ 14 each); BF details stop in 2022.
- Downloaded, not parsed: SSSB annual reports 2002–13, BF yearly summaries, area-average maps, årsberättelser/Hyresmarknadsrapport PDFs, BF 2000–02 pages, HomeQ-rapporten 2023, SCB BO0406.
- The sssb-stats "1 rum & kök" median (122 days) looks low; check by area before trusting it.
