---
author: claude
status: "Approved by Simon, 2026-11-26."
drafted: 2026-11-26 (Growth chat on moving out)
owner: Simon. Claude Code must not change scope without his approval.
---

# housing-watch: product requirements (v1 draft)

## 1. Purpose
Never miss an SSSB room I can win, and build my own data on how many queue days actually win, by area and month, before I start booking (about May 2027, move-in June to August 2027).

**Success (by 1 Aug 2027):**
- Every listing that matches my criteria and that I could win triggered an alert in time to book it (no misses I find out about later).
- Six months of listing history (Dec 2026 to May 2027) answer "is summer harder than winter?" with my own numbers.
- Zero false "you're winning" alerts in the last 48 h before a deadline.

## 2. What SSSB shows (checked 26 Nov 2026)
- Listings: shown at https://minasidor.sssb.se/lediga-bostader/, but the data comes from the widget endpoint `GET /widgets/?callback=cb&widgets[]=objektlistabilder@lagenheter` (JSONP): **all listings in one response**, pagination ignored (M0, Simon 2026-11-26). Each has type, address, area, size, rent, move-in date, floor, flags ("10 mån hyra", "Elström ingår", "Max 4 år"), and **"Ködagar: X (Nst)"** = the current top applicant's queue days and the number of applicants.
- Detail page: booking deadline, e.g. "Kan bokas till 2026-11-30 klockan 16:00". Offer goes to Mina sidor about 45 min after close.
- robots.txt allows everything except `/wp-admin/` (and allows `/wp-admin/admin-ajax.php`).
- **Queue days are visible logged out** (`antalIntresse: "132 (5st)"`); the deadline comes from the detail widget `objektintresse` (by `refid`). No tie rule is published. (M0, 2026-11-26)

**Rules that shape the alerts:** most queue days wins; up to 5 bookings per period; queue days are deleted on signing; **the second declined offer deletes all queue days**; corridor rooms charge 10 months a year (no June/July rent).

## 3. My criteria (config file, not code)
- **My queue days:** kept in GitHub secrets (`QUEUE_DAYS`, `QUEUE_DAYS_UNTIL`), never in the repo; +1 per day while my union membership is valid. Override by updating the secret if SSSB's number differs.
- **Areas: every area is watched; the ranking only orders alerts, it never excludes.** Ranked: central (Idun, Domus, Mjölner, Tanto, Nyponet, Kurland and anything inner-city, e.g. Gamla Stan if it ever appears) and Forum › Jerum, Fyrtalet › Pax › Lappkärrsberget › Roslagstull, Strix, Kungshamra › the rest (Simon, 2026-12-24: SSSB plans renovations in the last three, [report](reports/sssb-renovation.md)). Central areas rarely fall within reach (800–1,600 days in 2026), but a winnable one is alerted like any other. As far as known, SSSB has nothing in Gamla Stan; it would come through Bostadsförmedlingen (M5). (Source of truth for criteria: `~/Documents/Personal/Housing/_claude/status.md`.)
- **Floor:** ground floor ranked lower, not excluded.
- **Types:** corridor room ("Rum i korridor"); studio ("1 rum & pentry", "1 rum & kök") if within rent. 2+ rooms are never alerted but listed in the weekly digest (open to sharing with friends); unknown types are shown in the digest too. Exclude "room in a double" (shared bathroom) and collective housing. (Simon, 2026-11-26) Exception: Bostadsförmedlingen's collective houses (`Kollektivbostad`) with at most 1.5 rooms and rent up to `rent.max` are listed in the digest, tagged "collective house, check conditions", and never alert; one let as Bostad snabbt still counts as first come. (Simon, 2026-12-23)
- **Rent:** up to 6,000 kr/month alerts normally; lower ranks higher. **Stretch:** 6,001–7,000 kr alerts only when it is winnable *and* central or Forum/Roslagstull, labelled "over budget". Above 7,000: weekly digest only. Both limits in config. (Simon, 26 Nov: no more than 6,000 unless it is really good.) **Strix (SSSB):** its own stretch cap of 7,500 kr, same rule (winnable or tied, "over budget"), so its 20 m² studios (~6,900–7,200 kr in 2026) alert (Simon, 16 Dec 2026, `area_stretch` in config).
- **Move-in window:** configurable; 2027-04-01 to 2027-10-31 (spring and autumn possible; Simon, 2026-11-26). Move-in before the window: listed in the weekly digest, not alerted (Simon, 2026-11-26). After it: logged and counted in the digest, not alerted.
- **Short stays** (Simon, 2026-12-25, `short_stay` in config): SSSB fixed-term rooms ("Tidsbestämt hyresavtal", at most 12 months; the queue days are kept if you stay the whole period) and Akademisk kvart sublets alert from a move-in of 2027-01-01, with the same rent limits. On AK, rooms let second-hand alert too, not only whole flats; a shared toilet is marked, not excluded. Rooms in someone's home stay digest only; a whole 1-room flat counts whatever its contract type (M9).

