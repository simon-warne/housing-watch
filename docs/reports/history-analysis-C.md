# History analysis, session C: peer review and revision (16 Dec 2026)

**Done**
- An independent referee (fresh Sonnet 5.5 subagent, shown only the report, tables, figures, code and tests) wrote [the referee report](history-analysis-review.md): 6 major issues, 11 minor issues and 8 missed analyses, "major revision". It found no wrong numbers among the 46 it checked and no privacy issue.
- Point-by-point author responses are in the same file. Every major issue is answered. Conclusions changed:
  - **Season:** "summer is not harder" is gone. In 2026, corridor rooms were easiest in August–September and hardest in June, and December too once the area mix is held constant. One year cannot show a season.
  - **SSSB trend:** a step around 2019–2021 with no clear easing since. The archive index without 2026 is level at about 229–244. A rule change around 2020–2021 is possible and flagged.
  - **Validity:** agreement with Nästet shows consistent collection, not the winner. The status-line gap in late Nov–Dec (19%) is unexplained.
  - **Förvaltaren:** lower than in 2018, with some rebound since 2023. It was "no clear trend".
  - **New finding:** a cluster of winners at exactly 90 days (a third of July's corridor rooms). It is not a floor: 9% of listings were won with fewer than 90 days.
- New tables: `sssb_win_share`, `sssb_level_month_fixed_area`, `sssb_status_vs_leader_month` and `fv_trend_fixed_mix`. Bootstrap intervals were added to the SSSB type and month medians, a balanced panel and applicant counts to the within-listing table, and an archive index without 2026. "Overtaken" now counts every possible nightly increment (`agg.nights_ahead`), so it is strictly a lower bound; this changes ≤ 2 listings, and own growth goes from 149 to 147.
- **Tests first:** 12 new tests, seen [red](evidence/history-analysis-C-red.txt). 101 analysis tests and 1,177 in all pass ([full check](evidence/history-analysis-C-check.txt), including gitleaks). Two rebuilds give identical bytes.
- **Revision check:** a fresh subagent compared every response with the diff and every new number with the tables. It found no wrong values, but found four overstated sentences (status line, FV direction, Kungshamra minimum days, per-listing Nästet values) and three wording slips. All were corrected (802396d).
- **Privacy fix:** commit 4f6ed42 (session B, pushed) had put Simon's real SSSB queue-day count in `DECISIONS.md`. It is redacted in 171ace9, but the value is still in the branch history on GitHub.
- The private note in the Housing home was updated (direction and season lines), outside git.

**Decided by Simon:** the session C plan (Sonnet referee; fix majors and cheap minors; backlog the rest; merge asked at the end).

**Open for Simon**
1. **Merge `history-analysis` into main?** Needs your yes. Before merging, decide on the leaked queue-day value. It is in the branch history; a fast-forward merge would put it in main's history too. Options: (a) accept it (the value was public for a day and is a single number); (b) squash the branch into one new commit on a new branch and merge that instead, then delete the old remote branch yourself (Claude can't delete or force-push).
2. m8: keep the n < 5 small-cell rule for unlicensed sources (Claude's default), or raise it to 10?
3. Follow-ups in `BACKLOG.md`. Checking SSSB's 2020–2021 rules and the 90-day cluster, and BF's 2021 student rules, needs sources beyond the local data.

**Not verified:** SSSB's and BF's letting rules for 2020–2021, the cause of the 90-day cluster, and why the status line diverged in late November–December.
