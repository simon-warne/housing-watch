# Rebuilt past-week digests use that week's data (26 December 2026)

Part 6 of the [compaction plan](https://github.com/simon-warne/housing-watch/blob/history-compaction/docs/plans/history-compaction.md). Branch `digest-past-weeks`.

## Done
- Rebuilding an old week (`digest_md --week 2026-W49`) now shows every listing as it was known at the week's end: queue, rent, deadline and move-in. Before, all sources except SSSB showed today's data.
- An Akademisk kvart ad first read after the week's end is left out.
- The latest finished week counts as past once it ended more than 24 hours ago. Until then it uses current data, like the push.
- Alerts, the Sunday push and the scheduled Mac file are unchanged. The one exception is a Mac file built more than 24 hours late: it now shows Sunday's state.

## Checked
- Tests first ([failing output](evidence/digest-past-weeks-red.txt)).
- Weeks 48–51 rebuilt from the live history with the real settings and compared with the saved files, which were not touched:
  - **SBS:** weeks 48–50 now match the saved rows; before, 32 of 44 rows differed.
  - **Bostadsförmedlingen:** queue and rent match in every row. Only "closed" tags differ, for the reason under Limits, and in week 48 because the saved file was built on the Monday.
  - **Week 51:** no saved row is missing, and the 59 early "closed" tags are gone.

## Limits
- For every source except SSSB, the history keeps only the last removal. A listing that closed and later came back shows as open in a rebuilt week: 30 Bostadsförmedlingen rows in week 49, 12 in week 50 and 9 in week 51. The same gap adds 19 Bostadsförmedlingen rows to week 50 and 10 to week 51 that weren't listed then. This was so before too ([backlog](../BACKLOG.md)).
- The push goes out a few minutes after 17:00 with its own run's data, so a rebuilt opening block can still differ slightly.
- Layout and categories are today's, not those of the week the file was first built.
