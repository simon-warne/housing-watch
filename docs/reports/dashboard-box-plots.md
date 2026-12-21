---
author: codex
---

# Dashboard box plots

The SSSB and Bostadsförmedlingen charts now show the median inside the quartile box. Where eligible, capped whiskers and a numeric label give the 10th and 90th percentiles. Compared types share a scale that includes the whiskers. Förvaltaren continues to show its published average.

Simon approved at least ten lettings per tail and interpolation between two ranks at both ends. With the existing percentile method this requires at least 100 lettings and excludes counts of 101, 111, 121 and so on. Two lettings can have the same value. The existing difference guard applies before a protected cell can show either whisker.

| Audited export | Rows with paired whiskers |
|---|---:|
| SSSB area and type by month range | 47 |
| SSSB type by month | 6 |
| Bostadsförmedlingen by year range | 3,835 |

All prior CSV columns matched the previous revision row for row. The rebuild found zero remaining pairwise failures. The previous decision to count three-way combinations still applies. [Audit](evidence/dashboard-box-plots/audit.txt) · [Failing regression tests before the change](evidence/dashboard-box-plots/tests-red.txt) · [Full check](evidence/dashboard-box-plots/check.txt)

Headless Chromium rendered the live baseline and feature preview at 375 and 1,366 px. The preview checks exercised multi-type comparisons, average-only Förvaltaren, paired numeric labels and horizontal overflow. Screenshots of the changed views:

| View | Mobile | Desktop |
|---|---|---|
| Legend | [375 px](evidence/dashboard-box-plots/you-375.png) | [1,366 px](evidence/dashboard-box-plots/you-1366.png) |
| SSSB areas | [375 px](evidence/dashboard-box-plots/sssb-table-375.png) | [1,366 px](evidence/dashboard-box-plots/sssb-table-1366.png) |
| SSSB months | [375 px](evidence/dashboard-box-plots/sssb-month-375.png) | [1,366 px](evidence/dashboard-box-plots/sssb-month-1366.png) |
| Bostadsförmedlingen | [375 px](evidence/dashboard-box-plots/bf-table-375.png) | [1,366 px](evidence/dashboard-box-plots/bf-table-1366.png) |

**Open for Simon.** Merge the feature branch when ready. The production box plots can be checked after the Pages deployment.
