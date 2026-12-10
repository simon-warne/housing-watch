# Plan: hotfix-hs-total (2026-12-10)

## Found
- **Heimstaden**: since 17:07 UTC 7 Dec, every run gives `hs failed: ParseError(total_nr_of_objects)` (135 runs, 0 ok). One live GET today: the embedded `hose_objects_data` is now `{"objects": [...]}`. It still holds all of Sweden (422, no pagination), but 46 fields per listing are gone, among them `total_nr_of_objects`, `district_name` (our Stor-Stockholm scope), `available_from_date`, `publish_status` and `restriction`. The page no longer says "Stor-Stockholm" anywhere. `area_name`/`location` still read "Kommun - område" (e.g. "Täby - Näsbypark"); Heimstaden files some suburbs under Stockholm ("Stockholm - Salem", "Stockholm - Åkersberga").
- A failed SBS/Heimstaden fetch is retried every run, so the 1.9 MB page has been fetched 48×/day instead of 4×.
- **One-offs**: SSSB `TimeoutError` (7 Dec 17:37) and FV `EmptyRun` (10 Dec 11:07). Each lasted one run, and each sent a "run failed" ping.

## Steps (tests first in each)
A. **Heimstaden parser** (accepts the old and the new page shape):
   1. Check `total_nr_of_objects` only if present. Otherwise require ≥ 1 listing (ids stay unique).
   2. Scope: use `district_name` if present. Otherwise use the part of `area_name` before " - ", matched against Stockholm County's 26 municipalities (a code constant for the configured `Stor-Stockholm`; any other district → ConfigError). Today that is 22 listings: Stockholm 11, Täby 6, Huddinge 2, Haninge 2, Vaxholm 1.
   3. Move-in from `available_from_date_text` ("Nu / enligt överenskommelse" → none). Cross-check `available_from_date` only if present.
   4. Check `publish_status` and `restriction` only if present. A missing `restriction` means not restricted.
   Tests: new fixture (today's page, gzipped, nonces replaced) parses into 22 Stockholm County listings; a listing outside the county is left out; an `area_name` without " - " in the county check raises; the old fixture still parses as before.
B. **Back-off** (SBS, Heimstaden): a failed fetch is retried next run once. After two failures in a row the source waits its normal interval (6 h). The heartbeat is unchanged. Test: four failing runs 30 min apart → 2 fetches.
C. **Ping only for real problems**: "housing-watch: run failed" goes out on the 2nd failed run in a row (once per streak), not the 1st. Both one-offs this week would have sent nothing; a real break pings ~30 min later than now. No retries inside a run (more requests to the sites). Tests in `test_alert_failure.py`.
D. `check.sh`, review subagent, report, STATUS. Push the branch; main is yours.

## Needs your call
1. C: wait for 2 failed runs before pinging (default yes). Alternative: keep pinging on the 1st.
2. A.2: Stockholm County's 26 municipalities as the scope (default). Heimstaden's own "Stor-Stockholm" can't be read any more.
3. GitHub's Actions emails: turning them off is yours (Settings › Notifications › Actions); the ntfy ping has replaced them since 2 Dec.
