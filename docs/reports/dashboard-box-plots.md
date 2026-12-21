---
author: codex
---

# Dashboard box plots

The SSSB and Bostadsförmedlingen charts now show the median inside the quartile box. Where eligible, capped whiskers and a numeric label give the 10th and 90th percentiles. Compared types share a scale that includes the whiskers. Förvaltaren continues to show its published average.

Simon approved a minimum of 30 lettings per group. Both ends must interpolate between two ranks, which excludes counts of 31, 41, 51 and so on. Two lettings can have the same value. The existing difference guard applies before a protected cell can show either whisker.

| Audited export | Rows with paired whiskers |
|---|---:|
| SSSB area and type by month range | 192 |
| SSSB type by month | 16 |
| Bostadsförmedlingen by year range | 5,886 |

The revision only added whisker pairs to newly eligible groups. Every previously published value matched the prior revision. The rebuild found zero remaining pairwise failures. The previous decision to count three-way combinations still applies. [Audit](evidence/dashboard-box-plots/audit.txt) · [Failing regression tests before the change](evidence/dashboard-box-plots/tests-red.txt) · [Full check](evidence/dashboard-box-plots/check.txt)

Headless Chromium rendered the live baseline and feature preview at 375 and 1,366 px. The preview checks exercised multi-type comparisons, average-only Förvaltaren, paired numeric labels and horizontal overflow. Screenshots of the changed views:

| View | Mobile | Desktop |
|---|---|---|
| Legend | [375 px](evidence/dashboard-box-plots/you-375.png) | [1,366 px](evidence/dashboard-box-plots/you-1366.png) |
| SSSB areas | [375 px](evidence/dashboard-box-plots/sssb-table-375.png) | [1,366 px](evidence/dashboard-box-plots/sssb-table-1366.png) |
| SSSB months | [375 px](evidence/dashboard-box-plots/sssb-month-375.png) | [1,366 px](evidence/dashboard-box-plots/sssb-month-1366.png) |
| Bostadsförmedlingen | [375 px](evidence/dashboard-box-plots/bf-table-375.png) | [1,366 px](evidence/dashboard-box-plots/bf-table-1366.png) |
