# Internal review: §4.7 "What makes a listing cheaper?"
Reviewer: a fresh subagent (Sonnet 5.5) on 16 December 2026. It read the report, the pre-registration (`history-analysis/d-hypotheses.md`), the `d_*` tables and figures, and `research/analysis/` with `tests/test_analysis_d.py`. It did not read the session notes. The section reviewed is commit 540c7ba. Author responses (session D2, same day) follow each point. The summary is at the end.

## Summary of the section
§4.7 reports a two-stage, pre-registered test of listing features:
- Three seeds from a first look (ground floor, short move-in, open one day) are decided on the SSSB archive and on BF per-flat data (family S).
- Six features chosen on a 60% explore split are decided once on the 40% confirm split (family N).
- Expected nulls and descriptive patterns are reported separately.

The headline: a ground-floor or semi-basement student studio is won with about 100–150 fewer days (S1 −121 days, S2 −0.39 years). Everything else is null, not confirmed or not testable, except that a busy closing day lowers applicants by 2 (N2).

## Overall assessment
Numbers are almost all correct against the tables, and the verdict logic follows the decision rules. Privacy is acceptable. The section overstates in several places, one range is wrong, Holm is applied over fewer tests than registered, several "does not matter" claims rest on wide intervals, and the 2026 "replication" is not independent. **Recommendation: minor revision.**

## Major issues

### D-M1. "One survives every check" overstates; "in 2026" is listed as independent support
**Where:** the closing "In plain terms" paragraph, Key finding 8, §5 and §7.

**Problem:**
- H1 is "seen before", so it isn't a replication.
- The last-hour sensitivity check is −20 [−308, 69] on 6 against 16, an interval spanning 0.
- S1 rests on 22 listings in 13 cells, with a lower bound of −14 days. "Twenty years of the archive" suggests broader coverage than that.

**Fix:**
- Say the result holds in two independent sources.
- Call 2026 "consistent, not independent".
- Give "22 archive listings".
- Replace "survives every check".

**Author response: fixed.** The heading now reads "in two independent sources". The text gives the archive's 22 studios in 13 cells and its interval reaching −14. It calls the 2026 result "consistent with this but not independent of it". The closing paragraph now reads "one is confirmed on independent data … its 2026 last-hour check is too small to say". Key finding 8, the Abstract, §5, §6 and §7 use the same wording: "22 studios", "two independent sources", "consistently in 2026"; "twenty years" is gone.

### D-M2. Holm correction is not the registered one
**Where:** §3 and §4.7.

**Problem:** `features.holm` leaves untestable tests (no p-value) out of the family, so S is adjusted over 3 tests and N over 4. The registered sizes are 5 and 6. No verdict changes, but every adjusted p is understated.

**Fix:** recompute with the registered sizes, or state the rule.

**Author response: fixed in the text; code unchanged.** The confirm set is read once, and the confirm tables must stay as that reading produced them. So instead of recomputing:
- §3 now says Holm runs over the tests that could be run.
- §4.7 gives the values with the registered family sizes: S1 and S2 0.0025, S3 0.0045, N2 0.003, N3 0.38, N4 0.46. These were checked by hand from `d_confirm.csv`'s raw p-values.

No verdict changes. The pre-registration is not edited after the confirm step.

### D-M3. "Does not matter" claims on wide intervals
**Where:** the expected-nulls paragraph, the closing paragraph, Abstract, Key finding 8, §5 and §7.

**Problem:**
- The pre-registration limits "no effect" to effects outside the interval.
- Several intervals are wide: corridor-room size up to +126; one day open down to −51; studio rent ±57; studio size up to +117; studio deadline hour −22 to +54.
- The corridor ground-floor explore signal (−6.5 [−13.5, −0.5]) is not mentioned.
- N1 is "not confirmed", not "no effect".

**Fix:** "not detected" with the bounds named; mention the explore signal; reword N1.

**Author response: fixed.**
- The paragraph is now headed "Expected nulls: what was not detected" and names each wide interval.
- For corridor rooms it says the ground floor and short move-in rule out more than about a week, gives the explore result of −6.5 days, and says that a few days' effect is possible.
- N1 now reads "no detected change … the interval allows up to about 33 fewer days", with the explore estimate of −53.
- The Abstract, Key finding 8, §5, §7 and the closing paragraph say "no effect was detected" and "the intervals for studios are wide". "Almost nothing changes what wins" is gone.

### D-M4. Mechanism and advice beyond the evidence
**Where:**
- "the applicant with many days still applies (somewhere)"
- "students' preferences or the student stock"
- "gains most by including ground-floor studios"
- "an SSSB rule … would fit"

**Fix:** mark these as hypotheses or delete them; give the 7% share within 365 days next to the advice.

**Author response: fixed.**
- The busy-day mechanism is removed. The text now says that fewer applicants need not lower the winner (the leader is one applicant) and that who applies where is not in the data.
- §5 now says "the pattern belongs to student housing (why is not shown)".
- The advice now reads "worth including" for someone a few months short, followed by "they do not open studios to short queues (7% … for a year or less, with or without the ground floor)".
- The 90-day sentence now reads "one possible reading is …".

