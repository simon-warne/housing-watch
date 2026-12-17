# Status (overwritten at the end of every session)
Updated 17 December 2026 CET. Milestone **watch hardening** is done on branch `watch-hardening` (off `strix-studios`, so it also carries the STATUS commit that was waiting for a merge). Pushed, CI green (run 50033656957). Not merged: main needs Simon's yes. **Don't trigger the watch workflow on this branch before the merge**: it would push a v2 state.db that main's v1 code refuses. The main folder is on branch `mac-digest-main` and runs the Sunday Mac digest, so do analysis work only in the worktree (`../housing-watch-analysis`). Local `main` in the worktree is stale: branch from `origin/main`.

## Next session: start here
1. Simon: set up the healthchecks.io check and the `HC_PING_URL` secret ([report](reports/watch-hardening.md), "Open for Simon"), then a yes to fast-forward main to `watch-hardening` and push.
2. After the merge: check that the first main run migrates state.db to v2 with no repeat ping (`gh run list -w watch`, phone quiet), and that healthchecks.io shows a ping every ~30 min.
3. Live check for Strix is still open: the next Strix studio with a move-in from April 2027 gets a detail request and alerts if winnable ([report](reports/strix-studios.md)).
4. Then: M6 Wallenstam re-check after its 1 Dec relaunch (PRD §4), or HomeQ. The flag-order backlog item can be closed: ask Simon before removing it.

## This session: resume here
- 17 Dec: **watch hardening** ([plan](plans/watch-hardening.md), [report](reports/watch-hardening.md)). (1) `scripts/ping-healthcheck.sh` plus the "Ping healthcheck" step: every finished main run pings `HC_PING_URL`, and does nothing until that secret exists. (2) state.db v2 `listing_states`: SSSB re-alerts on every change into winnable or tied, and booked listings ping lost → regained → lost. Episode 0 keeps the v1 keys, and changes are held back from 00:00 to 01:00 because SSSB's +1 day lags one run. (3) `SSSB_DETAIL_CAP` 25; BF and FV stay at 10. Tests first; 1,257 pass; the review's two bugs are fixed. Open risk: the job timeout if SSSB is slow in summer (report).
- 16 Dec: **Strix studios** ([plan](plans/strix-studios.md), [report](reports/strix-studios.md)). `config.yaml` `area_stretch: {Strix: 7500}` gives Strix its own SSSB stretch cap. Same rule as the stretch band: winnable or tied only, tagged "over budget". Ground floor is unchanged (alerts, ranked last). BF and FV are unchanged. Tests first; 1,228 pass; fresh review found no bugs. The fixture's two Strix 1 rum & kök now alert, so the alert counts in the tests went from 6 to 8.
- 16 Dec: **history analysis, session D2** ([report](reports/history-analysis-D2.md)). §4.7 "What makes a listing cheaper" is written. An internal review ([review and responses](reports/history-analysis-review-D.md)) recommended minor revision, and all its points are fixed. A revision check found no wrong numbers, and its five slips are fixed. The ground-floor discount for student studios rests on two independent sources; the other features are "not detected". The private note in the Housing home now says which listings to target. 1,206 tests pass.
- 16 Dec: **history analysis, session D1** ([report](reports/history-analysis-D1.md), [pre-registration](reports/history-analysis/d-hypotheses.md)). Ground-floor and semi-basement studios are won with about 100–150 fewer days. This is confirmed on independent data (SSSB archive 2007–2025: −121 days; BF student 1 room: −0.39 years), but in ordinary BF rentals the effect is negligible. A short move-in doesn't replicate. On a busy closing day corridor rooms draw 2 fewer applicants, but the winner's days don't drop. The other new leads are not confirmed, and the expected nulls hold. 1,206 tests pass. The old remote branch `history-analysis` is deleted (Simon).
- 16 Dec: **history analysis, session C** ([report](reports/history-analysis-C.md)): independent Sonnet referee ([review + responses](reports/history-analysis-review.md)), major revision. The season claim, the shape of the SSSB trend (a step around 2019–2021), the validity framing and the FV trend are revised. New: a cluster of winners at exactly 90 days (not a floor), win-share table, intervals, area-fixed month and FV indices, balanced within-listing panel, conservative ageing rule. A revision check found no wrong numbers; 4 overstatements fixed. 1,177 tests pass. Redacted a private value from `DECISIONS.md`. Open follow-ups in BACKLOG.
- 16 Dec: **history analysis, session B** ([report](reports/history-analysis-B.md)): full [research report](reports/history-analysis.md) for all six questions; 8 new tables and 3 figures (season, within-listing, relisting, routes); `bf_perflat_month_agg.csv` committed; internal review found no wrong numbers, 4 major + 6 minor wording/method fixes done; private note `~/Documents/Personal/Housing/_claude/history-analysis.md` (pointer in Housing `status.md`). 1,165 tests pass.
- 15 Dec: **history analysis, session A** ([report](reports/history-analysis-A.md)): `research/analysis/` builds 18 tables and 8 figures into `docs/reports/history-analysis/` for level, trend and validity; our own data frozen at `data` commit 588d89a (copy in `history-raw/own/`). Merge waits for Simon's yes after session C.
- 15 Dec: **BF per-flat pull finished** (`DONE`, 28,218 pages, no 403/429, one timeout retried). Verified complete: every page present, each year × band holds exactly BF's total. LaunchAgent `se.housing-watch.bf-perflat` booted out and its plist deleted. `build` fixed first (it dropped ~15,000 real flats: one ad lets many flats under the same ids); 280,440 flats in `~/Documents/Personal/Housing/history-raw/bf_perflat/bf_perflat.csv` (outside git), aggregate `research/history/bf_perflat_agg.csv` (25,624 cells) committed. Optional: move the raw folder to `~/Documents/Personal/Housing/history-raw/`.
- 15 Dec: [BF application conditions in alerts](reports/bf-alert-conditions.md) merged. Live check: the next BF winnable/last-call/first-come push shows an "Anmälningsvillkor: …" line and still the queue date, deadline and link.
- 13 Dec: [SSSB relisting milestone](reports/sssb-relisting-digest.md) merged. Verified a week 48 Markdown rebuild from the installed LaunchAgent’s checkout using a temporary copy of public history and synthetic settings. The next regular watch run and scheduled Mac digest are the live checks.
- 13 Dec: [watch reliability](reports/watch-reliability.md) merged with all six December review fixes. Full local check passed (1,065 tests). Next live checks after merge are the Sunday backup and keep-alive. BF research uses its existing LaunchAgent.
- 13 Dec: [Heimstaden scope and setup messages](reports/heimstaden-scope.md) merged. Check the first scheduled Heimstaden fetch after merge.
- **3. Authors asked:** issues posted 13 Dec, koderik/SSSB-Data#1 and henkejo/sssbpp#2; no replies as of 15 Dec. Check for replies; if data comes, keep it outside git (no licence), commit only aggregates, credited.
- **2. HomeQ Kötider: live on main.** Action `homeq.yml`, 3rd of each month 05:17 UTC, one GET; commits to main only when the statistics period changes. `research/history/homeq_kotider/` holds Q1 2025 and Q2 2026. First scheduled run 3 Jan 2027: check it ran green (`gh run list -w homeq-kotider`). Next HomeQ quarter (Q3 2026) is still unpublished as of 13 Dec.

