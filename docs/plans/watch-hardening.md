# Plan: watch hardening (healthcheck, repeat alerts, detail cap)

## Context
Simon picked three backlog items for one milestone (logged in DECISIONS.md, 17 Dec):
1. **Nothing notices if no watch runs at all.** An expired token or a cron-job.org outage means no run, so no heartbeat and no "run failed" ping.
2. **Repeated states are deduped away.** SSSB alert keys are `status@published`, so tied → winnable → tied pings only twice, and a booked listing that goes lost → regained → lost pings only once. There is no "lead regained" alert. Top days do fall back in real data: 73 drops across 61 listings since 26 Nov, mostly withdrawals.
3. **The detail cap of 10 binds in summer.** In the SSSB archive for July 2026, up to 23 alert-type listings (rent ≤ 7,500, move-in Apr–Oct) closed within 48 h. More than 10 were open in 288 half-hour slots (6 days), and more than 20 in 96. Today the cap doesn't bind for any source: no SSSB listing yet has a move-in from April 2027, and BF has 2.

Branch `watch-hardening` (off `strix-studios`, which carries the pending STATUS commit). Tests first for every part. Copy this plan to `docs/plans/watch-hardening.md`.

## Part 1: outside "no run in 2 h" check
- New `scripts/ping-healthcheck.sh`. It GETs `$HC_PING_URL` with `curl -fsS -m 10 --retry 3 -o /dev/null` and never prints the URL. With no secret set it exits 0 silently. A failed ping never fails the run (`|| true`).
- Last step of `.github/workflows/watch.yml`: `if: always() && !inputs.test_alert && github.ref == 'refs/heads/main'`, with env `HC_PING_URL: ${{ secrets.HC_PING_URL }}`. Every finished main run pings, failed ones too. Failures are already covered by `alert-failure.sh`, so this check only means "the trigger is alive".
- Tests (style of `tests/test_alert_failure.py`, with a fake `curl` on PATH):
  - unset secret: no call, exit 0
  - set: one call to the URL, and the URL is not in the output
  - curl fails: exit 0
  - the workflow step exists with that condition
- Simon's side, documented in the report:
  - free healthchecks.io check, period 30 min, grace 90 min
  - integration: ntfy or email
  - secret `HC_PING_URL`

## Part 2: repeated-state and "lead regained" alerts (SSSB)
- State DB v1 → v2 (`alerts.py` `open_state`): a new private table `listing_states(listing_id PK, published, state, episode, since)`. The migration adds it to an existing v1 DB; a fresh DB gets v2 directly.
- Each successful run (`listing_alerts`, which gains the state connection; it's called from `run.py:360`) sets one state per active SSSB listing:
  - booked: `held` or `lost`
  - otherwise: `winnable` or `tied` when `eligible and ahead`, else `quiet`
- When the state differs from the stored one, `episode` goes up by 1. A new `published` resets the row to episode 0. Listings in `skip` (failed detail page) keep their old row. Rows of inactive listings are pruned.
- Keys: episode 0 keeps today's keys (`winnable@pub`, `tied@pub`, `lost@pub`). Later episodes add `#n`. On first deploy every listing starts at episode 0 with its current state, so nothing already sent is sent again.
- New alert `lead_regained` (high, ORDER like `lead_lost`): "Lead regained: {area}, {address}" plus top vs mine. Sent on `lost → held` only.
- Last call is unchanged: one per deadline. BF and FV are unchanged.
- Tests in `tests/test_alerts.py`:
  - tied → winnable → tied gives 3 pings
  - winnable → quiet → winnable gives 2
  - lost → held → lost gives lost, regained, lost
  - no change gives no repeat
  - migration from a v1 DB with sent alerts gives no re-send
  - a skipped listing keeps its state
  - republished resets the episode
  - a failed send is retried under the same key

## Part 3: detail cap
- `run.py`: separate caps per source, `DETAIL_CAP` → SSSB 25, BF 10, FV 10. `_rotate` takes the cap as a parameter. The pause between requests stays 5 s. Worst case is about +75 s per run, well inside the 15-min timeout.
- Tests: update the cap assertions in `test_run.py`, `test_run_bf.py` and `test_detail_priority.py`. Add one test where 23 SSSB listings close within 48 h and all get a detail request in one run.

## Verification
- `./scripts/check.sh` green; fresh review subagent on the diff against this plan; report in `docs/reports/watch-hardening.md`; STATUS and BACKLOG updated (two backlog items move to Completed).
- Push the feature branch; CI green. Main only with Simon's yes.
- Live checks after the merge:
  - healthchecks.io shows a ping every ~30 min
  - the first run after the merge migrates the state DB without any repeat ping

## Needs your call
1. SSSB cap 25 (the July peak was 23). That means up to 15 more SSSB GETs per run in summer, still 5 s apart. BF and FV stay at 10. Default: yes.
2. Re-alert on every change into winnable or tied, including after a spell of "behind". It costs about one extra ping per blip, and real data had 8 one-hour bounces in 3 weeks across all listings. Default: yes.
3. Rolling back after merge needs a small fix, because old code refuses a v2 state DB. Healthchecks.io gets only a ping URL and no data. Default: accept.
