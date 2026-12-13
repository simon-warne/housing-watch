# SSSB relistings in the weekly digest

Simon approved preserving SSSB availability periods and correcting the weekly digest on 13 December 2026. A synthetic room closed at 23 and 75 queue days and returned with 32. The original phone digest reported “none closed this week”. The corrected phone summary and Mac rebuild show “Strix 23–75” and count the open room once.

The recorder opens and closes periods in the observation transaction. The digest selects the last observed state for each period by the Sunday cutoff and uses Sunday’s queue days for catch-up. The history shrink check covers the period table. Weekly ranges report the last observed top queue days before removal. SSSB does not confirm the eventual winner.

A temporary copy of public data snapshot `9811f46` migrated from schema v5 to v6 with all 11,967 SSSB observations intact. The migration seeded 163 periods from the known first sighting and most recent removal for each ID. SQLite integrity and foreign-key checks passed. Earlier gaps cannot be reconstructed from those dates.

[Original failing test](evidence/sssb-relisting-red.txt) · [Full offline check](evidence/sssb-relisting-check.txt)

**Rollout on 13 December.** Main fast-forwarded to `6fe83eb` after [feature CI passed](https://github.com/simon-warne/housing-watch/actions/runs/49149051120). The installed Mac digest LaunchAgent’s working directory now runs v6. Its checkout successfully rebuilt week 48 using a temporary copy of public history and synthetic settings. Scheduled watch and Mac execution remain to be verified.
