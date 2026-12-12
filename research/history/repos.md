# Other people's collectors (GitHub clones)

Clones in `history-raw/github/` (not in git). Read on 12 Dec 2026; nothing from them was run.
None of the three SSSB/Nästet data repos has a licence: **their data stays out of this public
repo**, and only our own summaries go into the report.

## Svadola/sssb-stats: the best SSSB source for 2026

- **What:** hourly poll of SSSB's widget API from **10 Jun 2026**, plus a "deadline watch" that
  samples every 2 min, and every 15 s in the last 5 min before a deadline. A dashboard on GitHub Pages.
  Shallow clone, 730 MB (images and floor plans).
- **Data:** `data/listings/<objektNr>__<published>.json`, one file per listing (2,882, published
  8 Jun – 10 Dec 2026): type, m², rent, floor, lift, area, move-in, deadline (with time), coordinates,
  `slutresultat` = leader's days, applicants and time of the last sample before the deadline, and
  `bokadStatus` read after the deadline ("bokats av N personer, varav den med flest ködagar just
  nu har X ködagar"). `data/snapshots/YYYY-MM.csv` = `ts, listing_key, kodagar, antal_sokande`
  (133k rows). `docs/data.json` holds one row per listing, with `sekunderForeDeadline`.
- **Quality:** 2,845 of 2,882 have a final value. It was sampled ≤ 5 min before the deadline for
  742, 5–60 min for 661 and more than 1 h for 1,442 (GitHub's cron is late here too, as it is for
  us). `bokadStatus` days equal the final value for 1,952 of 2,747, lower for 492, higher for 303
  (median difference 0). "Just nu" means the figure keeps growing after booking.
- **Figures (booked top bidder's days, Jun–Dec 2026):** corridor room median 152 (p25 90,
  p75 336, n 1,181); 1 rum & pentry 692 (433–1,013, n 631); 1 rum & kök 122 (90–314, n 487);
  2 rum & kök 826 (n 136); 2 rum & pentry 776 (n 96). Corridor median by deadline month:
  Jun 347, Jul 186, Aug 112, Sep 105, Oct 132, Nov 177, Dec 205 (the summer intake is easier).
  The "1 rum & kök" low median needs a look by area (Birka and other outer areas?) before it is trusted.
- **Use:** the main source for "what did a listing take" in 2026. It overlaps our own SSSB data
  from 26 Nov, so it can check our final values.

## ivarhak/Nastet-Stockholm-Student-Housing-Finder, `data` branch

- **What:** a multi-city student-housing finder. History from **9 Oct 2026**, observations a few
  times a day (Stockholm median 1 observation per listing, max 42).
- **Data:** `history/<city>/closed-YYYY-MM.json` (closed listings with an `obs` list of
  `[ts, leader_days, applicants]`), `open.json`, `units.json` (relistings of one flat),
  `daily.json` (per provider per day: available, new, median leader days, median rent per m²).
- **Stockholm:** 1,263 closed + 177 open: BF 720, SSSB 500, BF youth 39, SBS 4. Only SSSB has
  `final_days`; BF has no queue figures (BF shows them only after letting). SSSB `deadline` is
  always null; `final_days` is the last observation, a median 7.7 h before the deadline (< 1 h for
  84 of 484). Göteborg (SGS, 520) and Lund (AF Bostäder, 410) have listings without queue figures.
- **Cross-check with sssb-stats:** 484 of 500 SSSB listings matched (address + flat number,
  deadline ±3 days). 353 have the same final value; the median difference is 0 and p90 +7.5 days.
  The two collectors agree, so either one can fill gaps in the other.
- **Use:** the BF listings (rent, m², floor, area, Oct–Dec 2026) and `units.json` relistings.
  For SSSB it adds little beyond sssb-stats.

## koderik/SSSB-Scraper (Nov 2022)

One afternoon, 2 Nov 2022 (15:19–15:45, every minute): `sssb.csv` has 925 rows of address, m², rent,
applicants, leader days and time for ~37 listings; `time_series.csv` has the leader days per minute.
A single 2022 data point; the leader days didn't change during those 26 minutes. Low value.

## GarboHe/Swedish-Apartment-Scraper (MIT, ~Aug 2025)

`output.csv`: 85 SSSB listings from one Selenium run (room type, address, rent type, area, m²,
rent, move-in Sep 2025, "90 (4st)" leader days, floor), plus a Power BI file. One snapshot,
taken long before the deadlines. Low value; usable as one 2025 point (MIT licence).
