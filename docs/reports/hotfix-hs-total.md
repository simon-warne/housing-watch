# Report: hotfix-hs-total (2026-12-10)

## Done
- **Heimstaden parses again.** The 7 Dec page dropped `total_nr_of_objects` and 46 fields per listing (`district_name`, `publish_status`, `restriction`, `available_from_date` among them). The parser reads both shapes. Without `district_name`, the scope is the `area_name` municipality (before " - ") in Stockholm County's 26 municipalities. Today's page (one GET, saved as `tests/fixtures/heimstaden/2026-12-10-sok-lagenhet.html.gz`) gives `hs ok: 22`. On the old page, scoping by municipality picks exactly the same 20 listings as `district_name` did (test).
- **Back-off.** SBS and Heimstaden: after the 3rd failed fetch in a row (when the heartbeat fires), the source waits its normal interval (6 h) after each attempt, instead of refetching every 30 min. A success resets the count. A ConfigError counts too (review).
- **Failure ping on the 2nd failed run in a row**, once per streak. The one-run blips of 7 Dec (SSSB TimeoutError) and 10 Dec (FV EmptyRun) would have sent nothing. A cancelled run that ran ≥ 10 min (hit `timeout-minutes`), `timed_out` and `startup_failure` count as failed, so a watch that hangs on every run still pings.
- `check.sh` green: ruff, 930 tests, gitleaks over the full history. Review subagent: no main-path bug; 2 findings fixed, 4 minor ones in BACKLOG.md.

## Decided by Simon
- Plan, ping on the 2nd failure, and Stockholm County as scope (DECISIONS 2026-12-10).

## Decided by Claude (reversible)
- Back-off after the 3rd failure rather than the 2nd: the plan also said the heartbeat stays unchanged, and it fires on the 3rd.

## Open for Simon
- Push/merge `hotfix-hs-total` into main.
- GitHub's Actions emails: Settings › Notifications › Actions.

## Not verified
- A live run on main: after the merge, the next Heimstaden-due run should log `hs ok: ~22`.
- The new ping rule hasn't fired live yet: it only shows on the next real 2-run failure.
