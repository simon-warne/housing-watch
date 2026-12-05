# SSSB history growth (2026-12-05)

## Done
- SSSB's `detaljUrl` gets a new `refid` on every list fetch. That made 9,563 of 10,582 SSSB rows (90%) in the public `history.sqlite` link-only: the file was 4.6 MB after 9 days and on course for GitHub's 100 MB limit in about 8 months.
- `history.record`: `detail_url` is stored but no longer counts as a change. A refid-only change updates the latest row's link in place, with no new row, so digest links stay fresh. A real change still adds a row, with the new link. No schema change.
- Tests: refid-only run adds no row and keeps the newest link and the first-seen time; a real change plus a new refid adds one row; 60 refid-only runs keep the file size flat; a removed listing keeps its last link. The run-level privacy test now gets a new refid on every fetch, like the live site. Red output before the fix: [evidence](evidence/sssb-history-growth-red.txt) (the size test grew 102,400 → 462,848 bytes).
- `./scripts/check.sh` green, 901 tests. A fresh review found no bugs; its one test gap (the privacy test never hit the new path) is closed.

## Decided by Simon
- The plan, keeping the existing link-only rows (compacting them is in BACKLOG.md).

## Open for Simon
- Merge `sssb-history-growth` into main.

## Not verified
- Live: after the merge, `history.sqlite` on `data` should grow by ~100 rows/day for SSSB instead of ~1,100. Check: `git fetch origin data && git show origin/data:history.sqlite > /tmp/h.sqlite && sqlite3 /tmp/h.sqlite "select date(seen_at), count(*) from observations group by 1 order by 1 desc limit 3"`.
- Whether old refids expire on SSSB (no longer matters for links).
