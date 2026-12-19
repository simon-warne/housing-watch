# Referee report: What does it take to win a rental in Stockholm? SSSB, Bostadsförmedlingen and Förvaltaren, 1994–2026
Reviewer: independent referee (fresh session, different model), 2026-12-16. Read: report, tables, figures, code and tests; not the authors' session notes.
Author responses (16 Dec 2026, session C) are given under each point; the revised report is `history-analysis.md`. Summary at the end.

## Summary of the submission
The report asks six questions about winning a Stockholm rental by queue: level, trend, season, within-listing growth and relisting, student routes, and validity of the authors' own collector. It combines sssb-stats and Nästet (unlicensed, aggregates only), Wayback archives of SSSB, 280,440 BF per-flat lettings, Förvaltaren points tables and 20 days of the authors' own half-hourly data. Main claims: an SSSB corridor room is won at a median 171 leader days (June–December 2026), a studio at 721; corridor rooms have got about 40% easier since 2016–2018; BF ordinary flats doubled from 5.5 to 11.3 years (2010–2017, fixed mix) and have not eased; "summer is not harder"; the leader 24 h before the deadline is overtaken in at least 42% of listings; one listing in five is relisted within 30 days; our collector matches Nästet in 129 of 133 listings.

## Overall assessment
The work is careful and unusually transparent. The definitions in the Method section match the code, every number I checked is in a table (no arithmetic mismatches found), small-cell suppression and privacy handling work as described, and the 89 tests pass (`uv run --group research pytest -q tests/test_analysis_*.py`). The weaknesses are in inference, not bookkeeping. Several headline sentences are stronger than the evidence beside them: "summer is not harder" rests on one year and is contradicted by the report's own June figure; the size and shape of the SSSB trend depend on a 2023–2026 period that is 62% 2026 data; the validity conclusion tests agreement between collectors, not agreement with the winner, and the one check against a ground-truth proxy (status line) is weaker than the text admits; the Förvaltaren "no clear trend" is contradicted by its own table. Almost no estimate carries an uncertainty interval, and an apparent 90-day floor in the SSSB data is never discussed. All of this is fixable from existing data. Recommendation: **major revision**.

## Major issues

### M1. "Summer is not harder" is not supported, and the conclusion contradicts the report's own numbers
Where: Key finding 4, §4.3, §5, §7; `sssb_level_month_type.csv`, `figures/season.svg`.
The evidence is one year (June–December 2026). Within it, June (a summer month, and the first one in the data) is the hardest month for corridor rooms (347 days, n = 131) and July (186, n = 337) is higher than August–October (112, 104.5, 132). So early summer is harder than the autumn; only late summer is easy. The headline "Summer is not harder" and the §7 sentence "Summer is not harder" drop this. The report also cites SSSB press figures (summer 2025 corridor rooms about 10 months, against a 2024 annual median of 4 months, §4.2/§4.3) that point to summer being harder, and dismisses them as "not directly comparable" without reconciling: 10 months less 17% is about 250 days, far above any June–August value in the tables (the pooled June–August median is roughly 170 from the monthly cells). The report cannot separate season from the within-year trend, from intake timing, or from area mix (months are not area-adjusted; e.g. Lappkärrsberget alone is 415 of 1,195 corridor listings), and it says so only in a small limitations note. No month difference has an interval: Aug 112 against Sep 104.5 is read as a ranking. The BF analysis (let year × area group held constant) is better, but rooms and type mix inside a cell are not held constant, and the vacancy ratios measure stock on offer, not demand.
Fix: say "June was the hardest month and August–October the easiest in 2026; one year cannot show a season". Remove "summer is not harder" from Key finding 4, §5 and §7. Add bootstrap intervals to monthly medians, an area-adjusted month comparison (fixed area weights, as for the archive index), and reconcile the press-release summer figures with the data or drop them.

**Author response: fixed.** "Summer is not harder" is gone from Key finding 4, §5 and §7. §4.3 now says that in 2026 corridor rooms were hardest in June and December and easiest in August–September, and that one year cannot show a season. Added: 95% bootstrap intervals for every monthly median (`sssb_level_month_type.csv`, `ci_low`/`ci_high`; June 327–364 is clearly above August–October, August and September overlap); an area-fixed month index (`sssb_level_month_fixed_area.csv`, four areas, 868 listings: 332, 144, 103, 96, 131, 181, 329, so December rises to June's level); and the exactly-90-day cluster as part of the July–August low (see M5). The press figures are now set against the data (10 months less 17% ≈ 250 days, above every June–August median except June's), explained as a different definition and, for 2025, a mean lifted by the long upper tail, and used for direction only (the source does not say whether the 2025 figure is a mean or a median; a first draft of this response said "a mean", corrected after the revision check). For BF the text now says that rooms and type are not held constant inside an area group and that the month differences are descriptive (no interval or permutation test; see m11).

