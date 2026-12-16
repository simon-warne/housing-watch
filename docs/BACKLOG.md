# Backlog
Ideas for later. Nothing here is in scope until Simon says "now" (then it moves to the PRD and DECISIONS.md).

## Completed

- Fixed the week 48 digest delivery bug on 30 November. The iPhone ntfy app dropped large pushes. See the [decision log](DECISIONS.md).
- Merged the six December [watch reliability fixes](reports/watch-reliability.md) and four [Heimstaden parser and setup-message fixes](reports/heimstaden-scope.md). The reliability report records the evidence on flag order and relistings.
- Merged [SSSB relisting history and weekly digest ranges](reports/sssb-relisting-digest.md) on 13 December. Each observed closure contributes to its area’s range, and each listing ID counts once.
- Merged [BF application conditions in phone alerts](reports/bf-alert-conditions.md) on 15 December (display only; Simon judges eligibility; automatic eligibility checks stay out of scope).

## Later
- History analysis, open after peer review (session C, [review](reports/history-analysis-review.md)): check SSSB's letting rules for 2020–2021 (minimum winning days fall to 1–5) and for the exactly-90-day summer cluster, and BF's student-flat rules for 2021 (a one-year step 6.8 → 4.6 years); these need sources beyond the local data, so ask Simon first. Then calibrate the archive against sssb-stats for 2026 (capture bias, a2), applicants by type/area/month as a demand measure (a3), the month × area level on the last-hour set (a6), the BF student trend by municipality (a7), bootstrap intervals for area cells and the fixed-mix indices (a8), and an interval or permutation check for the BF month index (m11).
- History analysis follow-ups: SSSB corridor rooms by area × deadline month and with/without own bathroom (needs the room's facilities from the listing text); re-run the level on a full year of our own data (Dec 2027); read the SSSB annual-report charts 2000–2006 by hand for the trend.
- History: compact the ~9,600 SSSB rows (26 Nov–5 Dec 2026) that differ only by `detail_url` refid; needs a one-off script past the shrink guard (Simon, 2026-12-05: not now).
- Small history dashboard (winning queue days per area and month).
- History CSVs: `fv_avg_points_2018_2025.csv` holds every 2025 row twice (the page was captured from Wayback and live); fix in `research/history/` so the table has one row per year, area and rooms. The analysis already counts them once (history-analysis session A, 2026-12-15).
- History: treat flags as a set if SSSB's flag order turns out to vary (now an order change counts as "changed") (M2 review).
- Alerts: a repeat of the same state on one listing (tied → winnable → tied again, or lost → regained → lost on a booked listing) is deduped away, since keys are `status@published` (M3 review). A "lead regained" alert would fit here too.
- BF booked listings / lead lost: a `BF_BOOKED_IDS` secret and "lead lost" when an earlier queue date appears in the top 3 (not in M5).
- Rental market dataset: record every Stockholm listing from all watched sources (not only matching ones) for trend analysis (rent per m² by area over time, supply, queue-time trends). Caveats: first-hand rents are negotiated, so they move slowly; for investment signals, sale prices (Valueguard, Svensk Mäklarstatistik) and second-hand rents (Qasa, Blocket) say more; official sources exist (SCB rents, BF queue statistics). Simon's idea, 2026-11-26.
- Outside "no watch run in 2 h" check (e.g. healthchecks.io pinged by the run), so a dead trigger (expired token, cron-job.org down) is noticed; the runner's heartbeats can't fire if nothing runs (2026-11-27).
