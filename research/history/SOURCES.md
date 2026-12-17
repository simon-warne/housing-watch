# Historic data: source catalogue (history-research, 12 Dec 2026)

Every source found for data before our own watcher started on 26 Nov 2026, including the ones that turned out to be empty. Raw downloads are in `~/Documents/Personal/Housing/history-raw/` (not in git). The cleaned tables are in this folder. Value: **high** = a series by area or listing; med = yearly headline figures or a single snapshot; low = anecdote or context.

Status: ✅ collected and parsed · ⬇ downloaded, not parsed yet · ⏸ found, not collected (reason given) · ✗ checked, nothing there.

## SSSB

| Source | Holds | Range | Value | Status |
|---|---|---|---|---|
| Wayback: SSSB `/widgets/` listing feed (`objektlistabilder`/`objektlista@lagenheter`), both sssb.se and minasidor.sssb.se | Every listing in the capture: area, address, type, m², rent, floor, move-in, flags, **top queue days and number of applicants at capture time** | 2015-06 → 2026-12, ~300 captures, irregular | high | ✅ `sssb_snapshots.csv`, `sssb_listings.csv` |
| Wayback: `omrade.kotid` widget on the area pages | **SSSB's own average, min and max winning queue days per area and room type over the past 12 months** | ~190 captures 2015 → 2025 | high | ✅ `sssb_area_kotid.csv` |
| Wayback: detail widgets (`objektinformation` + `objektintresse`/`objektintressestatus`) | Live status ("booked by N, the one with the most days has D"), the full listing, and the deadline from 2025 onward | ~475 captures, mostly 2025–26 | med | ✅ (in snapshots, `kind=detail`) |
| Wayback: `objektsummering` | Number of vacant flats and rooms at the time | 2015 → 2026 | low | ✅ `sssb_vacancies.csv` |
| Wayback: SSSB's 2007–2014 site `www.sssb.se/index.php?page=sok_ledigt` | Server-rendered page 1 (10 of N rows): area, address, type, m², rent, move-in, **queue days (applicants)** | 462 captures 2007-03 → 2014 | high | ✅ (in snapshots, `kind=old_page`) |
| Svadola/sssb-stats (GitHub, public) | Per listing, hourly: final leader days, applicants, deadline, booked status | 2026-06-10 → now | high | ✅ summarised in `repos.md` (2,882 listings; data unlicensed, kept out of git) |
| ivarhak/Nastet… `data` branch (GitHub) | Closed SSSB and BF listings with observation history; daily medians | 2026-10 → now | high | ✅ summarised in `repos.md` (agrees with sssb-stats for 484 SSSB listings) |
| koderik/SSSB-Scraper; GarboHe/Swedish-Apartment-Scraper; adrianthees/sssb-lediga-bostader; decentninja/Sssb-watcher | One-off snapshots (2022-11-02, ~2025-08, 2026-06-12, 2015-12-20) | single days | low | ✅ first two summarised in `repos.md` |
| koderik/SSSB-Data, henkejo/sssbpp | Databases of past listings | ~2021–2024 | low unless shared | ⏸ data is not public (the authors could be asked) |
| SSSB annual reports 2002–2013 (Wayback) | Queue size; average wait by type; monthly charts 2000–2006 | 2000–2013 | med | ⬇ `sources/sssb/wayback/` (the charts need reading by hand; 2012–16 and 2019 are cut off at 1 MiB in the Archive) |
| SSSB annual reports 2023–2025 | Unit counts per property, rent changes; no queue figures | 2021–2025 | med | ⬇ |
| SSSB press releases (via.tt.se, 2021–2026) | Summer lettings by type, mean/median queue time by type | 2021–2026 | med–high | ✅ figures listed below |
| sssb.se area pages "Housing facts" (2025–26) | Average days per area and type | one measurement | med | ⏸ the figures don't change between captures, only the period label does: likely a single, older measurement |
| Reddit, Flashback, student-union pages | Anecdotal "won X with N days" | 2006 → 2026 | low | ✅ data points below; r/stockholm not covered (search timed out) |
| ✗ Kaggle, Hugging Face, Codeberg, GitLab; SSSB statistics files; Boverket, Studentbostadsföretagen, Hyresgästföreningen (no SSSB figures) | | | | |

**SSSB's published figures by room type** (from annual reports and press releases):

