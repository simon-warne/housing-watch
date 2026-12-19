# Session D: pre-registered hypotheses (what makes a listing cheaper)

Written 16 December 2026, before the explore/confirm split was computed and before any outcome on the confirm set, the SSSB archive or BF per-flat was looked at for these features. This file changes only by commits that come **before** the single `confirm` step. Every change is recorded in the change log at the end, and the confirm step reads only what is listed here. Code: `research/analysis/features.py`; the list of confirmatory tests in `features.CONFIRM` must match this file (a test checks it).

## Data and outcome
- **Main set:** Svadola/sssb-stats listings (June–December 2026) that closed with at least one applicant. **Outcome:** the leader's queue days in the last sample before the deadline (`final_days`). Applicants (`final_applicants`) is the second outcome where a hypothesis names it.
- **One listing per unit:** the first listing of each objektNr in a set. Relistings are analysed separately (angle 5), so a unit's repeats don't count twice.
- **Residual:** a listing's days minus the median of its cell (itself included), where the cell is area × type × deadline month (Stockholm time) within the same set. A listing whose cell has fewer than 4 listings has no residual.
- **Within-cell comparison:** only cells that hold listings both with and without the feature count.

## Split
- A unit goes to **explore** if the first 8 hex digits of SHA-256(objektNr), read as an integer, are below 60 % of 2³², and otherwise to **confirm**. So every listing of a unit falls on the same side, and the split doesn't depend on time, so the season can't leak into it.
- Exploration reads only the explore set. The confirm set is read once, by the `confirm` step, after the last change to this file.

## Test and decision rule
- **Effect:** the median residual with the feature minus the median residual without it, in days (or applicants), with a 95 % percentile bootstrap interval (units resampled, seed fixed, 1,000 resamples).
- **p-value:** a stratified permutation test that shuffles the feature within cells (2,000 permutations, seed fixed). It is one-sided in the stated direction, and two-sided for expected nulls.
- **Families and Holm correction:**
  - *Family S (the seeds, decided on independent data):* the tests S1–S5 below, Holm-adjusted together.
  - *Family N (new hypotheses, decided on the confirm set):* at most 10 tests, listed before the confirm step and Holm-adjusted together.
- **Confirmed** means a Holm-adjusted p below 0.05 with the effect in the stated direction. Anything else stays a lead or a null. Every result is reported with its interval, whether or not it is confirmed.
- **Expected nulls (H4, H5)** are not in either family. Each is reported with its two-sided p and interval. "No effect" means the interval includes 0, and the claim is limited to effects outside that interval.
- **Win share:** for each confirmed or leading feature, the share of listings won with at most 90, 180, 365 and 730 days, with and without the feature. This is raw, not cell-adjusted, and it is labelled that way.
- **Sensitivity (not a test):** each confirm-set result is repeated on listings whose last sample was at most 1 h before the deadline.
- **Small cells:** any reported group under 5 listings keeps only its n.

## Seeds: found on all sssb-stats on 16 Dec (so the confirm set is not independent for them)
| id | population | feature | outcome | direction |
|---|---|---|---|---|
| H1 | 1 rum & pentry | floor is Bottenvåning or Sutterängvåning | days | fewer |
| H2 | 1 rum & pentry | move-in at most 14 days after the deadline date | days | fewer |
| H3a | 1 rum & pentry | open one calendar day (publication date to deadline date) | days | fewer |
| H3b | 1 rum & pentry | open one calendar day | applicants | fewer |

The confirm-set result for each seed is reported as "seen before". The deciding tests run on data not used on 16 Dec:
| id | data | population | feature | cell |
|---|---|---|---|---|
| S1 | SSSB archive 2007–2025 (`sssb_listings.csv`, outcome `last_top_days`, a capture before the deadline) | 1 rum & pentry | floor ≤ 0 | area × type × year |
| S2 | BF per-flat 2010–2025 (outcome queue years) | Studentlägenhet, 1 room | floor BV or below | kommun × stadsdel × type × rooms × let year |
| S3 | BF per-flat 2010–2025 | Hyresrätt, 1 room | floor BV or below | as S2 |
| S4 | SSSB archive 2007–2025, listings with a deadline | 1 rum & pentry | move-in ≤ 14 days after the deadline | area × type × year |
| S5 | SSSB archive 2007–2025, listings with publication date and deadline | 1 rum & pentry | open one day | area × type × year |

A deciding test with fewer than 20 listings that have the feature (in informative cells) is not run: the seed stays a lead, marked "not testable".

## Expected nulls (reported, not in a family)
| id | population | feature | outcome |
|---|---|---|---|
| H4a–c | Rum i korridor | H1, H2 and H3a's features | days |
| H5a | 1 rum & pentry, Rum i korridor | rent above the area × type median | days |
| H5b | 1 rum & pentry, Rum i korridor | size above the area × type median | days |
| H5c | 1 rum & pentry, Rum i korridor | deadline at 16:00 (vs 10:00) | days |
| H5d | 1 rum & pentry, Rum i korridor | publication text "Nyrenoverad" | days |

