# SSSB history compaction (26 December 2026)

[Plan](../plans/history-compaction.md). Branch `history-compaction`.

## Result of the dry run
Run on a copy of the live file (`data` commit 048334f, 26 December 00:07 UTC).

| | Before | After | Saved |
|---|---|---|---|
| SSSB rows (`observations`) | 14,573 | 4,940 | 9,633 (66%) |
| `history.sqlite` | 7.99 MB | 3.77 MB | 4.22 MB (53%) |

The dropped rows are from 26 November–5 December and differ from the row before them only by SSSB's `refid` link.

**Unchanged:**
- active rooms and their deadlines, in every source;
- the deadlines, applicants, top days and other facts of every room, as known at each of the 1,018 run times;
- all 312 rooms and 343 availability periods, including the 28 rooms listed more than once;
- the Mac digest for weeks 48–51 (made-up queue values), apart from the links below;
- the dashboard page, byte for byte.

**Changed, as expected:**
- 20 links in a rebuilt week 48 carry a newer `refid` for the same room.
- `agg.listing_periods`: `final_seen_at` is earlier for 56 periods (when the final state was first seen, as documented), and `states` is lower for 98. The dashboard shows neither. The history report uses `final_seen_at`, but is built from the frozen 15 December copy.

## How
- `scripts/compact-history.py IN OUT` applies the rule `history.record` has used since 5 December. It never edits IN and writes OUT only if every other table is identical, the kept rows differ only by link, the integrity checks pass and a second pass finds nothing.
- The first row of an availability period always stays.
- The shrink guard is unchanged. It compares row counts within one run, so a swap between two runs doesn't trigger it.
- 16 tests, written first ([failing output](evidence/history-compaction-red.txt)). One runs the watch on a compacted file and passes the guard.
- The swap was rehearsed against a local throwaway remote. Git rejected a push based on an outdated commit.

## Live swap
- Done 26 December 02:09 CET, between the 02:07 and 02:37 runs: `data` c04ed0f → 4905e73, a normal push. 14,573 → 4,940 rows, 7,987,200 → 3,768,320 bytes. Every dry-run comparison was repeated on that exact file, with the same result.
- **Backup:** `~/Documents/Personal/Housing/history-raw/own/before-compaction-c04ed0f-history.sqlite` (and `-state.db.enc`, still encrypted), with SHA-256 beside it. Checked against git's own copy, integrity ok, 14,573 rows.
- **Undo:** put the missing ids and old links back from the backup; ids are never reused, so newer rows stay.
- **After:** the 02:37 run, GitHub's own 02:41 start (too soon for a new fetch) and the 03:07 run, the first on the merged code, were green and saved the file as usual. The file passes its integrity check.
