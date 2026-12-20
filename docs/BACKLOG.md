# Backlog
Ideas for later. Nothing here is in scope until Simon says "now" (then it moves to the PRD and DECISIONS.md).

## Completed

- Fixed the week 48 digest delivery bug on 30 November. The iPhone ntfy app dropped large pushes. See the [decision log](DECISIONS.md).
- Merged the six December [watch reliability fixes](reports/watch-reliability.md) and four [Heimstaden parser and setup-message fixes](reports/heimstaden-scope.md). The reliability report records the evidence on flag order and relistings.
- Merged [SSSB relisting history and weekly digest ranges](reports/sssb-relisting-digest.md) on 13 December. Each observed closure contributes to its area’s range, and each listing ID counts once.
- Merged [BF application conditions in phone alerts](reports/bf-alert-conditions.md) on 15 December (display only; Simon judges eligibility; automatic eligibility checks stay out of scope).
- Built the [Akademisk kvart watcher](reports/ak-watcher.md) (M9) on 20 December on branch `ak-watcher`; merge waits for Simon's yes.
- Built [watch hardening](reports/watch-hardening.md) on 17 December: an outside "no run in 2 h" ping (healthchecks.io, `HC_PING_URL`), SSSB repeated-state and "lead regained" alerts (state.db v2), and an SSSB detail cap of 25.