### M2. The SSSB corridor "30–50% easier" claim: size and path of the trend are overstated
Where: Abstract, Key finding 2, §4.2, §5; `sssb_trend_capture_fixed_mix.csv`, `sssb_trend_capture.csv`, `sssb_trend_area_avg.csv`, `sssb_trend_capture_area.csv`.
(a) The 2023–2026 index value (167.8) is built from 335 captures of which 208 (62%) are 2026; 2023–2025 contribute 50, 37 and 40. The raw yearly medians are not monotone: 394 (2016), 238 (2017), 239.5 (2018), 308 (2019), 119 (2020, n = 47), 89 (2021, n = 19), 225 (2022), 196.5 (2023), 171 (2024), 223.5 (2025), 142.5 (2026). For 2022–2025 (about 170–225) against 2017–2018 (about 240) the fall is 10–30%, not 40–50%. The decline then looks like a one-off step around 2020–2021 followed by a flat or rising path (SSSB's own Kungshamra series goes 198 → 227 from 2021 to 2025; the press figures say summer 2025 was 10 months against 4 months for 2024). "Every series we have shows … falling" is true for the late-2010s-to-2021 step but the report's wording suggests a continuing fall. (b) The archive index is not plotted. The only archive figure (`sssb_trend_capture.svg`) shows the raw medians, which are noisy and non-monotone and contradict the abstract's tidy 520 → 168. (c) SSSB's area averages are means, the rest of the report uses medians, and several points rest on one capture (Lappkärrsberget 2020, 2021, 2024 each have `captures` = 1; Jerum 2021 min_days 5; Kungshamra `min_days` 2 in 2021). "The fall happens mostly between 2020 and 2021" is read off single captures. (d) The `min_days` values of 2–5 in 2021 against a leader-days distribution that now piles up at about 90 (see M5) suggest a rule or campaign change around 2021; the report says causes are outside the data but does not flag that a rule change would make the series incomparable. (e) Archive capture timing and site (old site 2007–2014, feed 2015–2026) differ by era; the bias direction is argued only in passing.
Fix: describe the trend as a step down between 2019 and 2021 with no clear movement since; plot the fixed-mix index with n per period; show the 2023–2025 values with and without 2026; state the capture count under each SSSB-average point; check the 2021 rule history before calling it a market change.

**Author response: fixed, except the rule check.** The trend is now described as a step down around 2019–2021 with no clear easing since (Abstract, Key finding 2, §4.2, §5, §7). The archive index is shown in a table in §4.2 with n per period, and a new variant without 2026 (`sssb_trend_capture_fixed_mix.csv`, `variant` 2007–2025) gives 229 days for 2023–2025 against 168 with 2026 (it uses seven areas rather than eight, so the text compares within each variant); the 62% 2026 share is stated (193 of 309 captures in the eight areas). Captures are given next to SSSB's area averages, single-capture points are named, and the text says these are means. The `min_days` drop to 1–5 days in 2021 (2020 in between, low in most later periods but 31 at Kungshamra in 2023) is flagged as a possible change in letting rules that would make the series before and after the step not fully comparable. The old-site/feed difference is listed under limitations. Not done: checking SSSB's rules for 2020–2021, which needs sources outside this analysis's local data (added to `BACKLOG.md`). The index is shown as a text table rather than a new figure.

### M3. The validity conclusion tests agreement between collectors, not agreement with the winner
Where: Abstract, Key finding 7, §4.6, §7; `validity_sssb.csv`, `validity_diff_hist.csv`.
Our collector and Nästet both read the same SSSB page just before removal; 129 of 133 identical shows the two pipelines see the same last state, which is expected and does not show that this state is the winning value. The only check against what happened after the deadline is the status line: identical for 94 of 134 (70%), and the histogram shows 25 listings (19%) where ours is more than 30 days above the status line and 8 (6%) where it is below. In the main last-hour population (§4.4) the "lower by more than 30" share is 6%; in the 27 Nov – 10 Dec validation window it is about three times that. Neither this heterogeneity nor its cause is discussed, and §4.6 still concludes "as accurate as the best available" and the Conclusion calls it "a sound basis for following the level". Also: 44 of our 177 closed periods (and 42 for Nästet) are unmatched and not characterised, so the 129/133 is on a self-selected subset; the 4 Nästet mismatches are all large (one ≤ −31, three ≥ +31) and are not explained; the claimed "7 minutes" removal timing (`validity_timing.csv`: median 0.1224 h, p25 0.1221 h, p75 1.12 h) is a polling-phase artefact, not a latency, and the tail (a quarter later than 1 h) is omitted.
Fix: state that agreement shows consistent collection, not that the value equals the winner; report the status-line mismatch as the main validity finding and explain why it is higher in Nov–Dec; describe the unmatched listings; drop or qualify "sound basis".

**Author response: fixed.** §4.6, Key finding 7 and §7 now say that agreement with Nästet and with sssb-stats' last-hour samples shows consistent collection, not that the value is the winner's. "Sound basis" is gone. The status-line mismatch is now the main validity finding, with a new table by month (`sssb_status_vs_leader_month.csv`): in sssb-stats' own last samples, independent of ours, the status line is more than 30 days below the leader in 5–14% of listings from June to October, 15% in November and 22% in December. A first draft concluded from this that the widening was a property of the status line late in the year. The revision check showed that sssb-stats' last-hour subset has none in November (0 of 51) and that its December samples are mostly stale, so the report now says the difference is unexplained. Unmatched listings: the 41 periods without an sssb-stats match are our listings closing after 10 December, when its data end (coverage, not selection). The four Nästet mismatches are described from the histogram only (three ours higher, one lower; no per-listing values from the unlicensed source). Timing is reworded with its middle half (7 min to 1.1 h) and explained as run phase plus SSSB's removal time. Checked while answering: our stored timestamps are often around midnight because the database keeps one row per change of state, not per look; the value holds until removal, so the final value is not stale.

### M4. Within-listing inference: "applicants with many days wait until late" is not identified, and the table rows are not comparable
Where: §4.4, Key finding 5, §5; `sssb_within_listing.csv`; `agg.leader_gaps`; `build_report.sssb_within`.
(1) The leader of a set of applicants rises mechanically as more applicants arrive (a maximum of a growing sample), with no strategic delay by anyone. The report concludes "Applicants with many days evidently wait until late". Applicant counts (`antal_sokande`, already loaded) would show how much of the late rise is just more people; this is not examined. (2) The analysed set is the 1,344 listings (47% of 2,845) with a sample in the last hour, i.e. those the scheduler covered densely; no month or open-days breakdown is given, December is absent, and nothing shows that these listings are typical. (3) Rows are different populations: 72 h has 839 listings with a leader, 48 h 1,192, 24 h 1,219, 1 h 1,316 (`no_leader` and listings that opened later fall out). The fall from 58% to 13% across rows mixes the effect of time with the effect of which listings exist at that horizon (3-day against 4- and 7-day listings). (4) The ageing rule counts Stockholm calendar days from the sample date to the deadline date (`calendar_days`). A sample taken between 00:00 and the nightly increment (about 02:00–03:00, per the Method) has one more increment ahead of it than the date difference counts, so a gap of aged+1 is labelled "overtaken" although nobody applied. With many gaps of exactly 1–2 days (p25 gap at 24 h is 1) this is not negligible, and it contradicts the repeated statement that "overtaken" is a lower bound (§3, §6). (5) The final value is the last sample at most an hour before the deadline, so "overtaken at 1 h: 13%" is truncated and the real final-hour effect is unknown.
Fix: run the (4) sensitivity (tolerance +1 day), show a balanced panel (listings with a leader at every horizon), split by open days and by month, add applicant counts, and drop "evidently".

**Author response: (1)–(4) fixed; (5) not fixable from this data.** (1) "Evidently" is dropped. `sssb_within_listing.csv` now gives the median applicants at each time and at the end (5 at 24 h, 7 at the end). §4.4 makes a rough comparison: random arrival would change the leader in about 2 of 7 listings (29%) against at least 42% observed. It is stated as suggestive, not a test. (2) Coverage of the last-hour set by month is stated (75% of June's closed listings, 34% of July's, 19% of November's, none of December's), and the table is said to describe June–November. (3) A balanced panel (set "balanced", 1,190 listings with a leader at 48, 24, 6 and 1 h) gives the same shares: 54%, 42%, 23%, 14%. A split by open days was not added, because the panel already removes the composition change between rows. (4) The ageing rule now counts every night whose 00:00–03:00 window lies between the sample and the deadline (`agg.nights_ahead`, tests in `tests/test_analysis_c.py`), so "overtaken" is strictly a lower bound. It changes 2 listings (first leader 1,029 → 1,027; 6 h 296 → 295) and our own growth count (149 → 147): deadlines are at 10:00 or 16:00, so few samples fall between 00:00 and 03:00. (5) The final value is the last sample within the hour, so the true last-hour effect is unknown. The 1 h row is a lower bound, and the status line's "higher" (53 listings, 4%) shows the final minutes.

### M5. Level medians sit on an apparent 90-day floor, are shown without uncertainty, and the "now" figure mixes months
Where: §4.1, Abstract, Key findings 1 and 4; `sssb_level_type.csv`, `sssb_level_area_type.csv`, `sssb_level_month_type.csv`.
The 25th percentile is exactly 90 or 91 in almost every corridor and "1 rum & kök" cell (p25 = 90 for kök overall, 91 for corridors, 90/91 in nearly every month and area). This strongly suggests a minimum of 90 queue days to apply, so a large share of listings are won at the lowest possible value. The report does not mention this. Consequences: medians of 104–135 days are within a few weeks of the floor; differences such as 104.5 vs 112 are meaningless; the "fixed-mix" index and "40% fall" are compressed from below; the more useful quantity for a reader (what share of listings are won with N days) is invisible. No cell has a confidence interval; the monthly cells use rooms in the same corridor as independent. The headline 171 pools June–December and is dominated by July–August (636 of 1,195 corridor listings), whereas "now" (November 177, December 205) is higher, and the three measures differ by more than "up to 35 days" outside corridor rooms (kök 147.5 / 100 / 122; kollektiv 335 / 500 / 211).
Fix: verify and state the floor; add "share won at ≤ 90, ≤ 120, ≤ 180, ≤ 365 days" by type and area (see a1); add intervals; state the level for the most recent two months next to the pooled figure.

**Author response: fixed in substance; the floor is a cluster.** The data show no floor (9% of listings were won with fewer than 90 days) but a cluster at exactly 90: 12% of corridor rooms and of "1 rum & kök", a third of July's corridor rooms, under 1% of corridor rooms from September (a few "1 rum & kök" still later). §4.1, §4.3 and §6 now say so and that medians near 90 mean little. Added a win-share table (`sssb_win_share.csv`, ≤ 90/120/180/365/730 days by type and month; a1), the level for November (177, interval 174–189) and December (205, 186.5–341.5) next to the pooled figure ("in November–December no corridor room went for 120 days or fewer"), and bootstrap intervals for the type and month medians. The method notes that the interval treats rooms in one corridor as independent. The "up to 35 days" sentence now names the larger differences for "1 rum & kök" and "Rum i kollektiv". Not done: intervals for area cells and for the fixed-mix indices (a8, `BACKLOG.md`).

### M6. Two trend verdicts are contradicted or not shown by the tables (Förvaltaren; BF student flats)
Where: §4.2 "Förvaltaren: no clear trend"; "BF student flats eased"; `fv_trend.csv`, `bf_trend_fixed_mix.csv`.
FV average points fall in every size from 2018 to 2025: 1 room 4,704 → 3,969 (−16%), 2 rooms 6,640 → 5,068 (−24%), 3 rooms 6,449 → 4,886 (−24%), 4 rooms 8,027 → 5,619 (−30%), with 2018 and 2023 each having at least 100 contracts per size. "No clear trend" is not what the table shows. The cited reason (changing area mix) could have been tested: the committed FV file is by area, so a fixed-area index is possible and was not built, although it was built for BF and SSSB. For BF student flats the fixed-mix index goes 6.76 (2020) → 4.59 (2021; 6.67 → 4.32 since the privacy audit), a 2.2-year step in one year, then flat; such a step is more typical of a rule or definition change (or the pandemic intake) than of a market easing, and the report presents it as "eased" without comment. The 2010 value (n = 99 of 372) is also thin.
Fix: build the FV fixed-area index and report its direction; qualify the 2021 BF student break and check the BF rules for that year.

**Author response: fixed for FV; BF qualified, rule check open.** A fixed-area FV index is built (`fv_trend_fixed_mix.csv`: areas with at least five contracts every year, 2024 left out as incomplete). Every size falls from 2018 to 2025: one room −37% (2 areas), two rooms −24% (5), three rooms −16% (5). The verdict is now "lower than in 2018, with some rebound since 2023": two rooms rose 28% from 2023 to 2025 at fixed areas, one room 17% in the raw figures, and the one-room index rests on 2 areas holding 18 of 2018's 37 contracts. The cells are few and the figures are means. BF student flats are now described as a one-year step (6.8 → 4.6 years, 2020 → 2021; 6.7 → 4.3 since the privacy audit) that may be a rule or definition change or the pandemic-year intake, not a trend, and the thin 2010 cell (99 of 372) is stated. Checking BF's 2021 rules is in `BACKLOG.md`.

## Minor issues

### m1. Key finding 1 range does not match the section
"From 109 days at Lappkärrsberget to 407 at Forum": §4.1 and `sssb_level_area_type.csv` have Flemingsberg corridor rooms at 91 days (n = 23), below Lappkärrsberget. State both or say "among large areas".

**Author response: fixed.** Key finding 1 names Flemingsberg (91) and Lappkärrsberget (109).

### m2. Volume claim is not an order of magnitude
§4.5: "volume differs as much". By the report's own numbers about 2,845 SSSB listings in about six months (about 5,700 a year, including family flats and relistings) against about 3,600 BF student lettings a year is a ratio of about 1.6. Also the `routes.csv` column is headed "Lettings" but counts closed listings: a listing whose leader declined and was relisted (21%) counts twice and was not let.

**Author response: fixed.** "Volume differs as much" became "volume is of the same order" (about 5,700 SSSB listings a year at the June–December rate against about 3,600 BF student and student-corridor lettings). The `routes` column in the report is "n (period)" with listings/lettings/contracts spelled out, and the text says SSSB counts closed listings, relistings twice.

### m3. Relisting conclusion omits the larger-flat types
§4.4 concludes "roughly the same level, not reliably cheaper", citing three types. Other types in `sssb_relisting.csv` fall markedly (2 rum & kök −145, 3 rum & kök −170.5, 3 rum & pentry −148; n = 10–19). Mention them as small-n signals. The relisted share (21%) includes listings nobody applied for; the 10 of 177 own periods (5.6%) are a different definition (no removal in between) and should not sit next to it as a comparison.

**Author response: fixed.** The larger types are added as small-n signals (−145, −170.5, −48 days), and the conclusion is limited to the main types. The text notes that the 21% includes listings nobody applied for. Our own 10 of 177 is now described as a narrower event that can't be compared.

### m4. Figures: n and bound labelling
`season.svg` and `within_listing.svg` have type-level n only; no n per month point (Dec n = 48, last-hour Nov n = 17) or per horizon (839 to 1,316). The right panel of `within_listing.svg` ("Share where someone with more days applied later") omits that this is a lower bound. `routes.svg` plots FV means as diamonds beside medians; fine, but say so in the axis or note. There is no figure for the fixed-mix archive index that carries the abstract's 168-day figure (M2). `sssb_level_area.svg` states n per area; confirmed.

**Author response: partly fixed.** The within-listing figure's right panel now says "at least" and plots only the full set. The archive index is a table with n in §4.2, not a figure. Per-month n is not added to the season figure: monthly n and intervals are in §4.3 and `sssb_level_month_type.csv`.

### m5. "Area and type together explain more of the variation than month does" (§4.1) has no table
No variance decomposition or comparison exists in the tables. Add one or remove the sentence.

**Author response: fixed.** The sentence is removed.

### m6. Own-data growth is left-censored
`sssb_growth_own.csv` compares the final leader with the first leader our watch saw, but the watch began on 26 November, so listings open before then are measured from an arbitrary point. "Our own 177 listing periods show the same" is not a replication of the sssb-stats "first leader" row.

**Author response: fixed.** §4.4 says our watch began on 26 November, so the first leader we saw is left-censored and is not a replication.

### m7. "Slightly easier" studios
§4.2 calls studios "slightly easier" and Kungshamra falls 825 → 638 (−23%), the archive index 639 → 537 (−16%); Lappkärrsberget is flat (−3%). Say "somewhat, and unevenly".

**Author response: fixed.** "Somewhat easier, unevenly", with −23% and −3%, and the index without 2026.

### m8. Small cells from unlicensed sources
Tables from sssb-stats show area × type and month × type medians for cells as small as n = 5, which approach individual values. They are aggregates as promised, but a stricter threshold (for example 10) is a safer line for unlicensed data. No private values, queue days, addresses or objektNr were found in any table; `validity_diff_hist.csv` and the others are bins only.

**Author response: not fixed.** The approved plan's small-cell rule (n < 5 → n only) applies to every source. A median, quartile or share of five or more listings does not reveal any one listing's value, and the unlicensed sources appear only as such aggregates, with no objektNr, address or single value. A stricter threshold for some tables only would make the tables inconsistent with each other. Left for Simon to decide (session C report).

### m9. Area advice not supported
§5: "the choice of area, not waiting, is what shortens the path" (BF). Area medians describe who won, not what a marginal applicant needs, and are confounded by flat age, size and type within a municipality (only one-room flats were compared). State as "winners in X had shorter queues".

**Author response: fixed.** §5 now says that municipal medians are winners' queue times, which also reflect the flats let there, and show where shorter queues have won, not what a given applicant needs.

### m10. BF routes and level use different periods
`routes.csv` uses 2025 only, `bf_level.csv` 2025–2026, and the text mixes them (4.0 vs 4.37 years for student flats). Say which is which.

**Author response: fixed.** §4.5 states that routes use BF lettings in 2025 (the last full year) and §4.1 uses 2025–2026.

### m11. Season index for BF
`bf_season_month.csv` holds let year and area group fixed but not rooms or type mix inside; 31% of student flats are let June–August, and January–February (5.16, 5.03) are also high. Add interval or permutation check before "about a year less".

**Author response: partly fixed.** §4.3 says that rooms and type are not held constant inside an area group, that January–February are also high, and that the differences are descriptive. No interval or permutation test (`BACKLOG.md`).

## Do the conclusions follow?
**Q1 Level: follows with caveats.** The medians match the tables and the three measures are shown. Missing: the 90-day floor, intervals, a current-months figure, and honest treatment of how far (a)/(b)/(c) differ outside corridor rooms (M5).
**Q2 Trend: follows with caveats for SSSB and BF ordinary; does not follow for FV.** BF's fixed-mix result is well built and honestly bounded (29–54% coverage). SSSB's direction (a step down around 2020–2021) is supported, its magnitude and later path are not (M2). FV "no clear trend" contradicts the table (M6); BF student break needs a rule check (M6).
**Q3 Season: does not follow as stated.** One year, June hardest, area mix and trend unadjusted, no intervals (M1). The BF student-flat pattern is the best-supported seasonal result and the vacancy seasonality is credible as a supply pattern.
**Q4 Within a listing: follows with caveats.** Large late rises are real in these data. The mechanism, the "at least" bounds and the cross-row comparison are not secure (M4). Relisting counts (21%) check out; the "same level" reading omits the larger types (m3).
**Q5 Routes: follows with caveats.** The ordering of routes is robust to every caveat I can think of; the cross-source scale is honestly labelled. The "volume" sentence is not supported (m2).
**Q6 Validity: does not follow as stated.** The data show the collectors agree with each other, not that the value is the winner's; the status-line comparison is weaker and not explained (M3).

## Missed analyses within scope
### a1. Probability-of-winning curves
For each type, area and recent month, the share of listings won at ≤ 90, 120, 180, 365, 730 days. This is the question a student with N days actually asks, avoids the median-near-floor problem, and needs only existing tables' inputs.

**Author response: done.** `sssb_win_share.csv`, summarised in §4.1.

### a2. Calibrate the archive against sssb-stats
Archived listings in 2026 carry `objekt_nr` and `published`, so they can be joined to sssb-stats finals. This measures the capture bias (archive last_top_days against final) by type and capture timing and allows a corrected 2007–2026 series, or a bias bound for M2. The archive also holds `max_top_days` and `n_snapshots`, unused; they allow restricting to listings with late captures.

**Author response: not done.** Worth doing: joining 2026 archive captures to sssb-stats finals would measure the capture bias. It is a new analysis beyond this revision (`BACKLOG.md`). The text now leans on the index without 2026 and calls the archive evidence of direction only.

### a3. Applicant counts as a demand measure
`final_applicants` and own `applicants` are loaded and never reported: applicants per listing by type, area and month, and the share arriving in the last 24 h. This tests the mechanical order-statistic story in M4 and offers a demand-side reading of the seasonal pattern.

**Author response: partly done.** Applicants at each time and at the end are in `sssb_within_listing.csv` and used in §4.4. Applicants by type, area and month as a demand measure are in `BACKLOG.md`.

### a4. Fixed-area FV index
The FV file is by area and rooms; build the same fixed-mix index used for BF and SSSB.

**Author response: done.** `fv_trend_fixed_mix.csv`, §4.2.

### a5. Sensitivity of the ageing rule
Re-run `leader_gaps` with a +1 day tolerance and with samples restricted to 03:00–23:59; report both next to the main figure.

**Author response: done differently.** The conservative rule replaces the old one rather than sitting beside it. The difference is at most 2 listings at any time and is reported in M4.

### a6. Month composition of the last-hour set and month × area
Show by month the share of listings that reach the last-hour criterion, and re-compute the monthly level on the last-hour set only for months where it exists, with area weights fixed.

**Author response: partly done.** The month composition of the last-hour set is stated in §3 and §4.4. A month × area level on the last-hour set is in `BACKLOG.md`. The area-fixed month index (all last samples) is done.

### a7. BF trend by municipality and size for students
`bf_perflat_agg.csv` supports a student-flat trend by municipality (Huddinge 2.8, Stockholm 4.2) which would test whether the 2021 break is general or local, and whether the area difference is stable over time (m9).

**Author response: not done.** In `BACKLOG.md`, together with the BF 2021 rule check.

### a8. Intervals everywhere
Bootstrap medians and index values (resampling listings; for the fixed-mix indices resampling cells and listings); this is cheap from the existing inputs and is the single most useful addition to the tables.

**Author response: partly done.** Intervals for SSSB medians by type and by month. Intervals for area cells and the fixed-mix indices are in `BACKLOG.md`.

## Numbers checked
*Author note: rows 31 and 33 show the values before the ageing-rule change (M4 (4)); they are now 1,027 (76%) for the first leader, 295 at 6 h, and 147 of 177 (83%) for our own growth.*

| # | Claim | Report section | Source table | Match |
|---|---|---|---|---|
| 1 | Corridor median 171, 91–352, n 1,195 | Abstract, §4.1 | sssb_level_type.csv | yes |
| 2 | 1 rum & pentry 721, 455–1,029, n 634 | Abstract, §4.1 | sssb_level_type.csv | yes |
| 3 | Last-hour 136 (550), status 152 (1,181), own 207 (75) corridor | §4.1 | sssb_level_type.csv | yes |
| 4 | 1 rum & kök 147.5 / 100 (246) / 122 (487) / 179 (42) | §4.1 | sssb_level_type.csv | yes |
| 5 | 2 rum & kök 845.5 / 920 (71) / – / 1,190.5 (10) (status line withheld since the privacy audit) | §4.1 | sssb_level_type.csv | yes |
| 6 | 68 of 2,845 closed listings nobody applied for (2,845 − 2,777) | §3 | sssb_open_days.csv, sssb_level_type.csv | yes |
| 7 | Lappkärrsberget 109 (415), Forum 407 (123), Roslagstull 266.5 (74), Flemingsberg 91 (23) | §4.1 | sssb_level_area_type.csv | yes (Key finding 1 omits Flemingsberg, m1) |
| 8 | Studios Strix 357 (45), Flemingsberg 477 (49), Idun 804.5 (164) | §4.1 | sssb_level_area_type.csv | yes |
| 9 | Kök Lappkärrsberget 116 (236), Kungshamra 167.5 (164) | §4.1 | sssb_level_area_type.csv | yes |
| 10 | BF one-room student 4.0 (1.7–6.4, 5,530); corridor 1.9 (288) | §4.1 | bf_level.csv | yes |
| 11 | BF ordinary 1-room 5.5 (4,794), 2-room 8.3 (9,888); Ungdom korttid 1-room 5.6 (2,215) | §4.1 | bf_level.csv | yes |
| 12 | Municipalities: Stockholm 9.6 (1,755), Solna 9.8 (120), Sundbyberg 2.8 (305), Nacka 3.6 (265), Huddinge 5.4 (205); student 4.2 (4,642), 2.8 (501) | §4.1 | bf_level_area.csv | yes |
| 13 | FV 2025 one room 3,969 (92); Rissne 2,193 (7), Hallonbergen 2,243 (39), Centrala 6,487 (18) | §4.1 | fv_level.csv, fv_trend.csv | yes |
| 14 | FV own applicants 50.5 (28), 87 (23) | §4.1 | fv_own_applicants.csv | yes |
| 15 | Kungshamra corridor 334 → 198 → 227; Lappkärrsberget 349 → 288 → 190 → 191; Jerum 393 → 200; Fyrtalet 414 → 236 | §4.2 | sssb_trend_area_avg.csv | yes |
| 16 | Archive fixed-mix corridor 517/527/318/242/168 (n 328/459/238/250/309) | §4.2 | sssb_trend_capture_fixed_mix.csv | yes |
| 17 | Studio index 639, 831 (31), 696, 703, 537 (181) | §4.2 | sssb_trend_capture_fixed_mix.csv | yes |
| 18 | Kungshamra studio 825 → 638; Lappkärrsberget 775 → 752, low 657 | §4.2 | sssb_trend_area_avg.csv | yes |
| 19 | BF ordinary raw 3.0 (1997), 4.8 (2010), 10.1 (2019), 8.0 (2026, 10,874) | §4.2 | bf_trend_year_type.csv | yes |
| 20 | Fixed mix 5.5 (2010), 8.0 (2013), 11.3 (2017), 11.1–11.8 after; 79 cells (as reviewed; since the privacy audit 5.6, 8.2, 11.4, 11.2–11.7 from 42 cells) | §4.2 | bf_trend_fixed_mix.csv | yes |
| 21 | 79 cells cover 54% (2010) and 29% (2026) of lettings (3,091/5,683; 3,164/10,874) (as reviewed; since the privacy audit 42 cells, 38% and 19%) | §4.2 | bf_trend_fixed_mix.csv | yes |
| 22 | Student fixed mix 5.9, 7.7, 4.6, 4.6–4.9 (as reviewed; since the privacy audit 6.0, 7.7, 4.3, 4.2–4.5 from 6 cells); raw 6.0, 5.0, 4.4 (3,454); corridor 3.5 → 2.1 (150) | §4.2 | bf_trend_fixed_mix.csv, bf_trend_year_type.csv | yes |
| 23 | FV 4,704 (37), 3,383 (104), 3,969 (92); 2 rooms 6,640 → 5,068; 2024 68 contracts | §4.2 | fv_trend.csv | yes (verdict "no clear trend" disputed, M6) |
| 24 | Corridor by month 347 (131), 186 (337), 112 (299), 104.5 (174), 132 (111), 177 (95), 205 (48) | §4.3 | sssb_level_month_type.csv | yes |
| 25 | Studios 575, then 719–814; kök 89 June, 279 August (67) | §4.3 | sssb_level_month_type.csv | yes |
| 26 | Last-hour corridor 96–111 Jul–Sep, 201 Nov (17) | §4.3 | sssb_level_month_type.csv | yes |
| 27 | Vacancy ratios Jul 1.72, Feb 1.37, Dec 1.31, Aug 1.26, Jan 1.24; Mar–May 0.74–0.76; Sep–Nov 0.87–0.92; 1,091 captures | §4.3 | sssb_season_vacancies.csv | yes |
| 28 | BF student June 4.50, July 4.53, March 4.55, Sep 5.50, Oct 5.51, Aug 5.23; 31% June–August | §4.3 | bf_season_month.csv | yes |
| 29 | Ordinary 8.19–8.52, 119,569 lettings; Korttid 9.35–9.57 vs 9.84–10.17 | §4.3 | bf_season_month.csv | yes |
| 30 | Open days 1,347 / 1,274 / 114 / 95 | §4.4 | sssb_open_days.csv | yes |
| 31 | Within-listing table: 1,344; 91; 1,029 (77%); 53; 72 h 839/22/490/63; 48 h 1,192/9.5/648/90; 24 h 1,219/1/516/107; 6 h 296/83; 1 h 175/65 | §4.4 | sssb_within_listing.csv | yes |
| 32 | Corridor 24 h overtaken 178 of 519 (34%); studios 136 of 291 (47%); p75 gaps 13.5 and 144 | §4.4 | sssb_within_listing.csv | yes |
| 33 | Own growth median 177, 149 of 177 (84%) | §4.4 | sssb_growth_own.csv | yes |
| 34 | Status line same 1,147 (85%), higher 53, lower 1–30 61, lower >30 78 (6%), studios 29 of 328 (9%) | §4.4 | sssb_status_vs_leader.csv | yes |
| 35 | Relisting 524 of 2,549 (21%), 7 days; 199/1,076, 81/582, 164/481; pairs 197/81/107; medians 117 vs 198 (−4), 496 vs 600 (+1), 138 vs 100 (+16); own 10 of 177 | §4.4 | sssb_relisting.csv | yes |
| 36 | Routes table (all 13 rows: 0.40, 0.47, 0.92, 1.97, 2.10, 2.31, 4.37, 5.06, 5.89, 8.32, 10.87, 10.89, 13.36 and quartiles/n) | §4.5 | routes.csv | yes |
| 37 | Corridor median at or below 183 days in 4 of 7 months | §4.5 | sssb_level_month_type.csv | yes |
| 38 | Nästet 129 of 133 identical | §4.6 | validity_sssb.csv | yes |
| 39 | sssb-stats last-hour 21 of 24; all 48 of 135, within one day 98; p90 +167 | §4.6 | validity_sssb.csv | yes |
| 40 | Status line identical 94 of 134 | §4.6 | validity_sssb.csv | yes |
| 41 | Removal detected median 7 min (n 126); last sample median 12 h | §4.6 | validity_timing.csv | yes (0.1224 h; tail omitted, M3) |
| 42 | 177 closed own periods; 12,482 observations; 280,440 BF flats; 2,882 listings; 1,091 captures | §2 | sssb_level_type.csv (own n sum), inputs.csv | yes |
| 43 | 89 tests | §3 | `uv run --group research pytest -q tests/test_analysis_*.py` | yes (89 passed) |
| 44 | Archive 2023–2026 index n = 309 from 2026-dominated captures | §4.2 | sssb_trend_capture.csv (2026: 208 of 335 in the eight areas) | not stated in the report (M2) |
| 45 | "Volume differs as much" (order of magnitude) | §4.5 | sssb_open_days.csv, routes.csv | no (ratio about 1.6, m2) |
| 46 | "Key finding 1: from 109 days at Lappkärrsberget" | Key findings | sssb_level_area_type.csv | partly (Flemingsberg 91, m1) |

## Author's summary of the revision
All six major issues are answered. M1, M2, M3 and M6 change conclusions: the season claim, the shape of the SSSB trend, what validity shows, and the Förvaltaren trend. M4 and M5 change the methods: a strictly conservative ageing rule, a balanced panel, applicant counts, intervals, and the exactly-90-day cluster. New tables: `sssb_win_share`, `sssb_level_month_fixed_area`, `sssb_status_vs_leader_month` and `fv_trend_fixed_mix`; intervals added in `sssb_level_type` and `sssb_level_month_type`; `variant` added in `sssb_trend_capture_fixed_mix`; `set` and applicant columns added in `sssb_within_listing`. 101 analysis tests, 12 of them new and seen failing first (`docs/reports/evidence/history-analysis-C-red.txt`). Two rebuilds give identical bytes. Not done, and in `BACKLOG.md`: the SSSB and BF rule checks (2020–2021, the 90-day cluster), archive calibration (a2), applicants as demand (a3), month × area on the last-hour set (a6), the BF student trend by municipality (a7), intervals for indices and areas (a8), and a test for the BF season (m11). One point is declined: m8, which is left for Simon. A fresh check of the revision against these responses found no wrong table values and no privacy issue. It did find four overstated sentences: the status-line conclusion (M3), the FV direction (M6), Kungshamra's minimum days (M2) and per-listing Nästet values. It also found three wording slips: the press figures, the 90-day cluster and the December month. All are corrected in the report and in the responses above.
