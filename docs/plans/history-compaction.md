# Plan: SSSB history compaction, past-week digests, own-bathroom item

## Context
- **Compaction.** Until 5 December, SSSB's changing `refid` link added a row per room and run. The cause is fixed, but the old rows still make up two thirds of the SSSB table. The file is replaced on `data` every 30 minutes. This replaces Simon's "not now" of 5 December.
- **Past-week digests.** Rebuilding an old week uses today's Bostadsförmedlingen (BF) and Förvaltaren (FV) data, not that week's.
- **Own bathroom.** Simon chose to close the item (26 December).

## What compaction saves (measured in memory on the live file, 26 December)
| | Now | After | Saved |
|---|---|---|---|
| SSSB rows (`observations`) | 14,573 | 4,940 | **9,633 (66%)** |
| `history.sqlite` | 7.99 MB | 3.77 MB | **4.22 MB (53%)** |

About 0.25 MB of that comes from `VACUUM` alone. The same trial showed:
- All dropped rows are from 26 November–5 December. None is the first row of an availability period, and none follows a run in which the room was missing, so no relisting evidence is lost.
- Active rooms and deadlines are equal. SSSB facts in weeks 48–51 are equal.
- Dashboard: the same 353 listing periods, and none changes month.
- **Three expected differences:**
  1. 20 links in a rebuilt week 48 carry a newer `refid` for the same room.
  2. `final_seen_at` moves earlier for 56 periods, to when the final state was *first* seen. That is what `agg.listing_periods` already documents.
  3. The `states` count falls for 98 periods.
  The dashboard shows neither 2 nor 3. The history report uses `final_seen_at`, but it is built from the frozen 15 December copy, which stays untouched.

## Order and branches
Both branches start from `origin/main` in `../housing-watch-dev`. Each gets its own merge question.

### 1. Log and close (first commit on `history-compaction`)
- `docs/DECISIONS.md`: compaction now (replaces 5 December); this plan approved; own-bathroom item closed.
- Bathroom wording: SSSB describes corridor rooms as having their own toilet and shower, and shared ones are collective or double rooms. Seen in search results only; Hammarbyhemmet not confirmed.
- `docs/BACKLOG.md`: take the bathroom part out of "History analysis follow-ups" and keep its other two parts.
- Save this plan as `docs/plans/history-compaction.md`.

### 2. Compaction script (`history-compaction`)
New one-off `scripts/compact-history.py IN OUT`. It never edits IN and has no network access.
- **Rule**, the same as `history.record` uses today: within a room, drop a row whose `history.STATE_COLS` all equal the kept row before it, unless it starts a period in `sssb_periods`. The kept row keeps its id and `seen_at` and takes the last dropped row's link.
- Then `VACUUM`. Ids and schema v8 stay the same.
- **It refuses to write OUT unless all of these hold:**
  - every dropped row is dated 26 November–5 December;
  - every other table is identical row by row;
  - kept rows are identical except for the link;
  - `integrity_check` and `foreign_key_check` pass;
  - a second pass drops 0 rows.

**Tests first** (`tests/test_compact_history.py`, made-up data; failing output saved in `docs/reports/evidence/`):
- link-only rows collapse and the newest link is kept; a real change stays; A→B→A keeps all three;
- a relisting with the same facts stays; a new deadline or contract stays;
- other tables are untouched; a row outside the date range makes it refuse; IN is byte-identical afterwards;
- a normal `run()` on the compacted file passes the shrink guard and adds no rows for unchanged rooms.

### 3. Dry run on a copy
Fetch the live file into the scratchpad, compact it, and compare before and after:
- `active`, `sssb_deadlines` and `sssb_periods_since` for every week, plus each room's applicants and top days over time (as a sequence of distinct states);
- periods and relistings (`sssb_periods`, `agg.listing_periods`);
- the Mac digest for weeks 48–51, built with `digest_md --history … --secrets-from-env` and made-up queue values;
- the dashboard page, built from both files.

Anything beyond the three differences above stops the work. Results go in `docs/reports/history-compaction.md`.

### 4. Live swap (only after Simon's yes)
**The shrink guard needs no bypass in the code.** `run.py` compares row counts at the start and end of one run, so a swap between two runs never triggers it. The guard stays on, and the script's checks replace it for this one step.

1. Wait for a run to finish, with none queued or running and at least 10 minutes to the next :07 or :37. Avoid Sunday 16:30–18:00 (digest).
2. Fetch `data` with `scripts/fetch-data.sh` and note its commit.
3. **Backup:** copy `history.sqlite` and `state.db.enc` to `~/Documents/Personal/Housing/history-raw/own/`, named with the commit. Record SHA-256, compare with the git blobs, open the copy and check integrity and row counts.
4. Compact this exact file and repeat the step 3 comparison on it.
5. Commit the new `history.sqlite` and the unchanged `state.db.enc` **on top of** the fetched commit. Check again that no run has started, then use a plain `git push origin <commit>:refs/heads/data`. If `data` has moved, git rejects the push and nothing changes; start again at 1.
6. The next watch run replaces `data` with a single commit, as every run does today.

**Remaining risk:** GitHub's own schedule sometimes starts late and at odd times. If a run starts in the seconds around the push, its save is rejected: one red run and possibly a repeated alert. The history itself stays safe.

**Undo:** dropped ids are never reused, so the missing rows and old links can be put back from the backup without losing newer data.

### 5. Check the next run
It should be green, with the `data` file about 3.8 MB, 4,940 rows plus any new ones, `integrity_check` ok and no second shrink. Also check the run after it. Then update STATUS, BACKLOG and the report.

### 6. Past-week digests (`digest-past-weeks`)
Today, rebuilding week 49 uses later data for 387 BF and 15 FV listings.
- In `src/housing_watch/history.py`, `_bf_rows` and `_fv_rows` get an `until`: the latest row with `seen_at <= until`, as `sssb_deadlines` does. `bf_seen_since` and `fv_seen_since` pass it on.
- `_list_rows` (SBS, Heimstaden, Akademisk kvart) has the same fault and gets the same fix through one shared helper.
- Without `until` nothing changes, so alerts and the current week's digest stay the same.
- **Tests first** in `tests/test_history_{bf,fv,sbs,hs,ak}.py` and `tests/test_digest_md.py`: a queue, rent or deadline change after the week's end doesn't show in the rebuilt week; an ad first read after the week's end is left out; the current week is unchanged.
- Check: rebuild weeks 48–51 into the scratchpad and compare with the saved files, which are never overwritten.
- **Limits:** the push goes out a few minutes after 17:00 with that run's data, so a rebuilt opening can still differ slightly. A listing that closed and came back later can still show as open.

## Verification
- `./scripts/check.sh` green on both branches, and a fresh look through each diff before asking to merge.
- The dry-run comparison, the backup checks and two green watch runs after the swap.

## Questions Simon will get
1. Do the live swap? (after the dry run)
2. Merge `history-compaction` into main, and fast-forward `mac-digest-main`?
3. Merge `digest-past-weeks` into main, and fast-forward `mac-digest-main`?
