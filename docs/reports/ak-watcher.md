# Report: Akademisk kvart watcher, M9 (20 Dec 2026)

Plan: [plans/ak-watcher.md](../plans/ak-watcher.md). Branch `ak-watcher`. Merging into main waits for Simon's yes.

## Done
- **New source `ak.py`.** Each run makes one GET of the ad sitemap (60 ads today), then reads at most `ak.detail_cap` (10) ad pages, newest change first, `PAUSE_S` apart. An ad is read again only when its sitemap `lastmod` changes. All GETs are logged out, use the project user-agent and follow no redirects (`ak_get` refuses any other URL). The 60 current ads take 6 runs (3 hours) to read; after that, a run is usually just the sitemap.
- **Parsing.** The ad facts come from the page's embedded Next.js data (the `{"ad":{…}}` object), not the visible labels as the plan said. The embedded object has exact codes (`apartment`/`room`/`rental-part`, `second_hand`/`inherent`/`first_hand`). The visible text also shows a wrong move-out date: it prints the UTC date, which is a day early for a date set at midnight ("30 apr." for 1 May). Dates are read in Stockholm time. The rent shown on the page must match the data, and "Kårmedlemskap krävs" is read from the visible page. The parser is strict: a missing or odd field raises `ParseError`, but a new housing or contract code is kept and shown as "other" in the digest.
- **Rules (Simon, 20 Dec).** An ad alerts if it is a whole flat (`apartment`, the site's "Lägenhet") with 1 room, its postal town or AK area is in `ak.towns`, move-in is 1 Apr–31 Oct 2027 (any length) and rent ≤ 7,000; above 6,000 the alert is tagged "over budget". AK's "area" is sometimes a Stockholm district (Johanneshov → "Skarpnäck") and sometimes a municipality (Älta → "Nacka"), so both are checked. Places in `ak.outside` (Nacka, Täby, Botkyrka …) are digest only. A place in neither list still alerts, tagged "check area". A lodger contract in a whole flat ("Inneboende" with Boendeform Lägenhet) counts, as Simon's rule is the housing form.
- **Alert.** `AK · New: <postal town>, <rent> kr, <m²> m²` (+ " · over budget" / " · check area"). The body has the street, contract type and rooms, then move-in – move-out (or "no move-out date") and, if shown, "Kårmedlemskap krävs", plus the ad link. One ping per ad and set of facts, via the existing alert log. If rent, dates, rooms, m², kind, contract, place or the union mark change and the ad still fits, it pings "AK · Changed: …". A republish that only bumps the date stays quiet (Simon, 20 Dec). If a send fails, the next run reads that ad again (the street is only on the page) and retries.
- **Digest.** An "AK:" section after Heimstaden lists every ad read and listed that week up to `rent.stretch`, by postal town (never the street), fitting ads first, with tags (fits, bigger flat, not a whole flat, outside the area, check area, early move-in, over budget, Kårmedlemskap krävs). Ads above `rent.stretch` are only counted in the push; the Mac file lists them.
- **Run.** `part("ak", …)` gives AK its own guard, heartbeat ("AK: 3 failed runs …") and failure isolation. AK is in `ALERTING`, so a failed AK fetch makes the run red like SSSB, BF and FV. One bad ad page fails only itself (`PartialRun`); the others are recorded and still alert. Log line: `· ak ok: 60`.
- **Privacy.** `history.sqlite` schema v7 adds `ak_listings` (follows the sitemap) and `ak_observations`. These hold only the id, lastmod, postal town, AK area, housing and contract code, rooms, m², rent, move-in, move-out, union flag and status. No street, name, contact or description; a test checks the file's bytes. The ad page's embedded data also holds the landlord's **email and phone** (hidden on the page, but sent to every visitor). They are never read. The fixtures are **trimmed** real pages (stricter than the plan's "redacted"): `scripts/ak-fixture.py` keeps only the parts the parser reads, replaces every personal field with a made-up value, and refuses to write if any original remains. A test checks that only the made-up values are present.
- Tests first: 4 new test files plus config tests. Now **1,451 pass** ([check](evidence/ak-watcher-check.txt)); `./scripts/check.sh` is green, including gitleaks over the full history.
- Logged GETs this session: 8 (sitemap + 7 ad pages), plus one malformed URL that curl rejected before sending ([log](evidence/student-boards-requests.log)).

## Review
A fresh-subagent review found no privacy leak. Fixed, tests first ([red output](evidence/ak-watcher-review-red.txt)):
- **An ad page that never parses** used to be read again every run and kept every run red for as long as the ad stayed listed (often months). Now a failed (ad, lastmod) pair waits 24 h, or until the ad changes. It is kept in the private state only. A layout change that breaks every page still turns about 6 runs in a row red, so it pings.
- **A fetch error other than `OSError`** (`IncompleteRead`, a bad charset) threw away the ads already read that run. Now it fails only its own page.
- `scripts/ak-fixture.py` now keeps only an allowlist of public keys, so a field AK adds later can't slip into a fixture. Fixtures were regenerated.
- A decimal `size` (27.5 m²) is rounded instead of rejected.

Left as they are:
- A republished ad got a new lastmod and pinged "AK · Changed" even when no fact changed. Simon chose to ping only on a real change; done, tests first ([red output](evidence/ak-watcher-refire-red.txt)).
- AK adds up to 11 GETs to a 15-minute job. That is about 1 minute normally, and up to about 6 minutes if AK is slow (30 s timeouts).
- The fixtures keep real public ad ids.

## Decided by Simon
- The four rules above (kinds, area, dates, rent) and the plan.
- Ping again only when a fact changes, not on a republish. Merge into main.

## Calls by Claude, reversible (say if you want them otherwise)
- AK failures make the run red and ping "run failed", like the other alerting sources.
- A bad ad page is tried again after 24 h, or when it changes, and turns only that run red. So one permanently odd ad shows only as one red run a day, with no ping (the ping needs two failed runs in a row).
- A lodger contract in a whole 1-room flat alerts (the rule is the housing form). The push shows "Inneboende" so you can skip it.
- The `ak.towns` and `ak.outside` lists (`config.yaml`) are mine. A place in neither list alerts with "check area"; tell me which to add.

## Open for Simon
- Done 20 Dec: merged into main (Simon), and before Sunday 27 Dec, fast-forwarded the Mac digest checkout (`mac-digest-main`) to main. The first watch run on main moves `history.sqlite` to schema v7, and the old code refuses a newer schema, so the Sunday Mac digest would fail.
- Optional: AK sends the landlord's email and phone to every visitor of an ad page, even when the ad hides them (`hideContactEmail`). This is worth a short note to info@akademiskkvart.se.

## Not verified
- Live: the first main run should log `ak ok: ~60`; within about 6 runs every ad is read once (`ak_observations` ≈ the sitemap count). The first fitting ad pings "AK · New: …". None of the 7 ads read today fits (move-in before April, too dear, a room or 2 rooms).
- Whether AK ever lists a status other than 0, or a union requirement on a non-SSSB ad: both are handled but not seen.
