# M6 Wallenstam: reconnaissance and decision (2026-12-17)

## Done
- Re-checked Wallenstam after its 1 Dec relaunch (PRD §M6 step 4): 14 GETs, logged out, ≥ 5 s apart, no POST ([request log](evidence/wallenstam-requests.log)). robots.txt allows everything on both wallenstam.se and homeq.se (except `/admin/`).
- **wallenstam.se lists no flats.** `/lediga-bostader/` links three new-build projects and embeds a HomeQ e-mail sign-up widget (an iframe, landlord id `2ac75bdf-…`).
- **The queue is on HomeQ now.** `/bostad-hos-oss/bostadsko/`: register on HomeQ and pick Wallenstam; points are seen only by logging in to HomeQ; flats are listed "här på wallenstam.se och på Homeq.se". Allocation weighs suitability and ties to the area as well as points.
- **HomeQ** `homeq.se/p/wallenstam-ab` (company_id 58, published 17 Nov 2026) loads its flats in the browser with HomeQ's search, a POST (as found in M6 part A), filtered by company. There's no GET route, and no competition figure when logged out.
- **HomeQ's user terms** (`/anvandarvillkor`, read by Simon): without HomeQ's prior written consent, no automated or systematic means ("scraping, crawling, … robotar, script, automatiserad webbläsning") may "hämta, samla in, … lagra, sammanställa, … återanvända" any part of the service or its content, including ads and ad details. This holds whether the content is open to logged-in or logged-out users. HomeQ may also remove or change user accounts based on their activity.

## Decided by Simon
- Wallenstam and HomeQ are out of M6. The 26 Nov permission for one search POST per run lapses (DECISIONS, PRD §M6). The reason: a public repo under Simon's name scraping HomeQ against its terms puts his HomeQ account and its queue points at risk, and there is no honest way to lower that risk.
- Wallenstam is covered by HomeQ's own alert (Stockholm, ≤ 7,500 kr), set up by Simon.
- A consent email to HomeQ is drafted ([draft](homeq-consent-email.md)). With written consent, a digest-only HomeQ source (Wallenstam tagged) can be planned again from this report.

## Open for Simon
- Decided 17 Dec: `homeq.yml` stays on until HomeQ answers (Simon). Background: **`homeq.yml` (HomeQ Kötider, on main since 13 Dec)** fetches HomeQ's "Kötider" page once a month with a script and commits the figures and a gzipped copy of the page to this public repo. As worded, the terms cover this too. Options: turn the Action off (and decide whether the saved pages and CSV stay), or keep it until HomeQ answers the consent email (the draft mentions it).
- Send the consent email if you want HomeQ back.

## Not verified
- The search request and response shape (no POST was made).
- Whether existing Stockholm Wallenstam flats still go through BF as well (M6 part A, before the relaunch).
