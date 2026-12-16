# History analysis, session D1: what makes a listing cheaper (16 Dec 2026)

**Done**
- **Pre-registration first:** the [hypotheses](history-analysis/d-hypotheses.md) were committed (ac36c77) before the split was computed. Before the confirm step they changed only twice, each logged in the file's change log. First, the residual now uses the whole cell's median (44e6e5f), because a test showed the leave-one-out version inflates a true −50-day effect to −90; no outcome had been read when this changed. Second, family N was added from the explore set (e469873). BF half floors ("0,5") broke the first confirm run before any test ran, and were fixed test-first (5eea9bc).
- **Seeds are not independent of the hold-out:** the 16 Dec leads (H1–H3) were found on all of sssb-stats. Their confirm-set results are labelled "seen before". Their deciding tests are the SSSB archive 2007–2025 and BF per-flat 2010–2025 (family S).
- **Code:** `research/analysis/features.py` holds feature extraction, the split, within-cell comparisons with a bootstrap interval and a stratified permutation test, Holm correction, win shares and the tables. `load.py` reads the listing facts. `build_report --confirm` runs the confirm step. There are 12 new tables (`d_*`) and 2 new figures. The tables from sessions A–C are byte-identical after the rebuild.
- **Tests first:** 29 new tests in `tests/test_analysis_d.py`, seen red (import error, then 3 failures that exposed the residual bias and a bad fixture). 1,206 tests pass in all ([full check](evidence/history-analysis-D1-check.txt), including gitleaks). The tables were grepped for unit numbers and street names: none found.
- **Split:** 1,348 units in the explore set, 849 in the confirm set (61/39 %). Only units that closed with an applicant count, one listing per unit.
- **Exploration** (explore set only): 156 comparisons, 104 with enough listings. 24 had p < 0.05, against about 5 expected by chance. Six entered family N.

**Results of the confirm step** (`tables/d_confirm.csv`, figures `d_ground_floor`, `d_confirm`)
| id | test | effect [95 % interval] | Holm p | verdict |
|---|---|---|---|---|
| S1 | SSSB archive 2007–2025, studio (1 rum & pentry) on the ground floor | −121 days [−195, −14] | 0.0015 | confirmed |
| S2 | BF student flat, 1 room, BV or below | −0.39 years [−0.46, −0.30] (about −140 days) | 0.0015 | confirmed |
| S3 | BF ordinary rental, 1 room, BV or below | −0.01 years [−0.05, 0] (about −4 days) | 0.0015 | confirmed, but negligible |
| S4, S5 | archive: move-in ≤ 14 days, open one day | no listing with both a deadline and the feature | — | not testable |
| H1 | confirm set, studio on the ground floor | −96 days [−235, −16] | — | seen before |
| H2 | confirm set, studio with move-in ≤ 14 days | −1 day [−77, 36] | — | seen before; doesn't replicate |
| H3a/b | confirm set, studio open one day | 4 listings | — | too few |
| N1 | corridor room, busy closing day: days | 0 [−33, 0] | 0.98 | not confirmed |
| N2 | corridor room, busy closing day: applicants | −2 [−3, −1] | 0.002 | confirmed |
| N3/N4 | 1 rum & kök, semester-start move-in: days / applicants | +1 [0, 86] / +0.5 [0, 3] | 0.23 | not confirmed |
| N5/N6 | 1 rum & kök, busy closing day | 4 listings without the feature | — | not testable |

- **Expected nulls hold:** for corridor rooms, the ground floor, a short move-in and one day open show effects of 0 to −4 days, and every interval includes 0 (one day open: [−51, 0], from only 13 listings). For studios and corridor rooms, rent, size, a 16:00 deadline and "Nyrenoverad" show nothing (the last is not testable within cells).
- **Win share (raw, confirm set):** 76 % of ground-floor studios were won with at most 730 days, against 41 % of the rest (29 and 175 listings).
- **Sensitivity:** on listings sampled within 1 h of the deadline the sets are small (H1: 6 against 16), and the interval spans 0 (−20 [−308, 69]).

**What it means (to be written up in D2)**
- The ground-floor discount for studios holds in three independent sources and is about 100–150 days. In ordinary BF rentals it is about 4 days, so it applies to student housing, not to housing in general.
- The short move-in lead didn't replicate. On a busy closing day, corridor rooms draw fewer applicants, but the winner's days don't drop: the long-queue applicant still turns up.
- The raw gap for semester-start move-ins in 1 rum & kök (49 % won at 90 days or fewer against 8 %) is the summer, not the move-in date. Within cells it is not confirmed.

**Limitations**
- The archive's outcome is a capture taken before the deadline, not the final leader.
- The smallest possible p is 0.0005 (2,000 permutations).
- BF's large n makes a 4-day effect "significant".
- Features that cover a whole area (special contracts, few photos, distance) can't be tested within cells. They are described in the pre-registration, not tested.

**Decided by Simon:** the D1 plan with its defaults (60/40 split by unit; distance to KTH and SU only; SSSB rules page not read).

**Open for Simon**
1. **Session D2** (a new chat): write §4.7, run the internal review and the revision check, and write the private note.
2. The `listing-features` branch is pushed (not main). Merge after D2.

**Not verified:** why ground-floor studios are cheaper (fewer applicants is suggested: −1 applicant in the explore set, p = 0.07); the 90-day rule; whether the busy-day effect on applicants changes anyone's chance.
