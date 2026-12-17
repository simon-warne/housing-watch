# M8: History dashboard (public, days typed in)

## Context
Every PRD milestone is done; Simon picked the backlog's "small history dashboard" (winning queue days per area and month) as M8 and chose a **public GitHub Pages page** with a queue-days box: what a visitor types stays in their browser, so nothing private is ever built into the page, and other SSSB/BF/FV queuers can use it too. Today the numbers sit in ~40 CSVs and a long report; the page puts the useful few in one place, refreshed weekly from our own live history.

## Step 0 (first thing after "go")
Log in `docs/DECISIONS.md`: "M8 is a public Pages dashboard; queue days typed in, kept in the visitor's browser only, never sent (Simon, 2026-12-17)"; update the PRD M8 line to match; copy this plan to `docs/plans/history-dashboard.md`. Commit.

## What the page shows
- **Header:** what it is, "unofficial, not affiliated with SSSB, BF or Förvaltaren", data as-of date, sources credited (sssb-stats and Nästet as aggregates only, as in the report), link to the research report.
- **Your position box:** SSSB queue days, BF queue start date, FV points. Kept in `localStorage`, no network calls. Each cell then gets a label: ≥ p75 "usually enough", ≥ median "about half the time", ≥ p25 "sometimes", else "rarely" (FV has only averages: above/below). Past results, not a promise: said once on the page.
- **SSSB by area × type** and **by deadline month × type:** range bar p25–p75 with a median tick and n. Two sources side by side: sssb-stats Jun–Dec 2026 (frozen table `sssb_level_area_type.csv` / `sssb_level_month_type.csv`, measure `leader_before`), and **our own watch, live** (all closures since 26 Nov, recomputed weekly from the `data` branch, so 2027 months appear as they close).
- **BF:** median queue years by kommun × rooms per type (`bf_level_area.csv`), type picker.
- **FV:** average points by area × rooms (`fv_level.csv`).
- Cells with n < 5 show only n (`agg.MIN_CELL`), as everywhere else.

## Build
- `research/analysis/dashboard.py`: `build(history, tables_dir, built_at) -> str` plus a CLI `--history --tables --out`. Own SSSB cells reuse `load.own_sssb`, `agg.listing_periods`, `agg.summarise`, `agg.stockholm_month` (the same definition as the report's `sssb_level` in `build_report.py`). No matplotlib, no secret inputs: the function takes no queue days and reads no env.
- `research/analysis/dashboard.html`: one template with inline CSS (light/dark, readable at 375 px) and ~60 lines of vanilla JS; data embedded as JSON. Read the dataviz skill before writing the bars.
- `.github/workflows/dashboard.yml`: weekly (Mon 06:13 UTC) + `workflow_dispatch` + push to main touching the dashboard files. Steps: checkout, `scripts/fetch-data.sh data`, `uv sync`, build into `site/index.html` only, `upload-pages-artifact`, `deploy-pages`. Permissions `contents: read, pages: write, id-token: write`; no secrets; no requests to any landlord.
- `watch.yml` keep-alive: also re-enable `dashboard.yml` (the old homeq pattern).

## Tests first (`tests/test_dashboard.py`, made-up history and tables)
1. Own cells match `summarise` on a made-up history; a relisting counts as its own period.
2. n < 5 → only n in the page; no quartiles leak.
3. Privacy: build with sentinel `QUEUE_DAYS`/`NTFY_TOPIC`/`BOOKED_IDS` in env → none appear; builder has no secret parameters; `dashboard.yml` has no `secrets.`.
4. No network: page holds no `fetch(`, `XMLHttpRequest`, `sendBeacon`, `<img src=http`, external script/style.
5. Same input → same bytes; as-of date and source credits present.
6. Label logic (p25/median/p75 boundaries): a tiny `node` test if node is present (CI has it), skipped otherwise.

Then the full check (`./scripts/check.sh`), a local build from a fresh `data` copy, screenshots at 375 px and desktop, a fresh-subagent review, report `docs/reports/history-dashboard.md`, tag `m8`, STATUS.

## Verification
`uv run pytest -q tests/test_dashboard.py` red → green; `./scripts/check.sh` output in the report; open the built page locally, type made-up days, check labels and that DevTools shows no network requests; after merge + Pages on, run `dashboard.yml` by hand and open the URL.

## Needs your call
1. **Pages on:** after merge you set Settings › Pages › Source: "GitHub Actions" (the first deploy fails until then). Default: you do it when you say yes to the merge.
2. **Refresh:** weekly, Monday 06:13 UTC. Default: weekly is enough for monthly medians.
3. Merging to main waits for your yes, as usual.
