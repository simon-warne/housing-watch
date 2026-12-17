# M8: History dashboard (report)
17 December 2026 · [plan](../plans/history-dashboard.md) · branch `history-dashboard` · revised the same day after Simon's review of v1 and again after the v2 review

## Done
- **One public page** (`research/analysis/dashboard.{py,html,js}`), rebuilt weekly by `dashboard.yml` from the public `data` branch and committed aggregate tables. Visitors type their **SSSB and BF queue days**, a **max rent** and, if they tick "Also show Förvaltaren", their **points**. These stay in their browser (localStorage) and are never sent.
- **SSSB, one view:** type + From–To month. Jun–Nov 2026 come from the collector (sssb-stats), precomputed on the Mac for every range (`dashboard_tables.py` → `dashboard_sssb_ranges.csv`). From Dec 2026 they come from our own watch, recomputed weekly. A range never crosses the seam: the other end snaps, with a note, because only the collector's aggregates may be published.
- **BF:** type, size and From–To **let year**, 2017–2026 (`dashboard_bf_ranges.csv`), default 2025–2026 as the report's `bf_level`. Figures only from **10 lettings**, as the BF decision of 16 Dec says. Queue days are converted to years. **Förvaltaren:** From–To year, 2018–2025, averages weighted by contracts (`dashboard_fv_years.csv`, 2025 counted once).
- **Difference guard** (`dashboard_tables.guarded_ranges`, after the v2 review): with every range published, two nested ranges one listing apart give that listing's value away. A cell now keeps its figures only if, against every range already shown for the same area/type and every cell the history report publishes over the same homes, it differs by 0 or at least 5 listings (BF: 10). Cells go biggest first, so the whole span usually stays. The rest show n only, under "Not shown".
- **Rent:** the median rent per area or municipality, only when every home in the cell has one. Rows over the max rent, and rows without figures, fold away under each table. "Month by month", "How to read" and "Sources and method" are collapsed.
- **Content-Security-Policy** (hashes of the page's own script and style): the browser itself refuses any request, image, frame, form or injected script.
- **Tests first** (red: [v1](evidence/history-dashboard/tests-red.txt), [v2](evidence/history-dashboard/tests-red-v2.txt)): 34 dashboard tests. They cover month-range cells, the seam, the guard (the reviewer's nested-range attack, and every pair in the committed tables), small cells in every source, the offline tables (no ids, addresses or queue dates), privacy sentinels, no network, the CSP hashes, input parsing and ranges in node, and the workflow. `./scripts/check.sh`: [check.txt](evidence/history-dashboard/check.txt).
- **Red team** ([results](evidence/history-dashboard/redteam.md), re-run on the final page with the same outcome): 11 cases in headless Chrome. They covered odd typing, tampered and blocked storage, the month seam, rent edges, all 5,214 picker combinations, rapid toggling, the real page under its CSP, injection, and broken build inputs. Two fixes came out of it: a reversed range kept the wrong month, and an oversized stored value was never removed.
- **Screenshots** (live data, made-up 430 / 1,600 days, 5,500 kr): [desktop](evidence/history-dashboard/v3-desktop-dark.png), [375 px](evidence/history-dashboard/v3-mobile-375-dark.png); v2 [light, top](evidence/history-dashboard/v2-desktop-light-top.png).

## Review
A fresh subagent reviewed v2 (commit `eee67de`). No private value, XSS, CSP or CI problem found. It found:
- **Bug, fixed:** overlapping ranges could be subtracted. With n and quartiles for every range, 73 BF lettings and 2 collector listings could be recovered exactly (n=5 and n=6 nested: the sixth value is 2·median₆ − x₃). Fixed by the guard above. A test reproduces the attack, and another checks every pair of shown cells in the committed tables.
- **Gap, fixed:** BF showed quartiles from 5 lettings, against the 16 Dec decision (10). BF month ranges within 2026 could not be guarded without hiding most cells, so BF moved to year ranges.
- **Minors, fixed:** an empty history plus no collector crashed `default_range`; the BF/FV size picker preferred the current value over the visitor's saved one; Förvaltaren averaged areas with fewer than 5 contracts that had an average; Förvaltaren showed an empty section with no data; the SSSB note now says since when our watch has looked.

Effect of the guard: in the default June–November view, 41 of 55 area × type cells keep their figures (24 if December counted, see below); for BF 2025–2026, 147 of 190 cells of 10+.

Judgement calls (mine, for Simon to confirm):
- **December left out of the collector's guard.** The report publishes the collector's June–December cells, so June–November one to four listings smaller would give away December listings. All 111 of those are in our own public history (77 within a day of the collector's figure), so nothing new is exposed.
- **Pairwise only.** Combining three or more cells is not checked.
- **Already-published tables are not touched.** `bf_perflat_agg` already shows quartiles from 5 flats (single flats' values at the quartiles), and some report tables differ from each other by one letting (for example a year × type cell and a district cell in the test data). Logged in the backlog as a privacy audit of the report tables.

## Decided by Simon (17 Dec)
The dashboard itself; public with typed-in values; weekly refresh; Förvaltaren opt-in; days for BF; rent and max rent; less clutter; one SSSB view with a time range; pickers for BF and Förvaltaren; the red team before main; the website idea to the backlog.

## v3 (17 Dec, evening): several types, and which areas ([plan](../plans/dashboard-types.md), branch `dashboard-types`)
- **Several types at once, side by side** (Simon): SSSB type, BF type and size, Förvaltaren size are checklists in a compact dropdown. Picked types share one table and one axis, each with a subheading and its own rows sorted by median; with one type the table looks as before. Nothing is pooled, so no new figure is published (review: confirmed). **At most 4 ticks per picker** (Claude's call for "not cluttered"; the rest are greyed out with "Up to 4 at a time"), never zero.
- **Data note** (Simon: note only, no older SSSB panel): each section says which areas it holds (all the source publishes; BF only municipalities with 10+ lettings in the years picked) and why it starts where it does (SSSB June 2026: older data is not the winner's days; BF 2017: queue times doubled 2010–2017, level since; Förvaltaren 2018–2025: all it publishes). "Sources and method" lists every area and points to the report's §4.2 for the long trend.
- **Saved picks** are a JSON list under the old keys; the old one-value format still reads; anything unknown, junk or oversized falls back to the default. "Forget" resets the ticks too.
- **Tests first** ([red](evidence/history-dashboard/tests-red-v3.txt)): 6 new tests (area lists, checklists, note text, `parsePick`, `nextPick` with the cap, side by side on one axis). `./scripts/check.sh`: 1,297 passed ([check](evidence/history-dashboard/check-v4.txt)).
- **Browser probe** (headless Chromium, real page under its CSP, [results](evidence/history-dashboard/redteam-v4-results.json)): two and four SSSB types, BF 2 × 2, reload keeps the pick, cap of four, untick-last refused, Escape returns focus to the picker, Tab out and click outside close it, Forget, six tampered stored values (old format, `<script>`, `__proto__`, numbers, 400 entries, broken JSON); no page errors, no requests, nothing wider than 375 px. Screenshots: [desktop](evidence/history-dashboard/v4-desktop-dark-two-types.png), [375 px open](evidence/history-dashboard/v4-mobile-375-dark-picker-open.png), [375 px](evidence/history-dashboard/v4-mobile-375-dark-two-types.png).
- **Review** (fresh subagent): no bugs; privacy clean (BF municipalities under 10 lettings are never named). Fixed: the footer's "every area" now names the BF exception; Escape returns focus; Tab out closes a panel; a tap outside closes it on iOS (`pointerdown`); Forget resets ticks; the cap (above); the tick logic moved into a tested pure function. Kept as before: a pick is saved from the types the current range offers, so switching ranges can drop a type the other range lacks (the old dropdown did the same).

## Open for Simon
- Done 17 Dec: Pages on, first deploy green (16:08 UTC). v3 merged (Simon) and redeployed by the push (17:13 UTC, green); live at the repository's Pages URL.
- If the dashboard build ever fails, nothing pings the phone (GitHub's e-mail only, if on); the last good page stays up.

## Not verified
- Done 17 Dec: the live page, including the v3 dropdown, checked in Safari on the iPhone (Simon).
- No second fresh-subagent review of the guard itself; its checks are the two tests above.
