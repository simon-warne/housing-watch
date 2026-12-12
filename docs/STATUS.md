# Status (overwritten at the end of every session)
Updated: 2026-12-13 CET. **Session `history-research` collection done (branch `history-research`, not merged; analysis is a later session).** Plan `docs/plans/history-research.md`, catalogue `research/history/SOURCES.md`, report `docs/reports/history-research.md`.

## history-research: resume here
- Done: Wayback fetcher (`research/history/wayback.py`), SSSB archive parser for all formats (2007–14 HTML, 2015+ feed, detail, `omrade.kotid` area stats) with 21 tests, build script `build_sssb.py`, catalogue, FV avg points 2018–25 CSV.
- Downloads (detached `history-raw/run_all.sh`) finished 23:07 12 Dec. To fetch more, rerun `wayback.py fetch <list> <dir>` (skips what exists); rebuild with `build_sssb.py <raw>/sssb_widgets <raw>/sssb_php <out>`, `build_bf.py`/`build_fv.py`/`build_hs.py <raw> <out>`.
- Done 12 Dec ~23:00: SSSB CSVs built (`research/history/sssb_*.csv`: 8,925 snapshots, 4,216 listings, 498 area queue-time rows, 2007–2026; 2019–25 from HTML cards, 2022–25 queue times now read). 2007–14 English pages fixed too (rent, top days, total): every old-page row now has rent; the 35 without top days had nobody applied.
- Done 12–13 Dec: all downloads finished 23:07 12 Dec (gaps are identical captures; 2 real 404s: one SSSB 2010 page, one BF detail 2021). BF CSVs built (`research/history/build_bf.py`, `bf_archive.py`): `bf_details.csv` 585 listings 2014–22, 285 let with winner queue start (median 7–11 yrs 2016–20); `bf_ads.csv` 14,357 ads 2021–26 with BF's similar-flat Q1/Q3; `bf_let.csv` 67 let flats (Mar 2023, Aug 2026) with exact queue years; `bf_active_queue.csv` queue by join year at 43 dates 2014–26; `bf_histograms.csv`; `bf_headlines.csv` 122 sentences. Not parsed: 2000–02 pages (queue size, daily vacancies), per-area average maps (JS/images, not in the captures).
- Done 12 Dec 23:45: FV and Heimstaden archive parsers (`fv_archive.py`, `hs_archive.py`, builds `build_fv.py`/`build_hs.py`, 15 tests). FV: 60 list captures 2016–26 (8 "no hits"), 336 snapshots, 254 listings with applicants at capture (`applicants_max` is a lower bound; the 2016 page is cp1252; "Sista anmälan: Nu" on 92 snapshots = the last day to apply is now (Simon), `deadline_now`, `days_to_deadline` 0). HS: 30 captures May 2022–Mar 2023, 557 flats (27 Stockholm region), no applicant counts; commercial skipped.
- Done 12 Dec: GitHub clones summarised in `research/history/repos.md`. sssb-stats: 2,882 SSSB listings from 10 Jun 2026 with the final leader days (≤ 5 min before the deadline for 742) and booked-status days; Nästet: Stockholm from 9 Oct (BF 720, SSSB 500), SSSB finals agree with sssb-stats (353 of 484 identical, median diff 0). No licence on either: their data stays out of git.
- Done 13 Dec: report `docs/reports/history-research.md`; fresh-subagent review, 8 findings all fixed tests first (`tests/test_history_builds.py`): FV "Nu" no longer splits a listing (259 → 254), 33 duplicate SSSB rows dropped (8,892 snapshots), unknown SSSB status = empty applicants, new `hours_to_deadline` (Wayback UTC vs Stockholm deadline: 18 within 24 h, 18 after), BF `winner_years_at_publish` (lower bound), 2012 fixtures' ViewState redacted. check.sh green, 1,005 passed.
- Next: Simon's answers to the open questions below; then merge `history-research` (Simon's yes) and plan the analysis session (compare our data from 26 Nov with the history).
- Open for Simon: BF per-flat API (1997–2026, ~30k requests at 10 rows/page) not pulled; offer a smaller slice (e.g. 1-room / student / Stockholms stad only, or histograms per area). Snapshot HomeQ "Kötider" quarterly from now on (it's overwritten)? Ask the koderik/henkejo authors for their databases?


## Where things stand
- main = 231e911 (BOOKED_IDS secret), every run green since 11:37 UTC 28 Nov. The 23:07–11:07 UTC failures were BF `Vaning: 0.5` (fixed, merged). The 02:56 `schedule` run "passed" only because every guard skipped it.
- New: the watch workflow's last step "Alert on failure" (`scripts/alert-failure.sh`) posts "housing-watch: run failed" + run URL to ntfy, once per failure streak (first attempt only; skipped if the previous counted watch run failed; cancelled/skipped/test-alert runs don't count; also on timeout). Not yet seen firing live (tested with fakes).
- Claude can push feature branches now (worked 28 Nov); main still needs Simon's yes.
- Five sources in one scheduled run, each with its own guard, heartbeat and failure isolation: SSSB and BF (alerts), FV (alerts, "FV ·"), SBS and Heimstaden (digest only, every 6 h).
- M6 Heimstaden: parses the page's `hose_objects_data` JSON (count = total), keeps `Stor-Stockholm` (20 today), watches "1 rum och kök/kokvrå" ≤ 6,000. Digest section "Heimstaden:" between SBS and BF. History schema v5. 792 tests pass. Report: `docs/reports/M6.md` part D.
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
- Detail cap of 10 (per source): raise it? BF listings closing tonight take most of the 10 slots until they close.

## Gotchas learned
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
