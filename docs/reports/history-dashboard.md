# M8: History dashboard (report)
17 December 2026 · [plan](../plans/history-dashboard.md) · branch `history-dashboard` · revised the same day after Simon's review of v1

## Done
- **One public page** (`research/analysis/dashboard.{py,html,js}`), rebuilt weekly by `dashboard.yml` from the public `data` branch and committed aggregate tables. Visitors type their **SSSB and BF queue days**, a **max rent** and, if they tick "Also show Förvaltaren", their **points**. These stay in their browser (localStorage) and are never sent.
- **SSSB, one view:** type + From–To month. Jun–Nov 2026 come from the collector (sssb-stats), precomputed on the Mac for every range (`dashboard_tables.py` → `dashboard_sssb_ranges.csv`). From Dec 2026 they come from our own watch, recomputed weekly. A range never crosses the seam: the other end snaps, with a note, because only the collector's aggregates may be published.
- **BF:** type, size and From–To month over 2026 lettings (`dashboard_bf_ranges.csv`, only cells of 5 or more). Queue days are converted to years. **Förvaltaren:** From–To year, 2018–2025, averages weighted by contracts (`dashboard_fv_years.csv`, 2025 counted once).
- **Rent:** the median rent per area or municipality, shown only from 5 homes up. Rows over the max rent, and rows too small to show, fold away under each table. "Month by month", "How to read" and "Sources and method" are collapsed.
- **Content-Security-Policy** (hashes of the page's own script and style): the browser itself refuses any request, image, frame, form or injected script.
- **Tests first** (red: [v1](evidence/history-dashboard/tests-red.txt), [v2](evidence/history-dashboard/tests-red-v2.txt)): 31 dashboard tests. They cover month-range cells, the seam, small cells in every source, the offline tables (no ids, addresses or queue dates), privacy sentinels, no network, the CSP hashes, input parsing and ranges in node, and the workflow. `./scripts/check.sh`: [check.txt](evidence/history-dashboard/check.txt).
- **Red team** ([results](evidence/history-dashboard/redteam.md)): 11 cases in headless Chrome. They covered odd typing, tampered and blocked storage, the month seam, rent edges, all 5,214 picker combinations, rapid toggling, the real page under its CSP, injection, and broken build inputs. Two fixes came out of it: a reversed range kept the wrong month, and an oversized stored value was never removed.
- **Screenshots** (live data, made-up 300 / 1,900 days, 5,000 kr, 3,000 points): [desktop](evidence/history-dashboard/v2-desktop-dark.png), [light](evidence/history-dashboard/v2-desktop-light-top.png), [375 px](evidence/history-dashboard/v2-mobile-375-dark.png).

## Review
REVIEW

## Decided by Simon (17 Dec)
The dashboard itself; public with typed-in values; weekly refresh; Förvaltaren opt-in; days for BF; rent and max rent; less clutter; one SSSB view with a time range; pickers for BF and Förvaltaren; the red team before main; the website idea to the backlog.

## Open for Simon
- Yes to merging into main, then **Settings › Pages › Source: "GitHub Actions"**, then `gh workflow run dashboard.yml` (the deploy fails until Pages is on).
- If the dashboard build ever fails, nothing pings the phone (GitHub's e-mail only, if on); the last good page stays up.

## Not verified
- The Pages deploy and the public URL; Safari on iPhone (only Chrome at a true 375 px viewport).
