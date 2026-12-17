# Dashboard: several types at once + a data note (M8.1), then plan the privacy audit

## Context
Simon looked at the live M8 dashboard (Pages on, first deploy green 17 Dec) and asked for:
1. picking several apartment types at once: decided **side by side, never pooled**, and **uncluttered** (DECISIONS 17 Dec);
2. a note on the data: which areas are included (all that each source publishes; none picked by him: his `config.yaml` areas only steer his alerts) and why the spans start in June 2026 (SSSB), 2017 (BF), 2018 (FV): decided **note only**, no older SSSB panel.
Then he asked for the privacy audit to be **planned** (not built) this session.

Work happens in `../housing-watch-analysis` on branch `dashboard-types` (from `origin/main`; the decisions are already committed there as `a41c6bc`). The digest folder was fast-forwarded (done).

## Part A: build (tests first)

### Type pickers: a compact checklist, not chips
- SSSB "Type", BF "Type" and "Size", Förvaltaren "Size" become a `<details class="pick">` dropdown: the summary shows the pick in one line ("Rum i korridor + 1 rum & pentry", or "3 types" when long), the open panel holds one checkbox per value. The filter row stays one line high, just like today; on 375 px the panel opens below. No new colours; the existing `label`/`select` styles get reused.
- At least one value stays ticked (unticking the last one is refused). Default the same as today (one type).
- **Rows when more than one is ticked:** one table, rows grouped by type with a thin subheading row per type ("1 rum & pentry"), rows within a group sorted by median as today, **one shared axis** so the types compare at a glance. With one type ticked the table looks exactly as it does now (no subheading).
- BF: groups are type × size combinations that have data ("Studentlägenhet · 1 room"). FV: groups by size.
- The "Over your max rent" and "Not shown" folds stay **one per table** (not per type), their labels become "area · type" only when more than one type is ticked.
- "Month by month" for SSSB: same grouping by type.
- Storage: the pick is saved as a JSON list under the same keys (`hw.sssb-type`, …), checked against the current values on load; an old single saved value (today's format) is still read. Anything unknown is dropped; an empty result falls back to the default.

Pure functions in `research/analysis/dashboard.js` (exported for node, like `clampRange`):
- `parsePick(saved, allowed, fallback)` → a valid non-empty list (old single value, JSON list, junk, oversized).
- `groupRows(rows, groupKey, order)` → rows in group order, each group sorted by median, with a group label; the shared axis max over all groups.
Rendering reuses `cellsBlock` / `rangeTable` (group subheading = a `tr.group` row).

### Data note (no new data)
- One short line under each section heading, data-driven from the payload:
  - SSSB: "All SSSB areas with a closed listing in these months (N). Starts June 2026: older data is not the winner's days."
  - BF: "Every municipality BF let flats in, also outside Stockholm (N). From 2017: BF queue times doubled 2010–2017 and have been level since, so earlier years mislead about today."
  - FV: "Förvaltaren's 8 Sundbyberg areas; 2018–2025 is all it publishes."
- "Sources and method" (folded) gets: "No area is picked by us: every area a source publishes is shown; use max rent and type to narrow it", the full area lists per source, and a link to the report's trend section (§4.2) for the long SSSB view.
- `dashboard.py` adds the area lists to the payload (`sssb.areas`, `bf.kommuner`, `fv.areas`), from the same cells the page already holds (nothing new is published).

### Tests first (`tests/test_dashboard.py`, made-up data; red output saved to `docs/reports/evidence/history-dashboard/tests-red-v3.txt`)
1. node: `parsePick` handles old single value, JSON list, unknown names, empty, oversized, non-string.
2. node: `groupRows` keeps the given type order, sorts by median within a group, and the shared max covers every group.
3. Page: the type pickers are checkbox lists (no `<select id="sssb-type">`), and the CSP hashes still match (existing test).
4. Payload: `sssb.areas`/`bf.kommuner`/`fv.areas` equal the areas in the cells; the page holds the note text ("No area is picked by us") and the span reasons.
5. Privacy: side by side adds no new figures: every median/quartile in the payload is still one already present in the committed tables or own cells (existing sentinel tests stay green; the guard test over committed tables unchanged).
6. Existing node tests and red-team cases still pass.

### Then
- `./scripts/check.sh` full run (output to evidence).
- Local build from a fresh `data` copy; screenshots desktop + 375 px with two SSSB types ticked; quick headless-Chrome red-team re-run of the picker cases (tampered `hw.sssb-type`, all types ticked, untick last).
- Fresh-subagent review of the diff; fix what it finds.
- Report: append a "v3 (17 Dec)" section to `docs/reports/history-dashboard.md`; STATUS updated.
- Push the branch; **merge to main waits for Simon's yes**; after merge the dashboard workflow redeploys on its own (push trigger), check the live page.

## Part B: plan the privacy audit (written, not run)
Write `docs/plans/report-privacy-audit.md` for Simon's approval in a later session. Outline:

**Scope (only sources whose rows must not be recovered):** sssb-stats and Nästet (unlicensed: only aggregates may be published) and BF per-flat (tenants' individual lettings). Our own watch, the Wayback archive and Förvaltaren's published averages are public already: out of scope.

**Method:**
1. Tracing mode in `research/analysis/agg.py`: `summarise`, `win_shares`, `agreement` and the D-session helpers record, for every published figure, the set of source row ids behind it (off by default; no effect on output bytes).
2. Rebuild the report (`build_report.py`) and the committed aggregates (`bf_perflat_agg.csv`, `bf_perflat_month_agg.csv`, the dashboard tables) in tracing mode on the Mac, from `~/Documents/Personal/Housing/history-raw`.
3. Pairwise check per source with the existing `dashboard_tables.guarded_ranges` rule (`apart`): any two published cells whose row sets differ by 1 to k−1 rows fail (k = 5 SSSB, 10 BF), plus any figure from fewer than k rows (finds `bf_perflat_agg`'s quartiles from 5 flats).
4. Report the failures per table (counts and which cells), without printing any recovered value.
5. Fix: raise BF cells to 10 in both `bf_perflat_*agg.csv`; blank the smaller cell of each failing pair (biggest kept first, like the guard); re-check until clean; regenerate the dashboard tables against the new report cells.
6. Every number the report's prose quotes from a blanked cell: reword or replace (a test lists the prose numbers that must still exist in the tables).

**Tests first:** tracing returns the right row sets on a made-up table; the checker finds a planted nested pair and a 5-flat BF cell; after the fix, a test runs the checker over every committed table and expects zero failures.

**Open for Simon at that plan:** whether to also check three-way combinations (today pairwise only); whether the git history of the old tables needs anything (they stay in the public history unless rewritten: a rewrite of main is his call; the realistic risk is low).

## Verification
- `uv run pytest -q tests/test_dashboard.py` red → green; `./scripts/check.sh` green.
- Open the built `site/index.html`: tick 2–3 SSSB types, BF types/sizes, FV sizes; check grouping, shared axis, folds, the area notes; reload keeps the pick; "Forget" resets; DevTools shows no network request.
- After merge: `gh run list -w dashboard.yml` green, the live page on iPhone Safari.
