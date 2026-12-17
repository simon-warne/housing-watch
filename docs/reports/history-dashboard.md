# M8: History dashboard (report)
17 December 2026 · [plan](../plans/history-dashboard.md) · branch `history-dashboard`

## Done
- **One public page** (`research/analysis/dashboard.py` + `dashboard.html` + `dashboard.js`), built from public inputs only: the `data` branch's `history.sqlite` and the committed analysis tables. Sections: SSSB winner days by area and by deadline month (sssb-stats Jun–Dec 2026, frozen, and our own watch, live), BF queue years by municipality × type × size (lettings 2025–2026), FV average points by area × size (2025).
- **Your position:** SSSB days, BF queue start date and FV points are typed in and kept in that browser's `localStorage` ("Forget" clears them). Each cell then says how often that would have won: "won ≥ 3 in 4" (≥ p75), "≥ 1 in 2" (≥ median), "≥ 1 in 4" (≥ p25), "< 1 in 4"; FV only above or below the average. Icon + text, never color alone.
- Own SSSB cells use the report's definition (closed listing periods, `agg.listing_periods` + `agg.summarise`). On the live data of 17 Dec they match the report's frozen own row (Nov, 1 rum & kök: 179, 161–366).
- **`dashboard.yml`:** Mon 06:13 UTC, by hand, and on pushes to main that touch the dashboard or tables. Build job `contents: read`, deploy job `pages: write, id-token: write`; no secrets; uploads only `site/`. `watch.yml`'s weekly keep-alive also re-enables it.
- **Tests first** (red: [tests-red.txt](evidence/history-dashboard/tests-red.txt)): 22 new tests. n < 5 shows only n in every source; sentinel private values never reach the page; the builder takes no private input; no network calls or external loads; names can't break out of the data block; same input gives the same bytes; the verdicts run in node; workflow rules. An existing guard (`test_the_analysis_code_has_no_way_to_private_values`) also caught the word "environment" in a docstring, which is now reworded.
- **Check:** `./scripts/check.sh` passed, 1,279 tests ([check.txt](evidence/history-dashboard/check.txt)).
- **Screenshots** (live data, made-up typed values 300 days / 2021-06-01 / 3,000 points): [desktop, dark](evidence/history-dashboard/desktop-dark.png), [desktop, light](evidence/history-dashboard/desktop-light-top.png), [375 px, dark](evidence/history-dashboard/mobile-375-dark.png). Fixed after looking: the side-by-side tables squeezed the bars and overflowed, so the sources are now stacked with a shared scale and fixed columns.

## Review
A fresh subagent checked the diff against the plan and the PRD: **no correctness bugs**. It found nothing on privacy (only `site/` is uploaded, not `data/state.db.enc`; no network; no innerHTML), on the small-cell rule (all four sources) or on own cells (line for line the report's definition), and the verdict boundaries are right when run in node.
- Fixed: a negative typed value put the marker left of the track (now clamped at 0); BF "today" was the UTC date (now Stockholm's); the push paths now include `uv.lock`, `pyproject.toml` and `scripts/fetch-data.sh`.
- Left as is: if `dashboard.yml` is ever deleted, the weekly keep-alive step shows failed (watch is still renewed first; the step is `continue-on-error`); remove its line then.
- Differs from the plan: the verdicts say "won ≥ 3 in 4 / ≥ 1 in 2 / ≥ 1 in 4 / < 1 in 4" instead of "usually enough / about half the time / sometimes / rarely". They state what the quartiles show, without a judgement, and the key explains them. Open for Simon below.

## Decided by Simon
- 17 Dec: M8 is this dashboard; public on GitHub Pages with typed-in queue time; weekly refresh; Pages turned on at merge.

## Open for Simon
- Verdict wording: keep "won ≥ 3 in 4" etc. (Claude's default) or switch to the plan's "usually enough / about half the time / sometimes / rarely".
- Say yes to merging into main, then **Settings › Pages › Source: "GitHub Actions"**. The merge push starts `dashboard.yml` at once, and its deploy fails until Pages is on: after turning it on, run it by hand (`gh workflow run dashboard.yml`).

## Not verified
- The Pages deploy itself, and the page at its public URL (needs the merge and the setting).
- iPhone Safari (checked in headless Chrome at a true 375 px viewport only).
