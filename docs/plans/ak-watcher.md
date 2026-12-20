# Plan: Akademisk kvart watcher (M9)

## Context
The 20 Dec scan ([student-boards](docs/reports/student-boards.md)) found that Akademisk kvart (AK) is the one student sublet board worth watching. It is free and run by SSCO. robots.txt allows `/`, the terms say nothing on scraping, and a public sitemap lists every ad (58 now, a few new a week). Simon made an account and found no saved-search email, so he wants a watcher (DECISIONS 2026-12-20). AK has no queue days, so the value is speed: a ping soon after a fitting flat appears. Contacting the landlord stays manual, from Simon's account.

Simon's rules (20 Dec, AskUserQuestion):
- **Kinds:** only whole flats (`Boendeform: Lägenhet`) with 1 room ("Rum 1", including a 1 rok). Rooms in someone's home (`Uthyrningsdel` and similar) and bigger flats go in the digest only.
- **Area:** Stockholm, Solna and Sundbyberg municipalities, the same as `bf.municipalities`. Anywhere else goes in the digest only.
- **Dates:** move-in within `move_in.from`–`move_in.to` (1 Apr – 31 Oct 2027), any length. The alert shows the move-out date.
- **Rent:** `rent.max` 6,000. From 6,001 to `rent.stretch` 7,000 it alerts tagged "over budget". There is no queue, so any area in scope qualifies.

## Fetching (polite, GET only, logged out)
- Each run: one GET of `https://www.akademiskkvart.se/sv/housing-ad/sitemap.xml`, giving ad URLs and their lastmod. If the sitemap parses to 0 ads, raise `EmptyRun`, as the other sources do.
- Then one GET per ad not yet fetched, and per ad whose lastmod changed (rent or dates may change). At most `ak.detail_cap` (10) ads per run, newest lastmod first, with `PAUSE_S` between requests. The 58 existing ads are worked through over about 6 runs.
- AK runs with the main run (every 30 min). The sitemap is 15 KB, so no separate guard is needed. A failure is isolated through `part(...)` in `run.py`, which also handles the heartbeat, back-off, `run_failed` and `setup_note`. Same user-agent as `sssb.USER_AGENT`.

## Privacy (the repo and `history.sqlite` are public)
- Ad pages show the landlord's full name and a home address. **Never stored:** name, street address, description, photos, raw pages.
- `history.sqlite` gets `ak_observations` with only the ad id, the postcode area (postal town), rent, m², rooms, kind, type (Andrahand…), move-in, move-out, the union flag, lastmod, seen_at and gone_at.
- The street address appears only in the ntfy push, which goes to Simon's private topic.
- Alert dedupe uses the encrypted `state.db` (as `fv_alerted` does), keyed on (ad id, lastmod). A changed ad that still fits pings again; an unchanged one never does.
- Fixtures are real pages with the landlord name, street address and description replaced by made-up values. A test asserts that the fixture contains none of the originals.

## Parsing (`src/housing_watch/ak.py`, new; strict like `sbs.py`)
- `parse_sitemap(xml) -> list[AkRef(id, url, lastmod)]`.
- `parse_ad(html, ref, now) -> AkAd`, reading the server HTML labels "Hyra: N kr/mån", "Typ", "Inflyttning", "Utflyttning" (optional = open-ended), "Boendeform", "Storlek Nm²", "Rum", "Kök", "Toalett", "Kårmedlemskap krävs", and "NNNNN <postal town>". It reuses the Swedish month table from `sbs.py` (move `_MONTHS` and the date parser to a shared spot if needed). Anything unexpected raises `ParseError`.
- **Municipality:** first look for a municipality field in the page's embedded Next.js data. If there is none, use the postal town, mapped through a config list `ak.towns` (Stockholm's postal towns such as Stockholm, Spånga, Bromma, Hägersten, Johanneshov, Enskede, Farsta, Skärholmen, Vällingby, Hässelby, Bandhagen, Älvsjö, Kista, Skarpnäck, Årsta; plus Solna and Sundbyberg). An unknown town still alerts if everything else fits, tagged "check area", because missing a flat costs more than one extra ping.

## Alerts and digest
- `ak_listing_alerts(...)` in `alerts.py`. Title `AK · New: <postal town>, <rent> kr, <m²> m²` plus " · over budget" or " · check area" where they apply. The body has the move-in–move-out dates, "Kårmedlemskap krävs" if shown, and the ad link. It uses the existing `Alert` and ntfy path.
- Digest: an "AK:" section after Heimstaden. It lists the ads seen this week that are in scope or digest-only (rooms, bigger flats, other municipalities), within rent ≤ stretch, by postal town, never the street address. The existing digest pattern for SBS/HS lives in `digest_md.py` and the digest code in `alerts.py`.

## Files
- New: `src/housing_watch/ak.py`, `tests/test_ak.py` (and alert and run tests next to the existing ones), `tests/fixtures/ak/` (a redacted sitemap, a fitting 1 rok, an Uthyrningsdel, one with no move-out, an odd page for `ParseError`).
- Edit: `config.yaml` and `config.py` (`ak:` with `detail_cap`, `towns`, `kinds`), `history.py` (`ak_observations`, history schema +1), `run.py` (`_watch_ak` and its `part("ak", …)`, `ak_get`), `alerts.py`, `digest_md.py`, `.github/workflows/watch.yml` if sources are switched on there, `docs/PRD.md` (§M9), `docs/DECISIONS.md` (Simon's 4 rules, now), `docs/STATUS.md`, report `docs/reports/ak-watcher.md`.
- Fixture GETs: up to 10 more logged GETs if the saved pages don't cover an Uthyrningsdel and an open-ended ad, appended to `docs/reports/evidence/student-boards-requests.log`.

## Order
1. DECISIONS (the 4 rules) and PRD §M9.
2. Redacted fixtures, then failing tests (parser, rules, alert text, dedupe, privacy: no name or street in history, run isolation).
3. Code until green, ruff clean.
4. A fresh review (subagent) and fix what it finds, tests first.
5. Report, STATUS, push the branch `ak-watcher`. Merging into main waits for Simon's yes.

## Also logged this session (not built)
Two BACKLOG items, from Simon's dashboard feedback on 20 Dec:
- **Box plots:** show a box (q1, median, q3) with whiskers at p10 and p90 instead of min and max, only for cells big enough that p10 and p90 are not single lettings. Min and max are each one letting, which the privacy rule forbids. Needs the difference guard extended to the new figures.
- **SSSB before June 2026:** the dashboard could add a "long view" from data already in the repo: the SSSB archive 2007–2026 (4,216 listings, leader's days at the last archived capture, so a lower bound) and SSSB's own area statistics (`sssb_area_kotid.csv`). Each is shown separately with its caveat and never pooled with the June 2026+ figures. More detailed data depends on the two collector authors (koderik/SSSB-Data#1, henkejo/sssbpp#2: open, no replies).

## Verification
- `uv run pytest -q` and `./scripts/check.sh` are green, with gitleaks clean.
- A test asserts that no landlord name or street address from the original pages reaches `history.sqlite` or the fixtures.
- After merging: the next main run logs `ak ok: N` with N ≈ the sitemap count. Within about 6 runs, every ad has been fetched once. The first fitting ad pings "AK · New: …".
