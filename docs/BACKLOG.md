# Backlog
Ideas for later. Nothing here is in scope until Simon says "now" (then it moves to the PRD and DECISIONS.md).

## Next (Simon, 2026-11-30: before Wallenstam; the Markdown digest is done as M7)
1. **Bug: the week 48 digest never reached the phone.** Sunday 29 Nov: nothing in the ntfy app, not even inside the topic. Checked 30 Nov: rebuilding it from the public `history.sqlite` (made-up queue days, FV points and booked ids) works for 17:07, 19:37 and 11:07 UTC (title "Weekly digest, week 48: 26 seen, 0 winnable · FV 41 seen … · BF 130 seen, 0 winnable", body 3,869 bytes); every watch run from 17:07 UTC 29 Nov on is green, so ntfy answered 2xx (a failed send fails the run) and the digest didn't keep failing (3 failures would have sent a "failed runs" note). Unverified guess: the ~4 KB JSON (body near the limit plus a ~170-char title) is too big for ntfy's phone push (FCM/APNs ~4 KB), so ntfy.sh sends only a poll request and the app must fetch the message within ntfy.sh's 12 h cache; if it doesn't, it's gone. To do: read the 17:07 UTC run's log line (run 46287787574, needs a GitHub login: `digest failed` or not), check the `alerts` table in `state.db` for kind `digest`, `2026-W48`, and test-send a ~3.9 KB low-priority message to a throwaway topic. Fix follows from what that shows. Since M7 (branch `md-digest`) the push body is summary-only (a few hundred bytes), which removes the size suspect once merged.

## Later
- Small history dashboard (winning queue days per area and month).
- History: keep every listing/removal period (now `first_seen` stays the first-ever date and only the last `removed_at` is kept). Only if the digest needs re-listings (M2 review).
- History: treat flags as a set if SSSB's flag order turns out to vary (now an order change counts as "changed") (M2 review).
- Alerts: a repeat of the same state on one listing (tied → winnable → tied again, or lost → regained → lost on a booked listing) is deduped away, since keys are `status@published` (M3 review). A "lead regained" alert would fit here too.
- Digest: a listing that closes and is re-listed in the same week drops out of that week's winning-days range (same root cause as the history item above) (M3 review).
- BF booked listings / lead lost: a `BF_BOOKED_IDS` variable and "lead lost" when an earlier queue date appears in the top 3 (not in M5).
- BF landlord conditions (youth age 18–25, income) are shown on the page, not checked or shown in alerts.
- Rental market dataset: record every Stockholm listing from all watched sources (not only matching ones) for trend analysis (rent per m² by area over time, supply, queue-time trends). Caveats: first-hand rents are negotiated, so they move slowly; for investment signals, sale prices (Valueguard, Svensk Mäklarstatistik) and second-hand rents (Qasa, Blocket) say more; official sources exist (SCB rents, BF queue statistics). Simon's idea, 2026-11-26.
- Outside "no watch run in 2 h" check (e.g. healthchecks.io pinged by the run), so a dead trigger (expired token, cron-job.org down) is noticed; the runner's heartbeats can't fire if nothing runs (2026-11-27).