## Where things stand
- 28 Nov snapshot at 231e911 (BOOKED_IDS secret): every run green since 11:37 UTC 28 Nov. The 23:07–11:07 UTC failures were BF `Vaning: 0.5` (fixed, merged). The 02:56 `schedule` run "passed" only because every guard skipped it.
- New: the watch workflow's last step "Alert on failure" (`scripts/alert-failure.sh`) posts "housing-watch: run failed" + run URL to ntfy, once per failure streak (first attempt only; skipped if the previous counted watch run failed; cancelled/skipped/test-alert runs don't count; also on timeout). Not yet seen firing live (tested with fakes).
- Claude can push feature branches now (worked 28 Nov); main still needs Simon's yes.
- Five sources in one scheduled run, each with its own guard, heartbeat and failure isolation: SSSB and BF (alerts), FV (alerts, "FV ·"), SBS and Heimstaden (digest only, every 6 h).
- M6 Heimstaden: parses the page's `hose_objects_data` JSON (count = total), keeps `Stor-Stockholm` (20 today), watches "1 rum och kök/kokvrå" ≤ 6,000. Digest section "Heimstaden:" between SBS and BF. M6 introduced history schema v5 and passed 792 tests. Report: `docs/reports/M6.md` part D.
- Scheduling: GitHub's schedule ran twice in ~19 h and not at all 11:39–15:55 UTC on 27 Nov (config fine, GitHub best-effort cron). Fix decided: cron-job.org calls `workflow_dispatch` at :07/:37 UTC; `schedule` stays as a backup. Repo side done, the job is Simon's to set up (below). Only the 4 manual runs of 26 Nov remain in run history (today's were deleted).
- With a Nov 2026 BF queue start, expect few BF alerts for now: top dates seen are 2020–2021.

## Next, in order
0. Done 10 Dec: `hotfix-hs-total` merged. Verified 12 Dec 01:31 UTC: 73 main runs since 14:07 UTC 10 Dec, all green, 0 gaps; Heimstaden every 6 h (`hs ok: 20–22`), SBS every 6 h. 7–10 Dec: 300 runs, only 2 red (SSSB TimeoutError 7 Dec 17:37, FV EmptyRun 10 Dec 11:07, one run each).
0. Done 5 Dec: `sssb-history-growth` merged. Checked 5 Dec 18:07 UTC: SSSB history rows fell from 72/h (~1,700/day) before 10 UTC to ~5/h (~110/day) after. Optional: confirm one full day (6 Dec) is ~100.
0. Done 3 Dec: `hotfix-sssb-zero-days` merged. Check: main runs show `ok: N listings` for SSSB while 7204-4701-106 is up, and the next Heimstaden-due run `hs ok: ~22`.
0. "Run failed" ping confirmed live on 2 Dec: GitHub's Actions emails can go off now.
0. Done 28 Nov: merged (d131d15), ci green, main run 12:07 UTC `bf ok: 617 · fv ok: 25`. Next: the first failure on main should reach the phone as "housing-watch: run failed"; once one has, GitHub's Actions emails can go off (Settings › Notifications › Actions: "Only notify for failed workflows" off, or keep it for ci only).
0. Done 27 Nov: FV hotfix pushed (CI green 17:24 UTC); watch run 17:37 UTC (`workflow_dispatch`) shows `fv ok: 25`, `Version: 2026…` unmasked.
1. Done 27 Nov: no "FV: setup problem" note on the phone.
2. External trigger set up 17:04 UTC: check `gh run list -w watch` shows `workflow_dispatch` runs about every 30 min and `scripts/gaps.sh 1` has no gaps over 45 min after the start.
3. Sunday 29 Nov digest: check the "SBS:" and "Heimstaden:" lines and the `sbs ok` / `hs ok` log parts.
4. Check Mina sidor's number against the computed one, and when the daily +1 lands.
5. After a week: `scripts/gaps.sh 7`, look for false alerts (SSSB and BF), and tick the M4 and M5 acceptance in the reports. 5 Dec 18:06 UTC: 351 runs since 28 Nov 20:06, 0 gaps over 45 min; 30 failed, all in the two known, fixed streaks (SSSB semi-basement 30 Nov 15:07–20:07, SSSB ParseError 2 Dec 14:37–3 Dec 09:37), every run green since. Left: false alerts (Simon) and ticking the reports.
6. On the first real BF last call: check whether BF really closes at 23:59 (`bf.CLOSES_AT`). After you apply for an FV flat: check that "Högst köpoäng" equals your points.
7. M7 done 30 Nov: merged (3c2be84, ci green); Keychain set (4 items, no `BOOKED_IDS` until something is booked: add it then, and to GitHub); agent installed and run once by hand (exit 0, `2026-W48.md` real, 234 rows). **Sunday 6 Dec:** short push ~17:07, `2026-W49.md` by 17:20 (log `~/Library/Logs/housing-watch-digest.log`), then tick M7 acceptance. Changing a value later: `security add-generic-password -U -s housing-watch -a <NAME> -w`.
8. Done 30 Nov: `digest-sent-log` merged into main, throwaway topic unsubscribed. **Sunday 6 Dec: the ~17:07 UTC main run's log line ends in `digest sent` and the push is on the phone.**
9. Then M6 Wallenstam, after its relaunch on 1 Dec (re-check the site first, plan first). Then HomeQ (read its terms, then one POST search).

## Open for Simon
- Done 28 Nov: `review-fixes` merged. Check the next main runs: same log line as before, and no "run failed" ping for SBS/HS blips. A bad BF/FV secret now only sends its setup note (run stays green).
- `BOOKED_IDS` is a secret now: Settings › Secrets and variables › Actions › *Secrets* › `BOOKED_IDS` = `<objektNr>,<objektNr>` (retype the full list on every change). Don't recreate the variable: the workflow no longer reads it.
- **Push** the external-trigger commit, then set up the trigger (no values go in the repo):
  1. GitHub › Settings › Developer settings › Fine-grained tokens: only repo `housing-watch`, permission Actions: Read and write, expiry 1 year.
  2. cron-job.org job: minutes 7 and 37, every hour, timezone UTC; `POST https://api.github.com/repos/<owner>/housing-watch/actions/workflows/watch.yml/dispatches`; headers `Authorization: Bearer <token>`, `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28`; body `{"ref":"main"}`; turn on failure notifications.
  3. "Test run" in cron-job.org: expect HTTP 204 and a new `workflow_dispatch` run.
- Trigger set up 27 Nov 17:04 UTC (test run 204, the run started). Token expires **2027-11-26**: renew before. GitHub says API version `2022-11-28` (the `X-GitHub-Api-Version` header) is deprecated, sunset **10 Mar 2028**: update the header before then.
- Log in to Heimstaden every 180 days (account deleted otherwise) and to Förvaltaren once a year.
- Optional: ask GitHub Support to purge cached views of the pre-redaction commits.
- Done 17 Dec: SSSB detail cap 25 (watch hardening); BF and FV stay 10.

## Gotchas learned
- Since Nov 2026 SSSB lists the 20 m² Strix studios (Armégatan 32) as "1 rum & kök", not "1 rum & pentry". Both are alert types. Strix's ground-floor units are not cheaper in rent.
- SSSB doesn't add a queue day every night (often none before a Monday deadline; otherwise between ~00:00 and 03:00): "same leader" logic must allow gap < nights left.
- Own SSSB `observations` store one row per change of state, so the last row's time is often the nightly queue-day tick (~00:00), not the last look; the value holds until removal.
- History analysis: the public `history.sqlite` has no SSSB deadlines (all NULL) and the `data` branch is one commit replaced every run, so freeze a copy before analysing. SSSB relists some flats at once: the feed never shows them gone, only `published` changes. sssb-stats' `slutresultat` is its last sample before the deadline (often hours old); its `bokadStatus` is read after the deadline and is lower than the last leader in about a fifth of listings.
- `matplotlib` lives in the `research` group: `uv run --group research …`; without it the figure tests skip. `qlmanage` crops wide SVGs: render a PNG with matplotlib to look at a figure.
- BF per-flat statistics: one ad lets many flats under the same `annons_id`, `lagenhet_id` and let date (new builds), so neither id identifies a flat. `sort=15` is earliest queue start first, not by `kotid`.
- Heimstaden's page slimmed on 7 Dec 2026: `{"objects": [...]}` only, no `district_name`/`publish_status`/`restriction`/`available_from_date`. `area_name` = "Kommun - område" (Salem, Åkersberga and Bro under "Stockholm"). Scope list: `heimstaden.MUNICIPALITIES`.
- The failure ping waits for the 2nd failed run in a row; a single red run in `gh run list` with no ping is expected.
- SSSB shows applicants with 0 queue days: list "0 (1st)", detail "… har 0 ködagar" (first seen 3 Dec on 7204-4701-106). Only "0 (0st)"/empty means nobody.
- Heimstaden ids aren't always `digits-digits`: `240111081101` (Ystad, no dash) and `690-11110809` were seen on 3 Dec. The run log shows `failed: ParseError(<field>)` now; the full text is in the heartbeat push (from the 3rd failure).
- SSSB `vaning` can be "Sutterängvåning" (semi-basement, first seen 30 Nov on 7101-5102-013): read as -1; every source ranks floor ≤ 0 last (`rules.low_floor`). SSSB was red 15:07–20:07 UTC 30 Nov because of it; fixed on main 20:37 UTC (`ok: 38 listings`).
- **The iPhone ntfy app silently drops big pushes** (~4.2 KB JSON lost, not even in the topic, while ntfy.sh answers 200 and stores it; ~1 KB fine). `ntfy.PUSH_MAX` = 2,000 bytes caps every push. A green run doesn't mean the phone got it.
- M7: the Mac file is the only full digest; the push lists no listings. `digest_md` runs `scripts/fetch-data.sh`, i.e. a `git fetch --depth=1` of `data` in this clone (shallow only for the data branch).
- Heimstaden: one page (~3.8 MB) holds all of Sweden. Read the embedded `window.hose_objects_data` JSON, not the cards. "Ort" in `location` is unreliable (Åkersberga shows as "Stockholm"), so scope uses `district_name`. A past `available_from_date` is shown as "Nu / enligt överenskommelse". Only district listings are parsed strictly; `labels`/`restriction` are always `[]`/"0" so far.
- BF detail with no applicants: the "Längsta anmälda kötider" heading stays, with an empty `<ul>`. Only whitespace inside reads as none; anything else odd raises.
- SBS: the site's `?paged=N` link 301s to `/lediga-bostader/page/N/?qt_mll_search_tags=Stockholm`; request that directly. Cards have everything (no detail pages); the id is the URL slug; move-in can be "Enligt överenskommelse". `urllib` follows redirects by default: `sbs_get` uses its own handler (list pages only, one hop).
- SBS empty result is `<p>Inga lägenheter matchar dina filterinställningar.</p>` in `div.listings`; only that shape reads as 0 listings. SBS's 6 h wait counts from the last *successful* fetch (`sbs_last_fetch_ok`).
- A source guard longer than 30 min needs slack (`GUARD_SLACK`), or drifting runs push it a whole run later.
- SSSB, BF and FV detail pages each fail alone (`PartialRun`); a listing whose SSSB detail failed this run gets no winnable/last call (its figure may be stale) but lead lost still goes out. The log then shows `failed: <Type>` while the rest alert.
- Only `ALERTING` sources (`run.py`: SSSB, BF, FV) and failed sends make the run red; SBS, Heimstaden and digest failures show only in the log line and their heartbeat.
- setup-uv has no moving major tag since v8: pinned `v10.4.0`; bump by hand.
- BF `Vaning` can be a half floor (0.5, a split level; first seen 28 Nov). One odd listing fails the whole BF part: reproduce by fetching `/AllaAnnonser/` once and running `parse_bf_list` locally.
- Local `gitleaks` exists now (8.30; CI uses 8.24): `check.sh` scans full history. Never put key-like text (`key='…'`) in `.gitleaksignore` comments: CI's 8.24 flags it.
- Förvaltaren ids can end in a capital letter (`11-08-1-402B`, first seen 27 Nov); the run log only shows `fv failed: ParseError`, so reproduce by parsing one live list locally.
- Förvaltaren: the list has no move-in and no top points (both only on `/objekt/<id>`); the detail page repeats its fact list twice (both copies must agree); the deadline is a date (read as 23:59); floor can be negative. A missing "Högst köpoäng" row with applicants > 0 is a layout change, not "no applicants".
- M6 sources: Förvaltaren `wp-json/fv/v1/objects` (all flats, `usercount` = applicants), detail `/objekt/<id>` has "Högst köpoäng"; HomeQ search is POST-only; Stena and Wallenstam Stockholm go via BF; Heimstaden list is one 3.8 MB HTML page.
- Fixture pages from WordPress sites carry nonces (`restNonce`, `ajaxNonce`, `ajax_nonce`): replace before committing.
- BF: `Inflyttningsdatum` is null in the list (move-in only on the detail page, sometimes as text); deadline is a date without a time; no robots.txt.
- `/widgets/` ignores `pagination` and unknown `omr=`. `TOTAL@lagenheter` ignores filters.
- Fixture responses carry a session `CSRFtoken`: replace it before committing new fixtures.
- GitHub's `schedule` is best-effort and can skip hours in a new repo: runs come from an external `workflow_dispatch` trigger. A leaked trigger token can start runs (guards stop extra fetches) or send the test alert, but can't read secrets or push.
- Claude pushes feature branches; pushes and merges to main are Simon's.
- `hyra` uses a non-breaking space (`\xa0`). `parse_detail` needs the listing's objektNr.
- SQLite UNIQUE treats NULLs as distinct, so dedupe uses a `COALESCE` index (in `state.db`).
- `record()` needs every `Listing.seen_at` to equal the run's `seen_at`.
- SSSB's `detaljUrl` is `http://`; alerts upgrade it to https.
- Tests that span days must allow for queue days growing (Pax, top 182, is tied on 28 Nov with 180 + 2).
- Never write real queue days into docs or plans: use placeholders.
- GitHub masks every log string equal to a secret: a short secret ("0") hides every match in public logs and shows that a secret has that value. Keep secrets long (`FV_POINTS_AT` = `<points>@<date>`). `BOOKED_IDS`'s pattern also accepts a date.
- GitHub **variables** (`vars.*`) are printed unmasked in each step's `env:` block in the public run log; only secrets show as `***`. Anything private goes in a secret (`BOOKED_IDS` moved 28 Nov).
- **Public signals leak too:** which listings get requests, the step's run time, and file sizes. Anything that varies with my days or bookings must not reach public history, logs or timing (`test_public_traces_do_not_depend_on_queue_days_or_bookings`).
- A size test needs enough alerts to grow SQLite pages, or it passes without padding.
- PyYAML reads a bare `on:` key as `True`.
- BF: the detail page has no listing id (it's matched by address and Lägenhetsnummer). The deadline comes from the list (`AnnonseradTill`). Bostad snabbt is a flag on ordinary `Hyresrätt` listings.
- BF alerts need a detail page fetched in this run (`fresh`): a stored page can be days old.
- The shrink guard compares each observation table separately: one source's growth can hide the other's loss.