| Year | Figure |
|---|---|
| 2001 | single housing about 18.5 months |
| 2002 | single housing about 12.5 months |
| 2005 | corridor room 14 months, 1 room + pentry 28 months; about 23,000 in the queue |
| 2008 | corridor room at Lappkärrsberget about 300 days |
| 2017 | corridor room about 13 months; apartment 3–4 years |
| 2021 | average 18 months |
| 2022 | shared kitchen about 17 months, own kitchen about 24 months |
| 2023 | shared kitchen 11 months, own kitchen 24 months |
| 2024 | shared kitchen 8 months, own kitchen 24 months; corridor median 4 months for the full year |
| Summer 2025 | corridor room about 10 months, studentetta just under 2 years, apartment about 2.5 years |
| Summer 2026 | corridor-room median 17% lower than in 2025 |

**Crowd data points:** Jerum corridor room about 500 days (2017-11); studentetta won with 555 days (2017-11); "many corridor winners have about 90 days" (2025-08); central corridor room won with 50 days (2026-04). Sources: Flashback t1241821, r/sweden, r/TillSverige.

## Bostadsförmedlingen (BF)

| Source | Holds | Range | Value | Status |
|---|---|---|---|---|
| BF statistics API, per flat: `/statistik/data/kotid-per-omrade-bostader?year=&area=&rooms=&apartmentType=&queue=&group=&page=` | One row per let flat: kommun, stadsdel, address, rooms, m², floor, rent, **queue start date, queue years**, let date, type | 1994–2026 (reliable from 1997) | **high** | ✅ full pull 13–14 Dec 2026 (`research/history/bf_perflat.py`: Bostadskön, all apartment types, every year and 2-year band, 1 GET per 3 s, no 403/429): 28,218 pages, 280,440 flats (14 identical rows dropped). Raw pages and per-flat CSV outside git; committed: `bf_perflat_agg.csv` (25,624 cells: let year × kommun × stadsdel × rooms × type; cells < 5 flats keep only n). Source: Bostadsförmedlingen i Stockholm |
| BF statistics API, histograms: `/statistik/data/kotid-per-omrade`, `/hyra-per-omrade` | Flats let per 2-year queue-time band and per rent band, filterable by year, area, rooms and type | 1994–2026 | high | ⬇ whole region, every year (`api_histogram_kotid_hyra_bostadskon_1994-2026.json`); per area ⏸ |
| BF "senaste månaden" (`/statistik/data/senaste-manaden/`) | Last month's lettings, per flat with queue date | Wayback: 2023-03, 2026-08 | med | ⬇ queued |
| BF "Summering av året" pages | Flats let by type, average queue time (overall, city, new-build), quartiles, people let with 0–2 and 20+ years | 2013–2025 | high | ⬇ (2015–17 and 2019 only on Wayback) |
| BF average queue time per area (map pages) | Average queue years per stadsdelsområde and kommun, existing vs new-build | 2022, 2024, 2025 (+2023 in the Hyresmarknadsrapport) | high | ⬇ |
| BF "Hur lång tid tar det?" | Average queue time overall, inner city, student, senior | ~monthly captures 2015 → 2026 | med | ⬇ queued |
| BF "Kötider per år" / statistiktjänsten | People in the queue by start year | 2016 → 2026 | med | ⬇ |
| BF monthly "i korthet" (nyhetsarkiv, via.tt.se) | Monthly lettings, average queue time, shortest/longest with address | ~2017-04 → 2026-11 | high | ⏸ not collected yet |
| BF årsberättelse 2021–25, årsredovisning 2021–25, Hyresmarknadsrapport 2023–25 | Queue time by type, rooms, new-build; share let with under 5 years | 2021–2025 | high | ⬇ PDFs |
| Wayback: BF listing detail pages `/Lista/details/?aid=` | Rent, m², rooms, floor, move-in; in 2016 also "Kötid: <month year>" | ~640 captures 2014 → 2022 | med | ⬇ queued |
| Wayback: BF `/AllaAnnonser/` | Every open listing (no queue figures) | 64 captures 2021 → 2026 | med | ⬇ queued |
| Arnegard/Portunus (GitHub) | Scraper for the same API plus 2025 data per area | 2025 | med | ⏸ |
| ✗ open.stockholm.se, dataportal.se, Region Stockholm, Kaggle | | | | |

