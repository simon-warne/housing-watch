# Backlog
Ideas for later. Nothing here is in scope until Simon says "now" (then it moves to the PRD and DECISIONS.md).

## Next (Simon, 2026-11-30: before Wallenstam; the Markdown digest is done as M7)
1. Done 2026-11-30: week 48 digest bug. Cause: the iPhone ntfy app drops ~4 KB pushes (DECISIONS.md, branch `digest-sent-log`).

## Review 2026-12-03 (minor, Simon: backlog)
- run.py: the "history shrank" check runs after `dispatch()`; if it ever fired, alerts are sent but state.db isn't saved, so they repeat every run. Move the check before dispatch.
- run.py: the three `pick_*_details` sort unknowns by `floor == 0`, ranking uses `low_floor` (≤ 0): a semi-basement gets detail priority. Use `low_floor` there too.
- heimstaden.py: the id format is checked for every listing in Sweden (two 3 Dec failures came from outside Stockholm). Outside the district, a non-empty unique id would be enough.
- alerts.py: a setup note is sent once per error text, ever; the same broken secret months later only shows in the log line. Key it per streak (e.g. clear on the source's next good run).
- sssb/bf/fv fetchers use plain `urlopen`, which follows a redirect to any host (only the first URL is checked). SBS and Heimstaden have their own handlers; do the same (GET-only either way).
- watch.yml: the weekly backup and keep-alive steps fire on both Sunday 03 UTC runs (:07 and :37): two backup artifacts a week. Harmless; check the minute too, or skip if one exists.

## Review 2026-12-10 hotfix-hs-total (minor, open)
- Heimstaden scope: `area_name`'s prefix is a municipality in every Stockholm listing seen, but elsewhere it can be a locality ("Myresjö", "Skede"). A Stockholm-county listing filed as "Märsta - …" or "Tumba - …" would be dropped silently. Possible check: log prefixes not in any known list, or cross-check `city`.
- Heimstaden: every listing in Sweden now needs `area_name` as "X - Y". One odd listing anywhere (en dash, missing area) stops the source (stricter than the old `district_name` check).
- Failure ping: a *pending* run cancelled by concurrency after waiting ≥ 10 min would count as a timed-out (failed) run. Rare (needs a run over 10 min plus two queued triggers).
- Setup note for a Heimstaden ConfigError says "fix the GitHub secret"; the district is in `config.yaml`.

## Later
- History: compact the ~9,600 SSSB rows (26 Nov–5 Dec 2026) that differ only by `detail_url` refid; needs a one-off script past the shrink guard (Simon, 2026-12-05: not now).
- Small history dashboard (winning queue days per area and month).
- History: keep every listing/removal period (now `first_seen` stays the first-ever date and only the last `removed_at` is kept). Only if the digest needs re-listings (M2 review).
- History: treat flags as a set if SSSB's flag order turns out to vary (now an order change counts as "changed") (M2 review).
- Alerts: a repeat of the same state on one listing (tied → winnable → tied again, or lost → regained → lost on a booked listing) is deduped away, since keys are `status@published` (M3 review). A "lead regained" alert would fit here too.
- Digest: a listing that closes and is re-listed in the same week drops out of that week's winning-days range (same root cause as the history item above) (M3 review).
- BF booked listings / lead lost: a `BF_BOOKED_IDS` variable and "lead lost" when an earlier queue date appears in the top 3 (not in M5).
- BF landlord conditions (youth age 18–25, income) are shown on the page, not checked or shown in alerts.
- Rental market dataset: record every Stockholm listing from all watched sources (not only matching ones) for trend analysis (rent per m² by area over time, supply, queue-time trends). Caveats: first-hand rents are negotiated, so they move slowly; for investment signals, sale prices (Valueguard, Svensk Mäklarstatistik) and second-hand rents (Qasa, Blocket) say more; official sources exist (SCB rents, BF queue statistics). Simon's idea, 2026-11-26.
- Outside "no watch run in 2 h" check (e.g. healthchecks.io pinged by the run), so a dead trigger (expired token, cron-job.org down) is noticed; the runner's heartbeats can't fire if nothing runs (2026-11-27).
- HomeQ "Kötider" snapshot: one GET a month to HomeQ's Kötider page, keep a copy only when its "Uppdaterad" date changes (HomeQ updates it each quarter but not on a fixed day: 16 Jul 2026 was still the latest on 12 Dec). Stockholm average queue points/years by rooms. Decided 2026-12-13 (Simon), see DECISIONS.md.