## Later
- **Dashboard box plots** (Simon, 2026-12-20, dashboard feedback): show a box (q1, median, q3) with whiskers at p10 and p90 instead of min and max, only in cells big enough that p10 and p90 are not single lettings. Min and max are each one letting, which the privacy rule forbids. The difference guard must cover the new figures.
- **Dashboard: SSSB before June 2026** (Simon, 2026-12-20, dashboard feedback): a "long view" from data already in the repo: the SSSB archive 2007–2026 (4,216 listings, the leader's days at the last archived capture, so a lower bound) and SSSB's own area statistics (`sssb_area_kotid.csv`). Each shown on its own with its caveat, never pooled with the June 2026+ figures. More detail depends on the two collector authors (koderik/SSSB-Data#1, henkejo/sssbpp#2: open, no replies).
- **SBS short-term mark** (Claude, 2026-12-19, from hotfix-sbs-parse): SBS's list stopped showing "Korttidkontrakt – Student" on 15 Dec, so the digest can't mark short-term SBS flats. Check whether the detail page says so; that would cost one detail GET per new listing.
- **Privacy audit of the published report tables** (Claude, 2026-12-17, from the M8 review; plan written 17 Dec, waits for Simon's yes: [plan](plans/report-privacy-audit.md)): the dashboard's ranges now pass a difference guard, but the history report's own tables were never checked against each other. `bf_perflat_agg` shows quartiles from 5 flats (the BF decision of 2026-12-16 says 10), and a year × type cell can differ from a district cell by one letting. Check every pair of published cells over the same homes (the guard in `dashboard_tables.guarded_ranges` can be reused) and blank or merge what fails; session D tables too.
- **Public, user-friendly website** (Simon, 2026-12-17): grow the M8 dashboard into a site we use ourselves and could, in the long run, commercialise. Before any commercial step: the SSSB June–November 2026 figures are aggregates of an unlicensed collector (Svadola/sssb-stats: needs the author's permission or must go); check SSSB's, Bostadsförmedlingen's and Förvaltaren's terms on commercial reuse of their published data; GitHub Pages is not meant for commercial sites (own hosting and domain, which also gives the page its own local storage); privacy (GDPR) the moment anything about visitors is stored server-side, e.g. alerts for other people. Ideas: Swedish version, more queues, alerts by e-mail or push for subscribers.
- Qasa source: **closed for now** (Simon, 17 Dec). Qasa answered the consent email: regular automated monitoring, even logged out and private, is scraping and not allowed without its prior approval. Simon uses Qasa's own alerts. Back only with Qasa's written consent ([report](reports/other-sources.md)).
- Co-living (Colive, Homii) as a fallback: not researched (Simon, 17 Dec: skip for now).
- **History analysis, session D: what makes a listing cheaper? (approved by Simon 16 Dec). D1 done 16 Dec ([report](reports/history-analysis-D1.md)); D2 done 16 Dec ([report](reports/history-analysis-D2.md)). Merged into main 16 Dec.** Full brief in "Session D brief" at the end of this file.
- Session D, from the internal review (D-m5): a bootstrap that also resamples each cell's baseline (residuals recomputed per resample), as a sensitivity check on the §4.7 intervals; the reported ones hold the cell medians fixed and are if anything too narrow.
- Session D follow-ups (description only, not confirmable with the D1 data): features that cover a whole area (special contracts, few photos) compared across areas against type × month; distance to the T-bana (needs an outside station list); applicant arrival curves from the snapshots, and whether late applicants have more days than early ones (angle 3); the 90-day cluster's rule (SSSB's rules page, ask Simon); test the ground-floor effect again on our own SSSB data from 2027, the first truly fresh set.

- History analysis, open after peer review (session C, [review](reports/history-analysis-review.md)): check SSSB's letting rules for 2020–2021 (minimum winning days fall to 1–5) and for the exactly-90-day summer cluster, and BF's student-flat rules for 2021 (a one-year step 6.7 → 4.3 years); these need sources beyond the local data, so ask Simon first. Then calibrate the archive against sssb-stats for 2026 (capture bias, a2), applicants by type/area/month as a demand measure (a3), the month × area level on the last-hour set (a6), the BF student trend by municipality (a7), bootstrap intervals for area cells and the fixed-mix indices (a8), and an interval or permutation check for the BF month index (m11).
- History analysis follow-ups: SSSB corridor rooms by area × deadline month and with/without own bathroom (needs the room's facilities from the listing text); re-run the level on a full year of our own data (Dec 2027); read the SSSB annual-report charts 2000–2006 by hand for the trend.
- History: compact the ~9,600 SSSB rows (26 Nov–5 Dec 2026) that differ only by `detail_url` refid; needs a one-off script past the shrink guard (Simon, 2026-12-05: not now).
- History CSVs: `fv_avg_points_2018_2025.csv` holds every 2025 row twice (the page was captured from Wayback and live); fix in `research/history/` so the table has one row per year, area and rooms. The analysis already counts them once (history-analysis session A, 2026-12-15).
- BF booked listings / lead lost: a `BF_BOOKED_IDS` secret and "lead lost" when an earlier queue date appears in the top 3 (not in M5).
- Rental market dataset: record every Stockholm listing from all watched sources (not only matching ones) for trend analysis (rent per m² by area over time, supply, queue-time trends). Caveats: first-hand rents are negotiated, so they move slowly; for investment signals, sale prices (Valueguard, Svensk Mäklarstatistik) and second-hand rents (Qasa, Blocket) say more; official sources exist (SCB rents, BF queue statistics). Simon's idea, 2026-11-26.
- Second-hand market (Simon, 2026-12-13, exploring, not decided): watch places where people post sublets and contract handovers, since friends found flats that way. Facebook groups can't be automated within the rules (Meta closed group-feed reading in the Graph API in April 2024; scraping needs a login and breaks Facebook's terms): use the Facebook app's "all posts" notifications per group instead. Simon (2026-12-13) wants to try a separate Facebook account logged in on the Mac, as an experiment to see how it works; open questions before building: Meta's terms (one personal account per person, no automated access), bans and checkpoints on new accounts, the risk of the main account being linked, whether private groups admit a blank account, and keeping session cookies and posts out of the public repo and Actions. Candidates for a GET-only, logged-out source like M6: Qasa (also carries Blocket Bostad's rentals), Samtrygg, Bostaddirekt, school/union housing boards (KTH, SSE). Needs its own rules (no queue days: newest first, price cap, minimum length) and a first look at each site's terms and robots.txt. **Update 20 Dec:** the second-hand sites are scanned ([other-sources](reports/other-sources.md), [student boards](reports/student-boards.md)); KTH and SSE have no board of their own.

## Session D brief: listing features and tactics
**Question.** Beyond type, area and month, what about a listing, or about how and when someone applies, lets a queue holder win with fewer days (SSSB), years (BF) or points (FV)? The aim is smart, rule-abiding choices: which listings to watch for and apply to, never gaming or breaking a landlord's rules. Take time, look from many angles, including unconventional ones, and report nulls as carefully as findings: "this does not matter" is useful too.

**Starting signals (exploratory, 16 Dec; each listing against the median of its area × type × deadline month, sssb-stats June–December 2026).**
- Studios ("1 rum & pentry") on the ground floor or semi-basement: about 140 fewer days (n = 80).
- Studios with move-in ≤ 14 days after the deadline: about 50 fewer days, with fewer applicants (5 vs 7; n = 120).
- Studios open only one day: about 190 fewer days, with 4 applicants against 7 (n = 20).
- Corridor rooms: nothing once the month is held constant; their short-notice and one-day listings are summer listings.
- Rent quartile, size, deadline hour and "Nyrenoverad" text: little or nothing.

About 8 features × 3 types were tried, so these are leads, not findings.

**Data, all local** (no live site without Simon's yes).
- sssb-stats raw listing JSON: `hyra`, `yta`, `vaning`, `hiss`, `inflyttningDatum`, `publiceringstexter` (HTML: classify by heading), `bildFiler`, `planlosningFil`, `lat`/`lon`, `publiceratDatum`, `deadline`, `slutresultat`, `bokadStatus`.
- sssb-stats hourly snapshots: applicant arrival curves.
- The SSSB archive 2007–2026 (`sssb_listings.csv`: `move_in`, `size_m2`, `rent`, `floor`, `flags`, `max_applicants`): the same features over 20 years, a second test set.
- Our own `history.sqlite`: flags, relistings, half-hourly states.
- BF per-flat (`history-raw/bf_perflat/bf_perflat.csv`: `m2`, `floor`, `rent`, `rooms`, `type`, `let_date`, `queue_years`, district): the same ideas for BF on 280,440 lettings, a third test set.
- Förvaltaren by area and rooms.

**Angles to cover (at least these; add more).**
1. *Unit features:* floor (ground, semi-basement, top), lift, size and rent per m² relative to the area, rent level, photos or floorplan missing, publication-text categories (renovation, "Viktigt att ta del av", individual metering, short-term or special contracts), distance to KTH/SU/T-bana from `lat`/`lon`, and the same building or objektNr coming back often (an unpopular unit).
2. *Timing and friction:* move-in lead time and move-in mid-semester vs semester start; days open (1 vs 3–4 vs 7); publication and deadline weekday and hour; holidays and exam weeks; the number of listings of the same type closing the same day (does competition spread thin when many close together?).
3. *Competition dynamics:* applicant counts and arrival curves; listings where the leader has few rivals; whether late applicants have more days than early ones (beyond the order-statistic effect, e.g. a simulation from the observed arrival curve).
4. *Second-place route:* how often SSSB's status line ends below the leader (the leader didn't take it), by type, area, month and leader's margin over second place, if the snapshots show it. Does applying when you are second pay, and how often?
5. *Relisting route:* which units get relisted, how fast, and at what level (larger flats fell 48–170 days); can a relisting be predicted (unit features, the first round's applicants)?
6. *The 90-day cluster:* characterise it (types, areas, months, move-in, text) to infer the rule behind it. Reading SSSB's rules page counts as a live request: ask Simon.
7. *Tails, not medians:* where do the cheap wins (bottom 10% of days within a cell) happen, and what do they share? A simple, interpretable model (e.g. a shallow tree or a regression with area × type × month effects) on the residual, validated out of sample.
8. *BF and FV:* the same features in BF per-flat data (floor, rent, size, new-build and short-term types, district edges, the lowest queue years per category) and FV's cheap areas.
9. *Anything else the data suggests:* write down odd patterns met along the way, then test or drop them on purpose.

**Method (so findings hold).**
- Plan first, with a pre-registered list of hypotheses, then explore on part of the data and confirm on the rest (e.g. June–September vs October–December, or a random split by listing), plus the archive and BF as independent checks.
- Report effects as days and as win probability at given queue days, with bootstrap intervals. Say how many comparisons were made, and flag anything that survives only in one split.
- Tests first on made-up data; everything a generated table; small-cell rule n < 5; unlicensed sources only as aggregates (no objektNr, address or single listing's value in the repo).

**Deliverables.**
- New tables and figures, a §4.7 "What makes a listing cheaper" with key findings, and limitations where each claim is made.
- An internal review subagent, then a revision check against the diff, as in session C.
- The private note in the Housing home: which listings to target, from what date, given Simon's days (from Housing `status.md`, never in the repo).
- Likely two sessions: D1 (plan, tests, tables, exploration with a hold-out) and D2 (writing, review, private note).