## 4. Alerts
| Alert | When | Priority |
|---|---|---|
| **Winnable now** | New or changed listing that matches, and my queue days > current top (a tie is alerted as "tied", since SSSB's tie rule is unknown) | high |
| **Last call** | About 5 h before a deadline (Simon, 2026-11-26): matches, and I'm still ahead | urgent (rings through Do Not Disturb) |
| **Lead lost** | A listing I marked as booked: someone with more days has applied | high |
| **Weekly digest** | Sunday 17:00 (Simon, 2026-11-30): the open rooms to apply for (at most 5, by deadline), SSSB rooms I could win if the move-in weren't too early, and counts of fitting rooms from sources that never alert (Simon, 2026-12-23). Counts, winning ranges and the full list, every listing with its link, are in a Markdown file built on the Mac (M7) | low |
| **Heartbeat** | Scraper failed, or 0 listings parsed, for 3 runs in a row | high |

Each alert: area, address, rent, move-in, top days vs mine, applicants, deadline, link. No duplicates for the same listing and state.

SSSB winnable and last-call alerts say when the contract is not standard (may have to leave early, no right to stay, fixed term) or that the terms are unclear (Simon, 2026-12-25).

BF alerts show a short Swedish summary of the listing's application conditions and link to the full terms. Simon judges eligibility (Simon, 2026-12-13).

## 5. How it works
- Python. Fetch the listings at most every 30 min, one request for all of them (detail requests only for listings that match, for their deadline, and every run within 48 h of it for live top days, using the higher figure; Simon, 2026-11-26), with a clear user-agent and pauses between requests.
- Parse into `Listing` (id, area, address, type, size, rent, flags, move-in, deadline, top_days, applicants, seen_at).
- SQLite history: every observation is kept; changes and new listings are detected by comparing with the last run. Every alert sent is logged too (this is the record of what I was told and when), in a separate `state.db` that is encrypted before it is committed, since alerts reveal my queue days and booked listings (Simon, 2026-11-26).
- Rules engine reads `config.yaml`, computes my queue days, decides alerts.
- Notifications via **ntfy** (decided by Simon, 26 Nov; secret topic in a GitHub secret). The ntfy app keeps its own history; the database is the real record.
- Runs on **GitHub Actions** on a schedule. Public repo (Simon, 2026-11-26), so minutes are unlimited. Scheduled runs at odd minutes (GitHub delays or drops top-of-hour runs) and an explicit keep-alive for the 60-day pause (M0). The SQLite database lives on a separate `data` branch (Simon, 2026-11-26). That branch is a single commit, replaced every run, holding `history.sqlite` and `state.db` re-encrypted with a fresh nonce, so push timing reveals nothing about alerts; a weekly artifact backs it up (Simon, 2026-11-26).

## 6. Milestones
Each ends with its acceptance tests green, a short report with evidence in `docs/reports/`, and a tag.

**M0: Reconnaissance (no product code)**
- How SSSB loads listings (HTML or an endpoint); whether the figures need login; save 3+ fixture pages (normal, empty, page 2+) and a detail page.
- GitHub Actions: minutes, delay, schedule-pausing rules; ntfy test push to my phone.
- **Stop and ask Simon** if login is needed.

**M1: Parser.** Tests on the fixtures first. Every field parsed, including Swedish number formats ("3 841 kr", "Bottenvåning"). A layout change gives an error, never silent zeros.

**M2: History and changes.** SQLite schema; new, changed and removed listings detected; re-running on the same page changes nothing.

**M3: Rules and alerts.** Config, my queue days, the five alerts, dedupe. Tests for each alert, including the last call and a lost lead.

**M4: Live.** Scheduled runs, ntfy, heartbeat. Acceptance: a week of runs without a missed schedule or a false alert; a real test alert on my phone.

**M5: Bostadsförmedlingen** (student and youth listings). Can start as soon as M4 works.

Simon, 2026-12-22, approved two SSSB analyses to guide applications. Investigate the summer cluster at exactly 90 days against the allocation rules and estimate how often a winnable position disappears before closing.

**M6: My other queues** (Simon, 2026-11-26). Part A (reconnaissance, `docs/reports/M6.md`) is done. Then one source per session, in this order (Simon, 2026-11-26, after part A):
1. **Förvaltaren (Sundbyberg).** Top queue points are shown logged out, so it gets the same alerts as SSSB. Points are in GitHub secrets.
2. **Studentbostäder i Norden (SBS), Stockholm.** No competition figure: **digest only** for now (Simon, 2026-11-26).
3. **Heimstaden directly.** No competition figure: **digest only** for now (Simon, 2026-11-26). Use the explicit district when supplied. Otherwise use known area prefixes and cities to identify Stockholm County and surface unknown or conflicting geography as a source error. Require unique, non-empty IDs nationwide and validate the numeric ID format within the watched district (Simon, 2026-12-13).
4. ~~**Wallenstam.**~~ **Out** (Simon, 2026-12-17): since its 1 Dec relaunch its flats and queue are only on HomeQ; covered by HomeQ's own alert. [Report](reports/wallenstam.md).
5. ~~**HomeQ.**~~ **Out** (Simon, 2026-12-17): HomeQ's user terms forbid automated or systematic collection of any content without written consent, logged in or not. The one-POST-per-run permission (2026-11-26) lapses. Back only with HomeQ's written consent: asked 17 Dec, declined the same day (automated fetching without explicit consent is not supported; accounts can be acted on). The monthly Kötider Action is removed, and so are its saved data, pages and code (Simon, 2026-12-25).
Out: Stena Fastigheter (Stockholm goes through BF; Simon, 2026-11-26), SKB (not joined; add if Simon joins), Rikshem (Stockholm goes through BF). Same rules as SSSB/BF: GET only, logged out, ≤ every 30 min, own guard and heartbeat per source, and a source's failure never stops the others.

**M7: Full weekly digest on the Mac** (Simon, 2026-11-30). One Markdown file per week in `~/Documents/Personal/Housing/_claude/digests/<YYYY>-W<NN>.md` with every listing per source, links, and the rows the push only counts. Built only on the Mac (launchd, Sundays 17:20): the public `history.sqlite` from the `data` branch plus my queue days, BF date, FV points and booked ids from the macOS Keychain, so nothing private reaches the repo, logs or Actions. `uv run python -m housing_watch.digest_md --week YYYY-Www` rebuilds any week. Plan: `docs/plans/M7.md`.

For SSSB, the weekly digest counts each listing ID once and includes the last observed top queue days from each qualifying offer removed during the week. The phone summary and Mac rebuild use the same Sunday cutoff. [Relisting plan](plans/sssb-relisting-digest.md) (Simon, 2026-12-13).

**M8: History dashboard** (Simon, 2026-12-17). A small public GitHub Pages dashboard of winning queue time per area (SSSB days, BF years) and Förvaltaren's average points, with the median rent, built weekly from the public history and committed aggregate tables. Visitors type their SSSB and BF queue days, a max rent and (if they add Förvaltaren) their points; these stay in their browser and are never sent or built into the page. Each source has a From–To picker: SSSB months (a range stays within the 2026 collector, Jun–Nov 2026, or our own watch, from Dec 2026), BF let years 2017–2026, Förvaltaren years (Simon, 2026-12-17). Collector and BF figures are shown only where no other published cell over the same homes differs by a handful of homes (5; BF 10, with BF figures only from 10 lettings), so ranges can't be subtracted to single out one home. Plan: `docs/plans/history-dashboard.md`.

**M9: Akademisk kvart** (Simon, 2026-12-20). The student unions' free sublet board ([scan](reports/student-boards.md)). No queue, so an alert means "new and fits": a whole flat (Lägenhet) with 1 room in Stockholm, Solna or Sundbyberg, move-in in the window (any length, move-out shown), rent up to `rent.max`, or up to `rent.stretch` tagged "over budget". Rooms in someone's home, bigger flats and other municipalities: digest only. (Widened 2026-12-25: §3, short stays.) One GET of the ad sitemap per run, then at most 10 ad pages (new or changed), logged out. An ad pings again only when one of its facts changes, not on a republish (Simon, 2026-12-20). The landlord's name, the street address, the description and photos are never stored; the street address appears only in the private push. Contacting a landlord stays manual. Plan: `docs/plans/ak-watcher.md`.

**M10: Room brief** (Simon, 2026-12-24). Give a listing link, get one page: a recommendation, the trade-offs that need Simon, the facts with source and date, and what is still unknown. Building profiles are written once per address; the listing check runs per link. Briefs, profiles, destinations and queue days stay in the private Housing folder; the repo holds code and made-up test data. No scores, dashboard or automatic runs, and never booking. Plan: `docs/plans/room-brief.md`.

## 7. Principles (never broken)
- **Notify only. Never book, decline or log in on my behalf.** (reCAPTCHA on booking; a second decline wipes my queue days.)
- Be polite to SSSB: at most every 30 min, a clear user-agent, no parallel hammering.
- No secrets in the repo (ntfy topic, any tokens): GitHub secrets only.
- No personal data beyond my own queue days.
- Evidence over claims: reports show test output and real runs.

## 8. How we work
Size **S** under `~/Documents/_hub/skills/code-setup/SKILL.md` (Rotunda retrospective, 26 Nov). In short: `CLAUDE.md` ≤ 40 lines; `docs/DECISIONS.md` and `docs/STATUS.md`; one milestone per session in plan mode; tests first on saved SSSB pages; CI with pytest, ruff and gitleaks; no local services; one fresh-subagent review before M4 goes live; a one-screen report per milestone; tags. Not used: security harness, E2E, previews, design track. Alert wording gets one look from Simon in M3. M0 is the gatekeeper step (SSSB's logged-out data and terms, GitHub Actions limits, ntfy) before any product code.

## 9. Open questions
1. ~~Logged-out access to queue-day figures~~ **Visible logged out (M0, 2026-11-26).**
2. ~~Private or public repo~~ **Public (Simon, 26 Nov).** So: the ntfy topic, my queue days and the list of listings I booked live in GitHub secrets or variables, never in committed files or committed history; the stored listing data is public SSSB data anyway.
3. ~~Where the database lives~~ **`data` branch (Simon, 2026-11-26).**
4. ~~How I mark a listing as "booked"~~ **GitHub secret `BOOKED_IDS`, comma-separated objektNr (Simon, 2026-11-26; a secret instead of a variable since 2026-11-28, variables show in the public logs).**

The [watch reliability plan](plans/watch-reliability.md) covers history protection, detail priority, setup messages, source redirects, weekly maintenance and failure streaks (Simon, 2026-12-13).

Dashboard box plots (Simon, 21 Dec 2026) show the middle half and median, with p10 and p90 whiskers only where the public aggregate privacy rules permit them.

- (Simon, 2026-12-22) Check one SBS detail page for the lost short-term label and keep one Förvaltaren history row per year, area and room count. Prepare the historical SSSB dashboard plan for a separate session.

- (Simon, 2026-12-22) M8 also shows pre-June SSSB history for one area and type as separate annual captured leaders and rolling official winning averages. Only safe aggregates are shown. Neither series affects personal comparisons.
- (Simon, 2026-12-22) The SSSB history chart uses a shared days axis for annual archive box plots and the latest official average ending each year. Keep exact dates and all observations in details.
