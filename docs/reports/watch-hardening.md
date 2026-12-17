# Report: watch hardening (17 Dec 2026)

Plan: [plans/watch-hardening.md](../plans/watch-hardening.md). Branch `watch-hardening`.

## Done
- **Outside "no run in 2 h" check.** `scripts/ping-healthcheck.sh` GETs `HC_PING_URL` (10 s timeout, 3 retries) and never prints the URL. With no secret set, or an empty one, it does nothing. A failed ping never fails the run. The workflow step "Ping healthcheck" runs on every finished main run, failed and timed-out ones too, but not for test alerts or branch runs. It sits just before "Alert on failure", not last as the plan said, because a test pins "Alert on failure" as the last step.
- **Repeated-state and "lead regained" alerts (SSSB).**
  - state.db v2 adds a private table, `listing_states`. It holds one row per active listing: its state (winnable, tied or quiet; held or lost when booked) and an episode count.
  - A change of state starts a new episode, and a new episode is a new alert key. So tied → winnable → tied pings three times, and winnable → behind → winnable pings twice.
  - A booked listing now pings lost → regained → lost. "Lead regained: {area}, {address}" is a new alert (high priority).
  - Episode 0 keeps the old keys, so the first run after the upgrade sends nothing already sent (tested on a v1 DB).
  - A listing whose detail page failed keeps its stored state. A booked one can still lose its lead but never "regains" it from a figure that may be stale.
  - Re-listings start again at episode 0. Rows of removed listings are pruned. Last call and BF/FV are unchanged.
- **Detail cap.** `SSSB_DETAIL_CAP = 25`; BF and FV stay at `DETAIL_CAP = 10`. The cap is now a parameter of `_rotate`. Requests are still 5 s apart. The saved test page's 14 qualifying SSSB listings now all get their detail in one run. The rotation tests pin the SSSB cap to 10, so the rotation itself stays tested.
- Tests first ([red output](evidence/watch-hardening-red.txt): 20 failures plus 2 import errors). After the review fixes, 1,257 pass, and the full `./scripts/check.sh` is green ([output](evidence/watch-hardening-check.txt)).
- **Fresh-subagent review**, with two fixes, each test first:
  - **Midnight rollover (bug, fixed).** My +1 queue day lands at 00:00, but SSSB's reaches some listings one run later: in our history, 463 listings got it in the 23:07 UTC run and 163 in the 23:37 run. So a tied listing would have pinged "winnable" and then "tied" again every night. Now a change of state seen between 00:00 and 01:00 Stockholm time is held back, and a real one pings at the 01:07 run.
  - **Episode restart (minor, fixed).** A listing that was off the list for one run and came back with the same `published` restarted at episode 0, so its next keys were already in the log and a real change could be lost. It now resumes from the highest episode already logged for it.
  - **Branch runs (note).** Don't trigger the watch workflow on `watch-hardening` before the merge. That run would push a v2 state.db to the data branch, and every main run on v1 code would then fail until the merge.
  - **Job timeout (open, not new).** If SSSB answered every request at close to the 30 s timeout, 26 SSSB requests would take about 15 minutes, the whole job timeout. The old cap could already overrun with BF and FV slow at the same time, and SSSB is normally fast, so I left it as is. If a summer run times out, lower the cap or add a time budget.

## Decided by Simon
- These three parts as one milestone. The defaults: SSSB cap 25; re-alert on every change into winnable or tied; state DB v2.

## Open for Simon
1. **Set up healthchecks.io** (free). New check "housing-watch":
   - Period 30 min, grace 90 min, so it alerts after about 2 h with no run.
   - Integration: ntfy (your topic, so it reaches the phone) or email.
   - Copy the ping URL into GitHub › Settings › Secrets and variables › Actions › New secret `HC_PING_URL`.
   - Until the secret exists, the step does nothing.
2. Merge `watch-hardening` into main (a fast-forward from `origin/main`; it also carries the STATUS commit from `strix-studios`).

## Not verified
- Live, after the merge:
  - The first main run migrates state.db to v2 and sends no repeat ping.
  - healthchecks.io shows a ping about every 30 min.
  - Pausing the external trigger for 2 h would prove the alert end to end. That's optional and your call.
- Rollback: older code refuses a v2 state.db ("newer than this code"). Reverting would need a one-line change to accept v2, or setting the DB's `user_version` back to 1. The extra table does no harm to v1 code.
