# Sunday digest push redesign (2026-12-23)

[Plan](../plans/digest-push.md). Branch `digest-push`.

## Done
- The push title says how many rooms to apply for, or "nothing to apply for". The body lists at most 5 open rooms by deadline, then "+N more".
- One line counts SSSB rooms I could win if the move-in weren't before April. Another counts fitting rooms from the sources that never alert (SBS, Heimstaden, BF collective houses). Neither line shows at 0.
- Counts and winning ranges are only in the Mac file, which opens with the same block, with links.
- Instant alerts, digest time and catch-up are unchanged.

## Checked
- Tests first: 27 failed before the code, and 8 more before the review fixes.
- A fresh review found two serious problems, both fixed test-first:
  - The push used the SSSB list as it was at 17:00, so it could name a room that had just gone, or miss a new one. It now uses the list from the same run; the weekly counts still end at 17:00.
  - BF and Förvaltaren queues are read once, then only in the last 48 hours. Their rooms now say "check queue" until then, and they are left out of the "before April" line.
- A BF or Förvaltaren tie now says "maybe you", because it can be my own application.
- Weeks 49–51 rebuilt with the old and the first new version: below the summary heading only labels and the moved count line differ. The new opening was rebuilt again after the fixes.
- Full check green: 1,528 tests.

## Decided by Simon (23 December)
- The layout, the "before April" line, winning ranges only in the Mac file, and the same block at the top of that file.

## Limits
- Rebuilding a past week uses the latest BF and Förvaltaren data, so its opening block can differ from that week's push. Only the Mac file is affected ([BACKLOG](../BACKLOG.md)).
- Heimstaden rooms marked restricted and short-term SBS rooms count as fitting. The Mac file tags them.
- Not seen on the phone yet: the first push after the merge is the live check.