## Exploration (explore set only; candidates for family N)
Populations: Rum i korridor, 1 rum & pentry, 1 rum & kök. Each feature is defined in `features.py` before any outcome is read.
1. *Unit:* top floor (the highest floor seen in the building, in a building with at least 3 floors seen); no lift; stairs (no lift and floor ≥ 3); rent per m² below the area × type median; few photos (at most 1 apart from the area map); many photos (6 or more).
2. *Text categories* (from the publication text): special contract (max 4 years or waiving security of tenure), renovated, building works nearby, individual metering, ground-level notice, not owned by SSSB, no storage, view notice, protected building (Q-märkt), 2027 rent not yet set.
3. *Distance:* straight-line km to the nearer of KTH Valhallavägen (59.3472, 18.0727) and SU Frescati (59.3650, 18.0580). It is tested only across areas (within a cell it barely varies), as a table of area residuals against type × month.
4. *Timing:* move-in at the start of a semester (1 Jan–31 Jan or 1 Aug–15 Sep) vs mid-semester; deadline weekday (Monday vs other days); number of listings of the same type closing the same Stockholm day above the type's median (competition spread thin).
5. *Unit history:* the unit is listed again later in the data (descriptive only: partly a result of the outcome).
6. *Routes:* the status line below the leader (the leader declined) by feature; relisted within 30 days, by feature and by first-round applicants (0, 1–3, 4–9, 10+).
7. *The 90-day cluster:* the share won at exactly 90 days by type, area, month and feature.
8. *The tail:* the share of each feature among listings in the cheapest 10 % of residuals, against its share overall.

Only features that show an effect in the explore set (an unadjusted p below 0.05 and an interval that excludes 0) may enter family N. The count of comparisons made in exploration is reported.

## Family N: added after exploration (explore set only, 16 Dec)
Exploration made 156 comparisons: 26 features × 3 populations × 2 outcomes (`tables/d_explore.csv`). 104 had at least 5 listings on each side in informative cells, and 24 of those had p < 0.05, against about 5 expected by chance (the features overlap; for example, in 1 rum & kök a Monday deadline and a 16:00 deadline mark the same listings). Six passed the entry rule (p < 0.05 and an interval excluding 0) and form family N, Holm-adjusted together:
| id | population | feature | outcome | direction | explore effect [95 % interval] |
|---|---|---|---|---|---|
| N1 | Rum i korridor | more same-type listings close that day than the type's median | days | fewer | −53 [−99, −3] |
| N2 | Rum i korridor | as N1 | applicants | fewer | −2 [−3, −1] |
| N3 | 1 rum & kök | move-in at a semester start | days | more | +71 [8, 165] |
| N4 | 1 rum & kök | as N3 | applicants | more | +2.25 [0.5, 3.5] |
| N5 | 1 rum & kök | as N1 | days | fewer | −171.5 [−248, −15] (3 cells) |
| N6 | 1 rum & kök | as N1 | applicants | fewer | −2.5 [−4, −0.5] (3 cells) |

Also passed but kept out: Rum i korridor on the ground floor, −6.5 days [−13.5, −0.5]. It stays the expected null H4a as pre-registered and is reported there. Close but not passing (the interval touches 0): corridor rooms with no lift, a short move-in, or rent per m² below the area median; and in 1 rum & pentry, a Monday or 16:00 deadline (+0.75 applicants). One feature points both ways: in 1 rum & pentry, a busy closing day goes with +50 days [−13, 108].

Odd patterns noted (angle 9) and left for D2 as description, not tests:
- Some features apply to a whole area, so no cell holds both kinds and the within-cell design can't see them. Special contracts and few photos are 29 % and 61 % of corridor rooms overall but 64 % and 96 % of the cheapest tenth.
- Distance to campus isn't monotone. The central areas are dear (Forum, Domus, Vätan, Roslagstull), while Lappkärrsberget, about 0.7 km from SU, is cheaper than its type and month.
- The 90-day cluster is a summer pattern: 23 % of July listings in the explore set were won at exactly 90 days, against at most 7 % in other months. It is found in Rum i korridor (14 %) and 1 rum & kök (12 %), but not in a single 1 rum & pentry listing (0 of 330).
- Relisting goes with few applicants in the first round: 26 % at 1–3 applicants against 15 % at 10 or more.

## Change log
- 16 Dec 2026: first version, before the split.
- 16 Dec 2026, after exploration and before the confirm step: family N (N1–N6) added from the explore set; nothing else changed.
- 16 Dec 2026, before any outcome was read: the residual is taken against the whole cell's median, not the median of the other listings. In a made-up test with a true within-cell effect of −50 days, the leave-one-out version estimated −90, because each listing's baseline leans towards the other group. With the whole-cell median, the effect within one cell is exactly the difference of the two medians. The minimum stays the same (4 listings in the cell).
- 20 Dec 2026, after the privacy audit (no edit above this line): the audit ([report](../report-privacy-audit.md)) later blanked some published cells, so a few figures quoted here (e.g. the 104 informative comparisons and 24 with p < 0.05) can no longer all be read off `d_explore.csv`, and some interval ends mentioned here are withheld there.