## Förvaltaren (FV)

| Source | Holds | Range | Value | Status |
|---|---|---|---|---|
| FV "Statistik över köpoäng" (Wayback + live) | **Average points needed and contracts, by area (8) and rooms (1–6)**, permanent contracts | data years 2018–2025 | **high** | ✅ `fv_avg_points_2018_2025.csv` (built by a subagent; 2018 and 2025 checked against the pages) |
| Wayback: `/ledigt/lagenhet`, `/ledigt/sok/lagenhet` | Listings with rent, m², rooms, floor, move-in, deadline, tags, **applicant count at capture time** | 60 list captures 2016 → 2026 (8 with no hits); `/ledigt-just-nu` is an info page | med | ✅ `fv_captures.csv`, `fv_snapshots.csv` (336), `fv_listings.csv` (254) |
| FV annual reports 2017–2025; Lägenhetsfakta 2010/2013 | Queue size (55–75k), example rents per area | 2010–2025 | med | ⬇ partly |
| FV AR/VB 2000–2009 (Wayback) | Probably queue size and lettings | 2000–2009 | low–med | ⏸ the Archive timed out |

Notes: the 2024 statistics only list 112 contracts, and the page says its Lilla Alby rows are repeated from 2023. Rules: 1 point a day (1.5 for tenants and for young people in Sundbyberg); a lottery channel ("Bostadssnabben", later "Bolotto") existed until about 2016–2019.

## SBS Student, Heimstaden, Wallenstam, HomeQ

| Source | Holds | Range | Value | Status |
|---|---|---|---|---|
| SBS: annual reports (mfn.se) | Queue size (75k at the end of 2024, 145k at the end of 2025), Stockholm stock (1,516 flats) | 2018–2025 | med | ⬇ 2024–25 |
| SBS: Wayback listing detail pages | Rent, m², rooms, floor, move-in; no queue figures | 2026 only (2020–23 went through a HomeQ widget, an empty JS page in the Archive) | low | ⏸ our own data covers late 2026 |
| Heimstaden: Wayback `admin-ajax.php?action=hose_search` | Listings in Sweden with every field (rent, m², rooms, floor, area, build year, student, available from, import counters); no applicants | 30 captures 2022-05 → 2023-03; one (15 Oct 2022, map mode) holds all 376 flats | high (for Heimstaden) | ✅ `hs_captures.csv`, `hs_listings.csv` (557 flats, 27 in the Stockholm region) |
| Heimstaden: Wayback detail pages (Stockholm region) | Rent, m², rooms | 261 captures 2021 → 2026 | med | ⏸ |
| Wallenstam: annual and interim reports | Queue size (230k in 2022 → 330k+ in 2025); no queue-time figures | many years | low–med | ⬇ 2023, 2025 |
| HomeQ: "Kötider" page | Average points and years by region (Sverige + 21 cities), rooms 1–4, succession vs new build, with Δ vs a year earlier (overwritten every quarter) | Q1 2025 (Wayback), Q2 2026 (live); from now on every new quarter | high | ✅ `homeq_kotider/homeq_kotider.csv` + gzipped pages; the monthly Action `homeq.yml` was removed on 17 Dec 2026 (HomeQ declined automated fetching); the two saved quarters stay (Simon) |
| HomeQ-rapporten 2023 | Queue-time distribution, rent per m² by rooms, by city | 2022–2023 | high | ⬇ |
| HomeQ: Wayback `api.homeq.se/api/v1/object/<id>` | Object JSON for all landlords (no applicant counts) | 19k URLs | low–med | ⏸ big job; unclear whether SBS objects are in it |
| ✗ statistics or scrapers for FV, SBS or Heimstaden on GitHub or Kaggle; Reddit/Flashback figures for those three | | | | |

## City-wide context

| Source | Holds | Range | Status |
|---|---|---|---|
| SCB BO0406 (Tab01–03, TabAh) | Rent per m² and per flat by kommun, stadsdelsområde and rooms | 2016–2026; national 1969– | ⬇ CSV |
| Sveriges Allmännytta "Köläget 2024"; Länsstyrelsen "Läget i länet"; Boverket BME; Stockholms stad faktablad | Queue and market context | 2014–2026 | ⬇ partly / ⏸ |