## Minor issues

**D-m1. Status-line range wrong.**
- *Problem:* "18–26%" for corridor rooms; the table spans 14–35%.
- *Author response: fixed.* The text now says 23% overall and 18–29% in every feature group of at least 50 listings, and that smaller groups range from 14% to 35%. The rows were checked in `d_status_lower.csv`. The 26% in the draft was an error: short move-in is 29%.

**D-m2. Eight comparisons met the entry rule, not six.**
- *Author response: fixed.* The text now says eight met it, and that two were already pre-registered (the studio seed and the expected null H4a), leaving six for family N.

**D-m3. N5/N6 "not testable" vs the small-cell rule.**
- *Author response: fixed.* The text now gives the reason: 4 listings without the feature, under the five a group needs.

**D-m4. "Nyrenoverad appears in no … listing" claims more than the table shows.**
- *Author response: fixed.* It now reads "no informative cell held a listing with it".

**D-m5. The bootstrap resamples residuals with the cell medians held fixed.**
- *Problem:* the interval leaves out the uncertainty of the baseline, and "units" is wrong for BF.
- *Author response: fixed in the text.* §3 now says exactly what is resampled, that the interval is if anything too narrow, and that in BF a resampled residual is a letting. The method is the one fixed before the confirm step, so it is not changed now. A baseline-aware interval is in BACKLOG.

**D-m6. "Sparse listings" for few photos.**
- *Author response: fixed.* Now "few photos".

**D-m7. Omitted counter-signals.**
- *Problem:* the corridor ground-floor explore effect; the raw busy-day win share (44% vs 58% within 180 days); N3's upper bound of +86.
- *Author response: fixed.* All three are now in the text. The ground-floor share in the tail is in `d_tail.csv`. It is not repeated in the text, because the explore effect is already given.

**D-m8. Figure title claims all flats.**
- *Author response: fixed.* `d_ground_floor.svg` is now titled "Ground-floor student studios are won with less queue time". The subtitle still names the BF ordinary rental row.

**D-m9. Test count.**
- *Author response: checked.* `pytest --co tests/test_analysis_*.py` collects 130 tests.

**D-m10. "Area, not distance, carries the information" reads too much into about 20 areas.**
- *Author response: fixed.* Now: "on these few areas (5 to 206 listings each), distance does not order the areas' levels".

**Privacy.**
- *Problem:* rows of n = 1–2 with an attribute but no outcome: `d_cluster_90` days_open = 23, and in `d_relisting` applicants = 0 and view_notice.
- *Author response: not changed.* These rows give only n, as the small-cell rule (n < 5 → n only) requires. No unit number, address or outcome can be read from them. Simon decided on 16 December to keep that threshold (`DECISIONS.md`).

## Numbers checked by the reviewer
Every number in the reviewed text matched its table except the status-line range (D-m1) and the entry-rule count (D-m2).
- **Split and exploration:** 1,348/849; 156/104/24; 26 features.
- **Family S and the seeds:** S1–S3 and H1 with n, cells, effects, intervals and Holm p; H1 explore −158 and applicants −1 (p 0.073); win shares 76/41% and 6.9/6.9%; sensitivity −20 [−308, 69]; H2; H3a/b; S4/S5.
- **Family N:** N1–N6 values and the raw share for N3.
- **Expected nulls:** H4a–c and H5a–c.
- **Descriptive tables:** tail shares, area residuals, 90-day cluster shares, relisting shares, status-line shares for 1 rum & kök.
- **Mechanics:** permutation floor, split ratio, residual rule, one-sided/two-sided tests, `MIN_CELL`, `CHECK_MIN`.

## Summary of changes
- Every major issue is fixed in the text.
- The code changed only in one figure title. The confirm tables are unchanged, byte for byte.
- Adjusted p-values under the registered family sizes are given beside the reported ones; no verdict changes.
- Open: a bootstrap that also resamples the cell baseline (BACKLOG).

## Revision check (16 December 2026)
A second fresh subagent compared every response with the diff (540c7ba..7bd5292) and every new number with the tables. It recomputed the Holm values with the registered family sizes, and they matched. It found no wrong number other than one still in the status-line range, and five slips:
- The small-group range left out the 8 corridor listings with a ground-level notice (0%). The D-m1 response said the rows were checked, which overstated it.
- The D-M1/D-M3 response claimed the same wording in every section, but §5–§7 did not all have it.
- Key finding 8 and §5 said "consistently in 2026" without saying that the lead was found on that data.
- "Rule out" was stronger than an interval that §3 calls too narrow.
- §3 and §4.7 did not say how they relate to the pre-registration's wording: "units resampled", "six passed".

All are fixed:
- The range now reads "groups of 20–49 range from 14% to 35%, and the 8 listings with a ground-level notice had none (explore set)".
- §7 now names the 22 archived studios and the wide intervals for studios.
- Key finding 8 and §5 say that 2026 is the data the lead was found on.
- "Rule out" now reads "stop within about a week (if anything too narrow, §3)".
- §3 and §4.7 explain the pre-registration's shorthand.
- S1's upper bound is given as −13.5.
