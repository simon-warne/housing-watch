# Report: room brief (M10, 24 Dec 2026)

Plan: [plans/room-brief.md](../plans/room-brief.md). Branch `room-brief`.

## Done
- **`/room <SSSB link or objektNr>`** gives a one-page brief in the private Housing folder (`_claude/rooms/`). The script `housing_watch.room` collects the facts, the skill `.claude/skills/room/` turns them into the page.
- **Facts:** contract type from SSSB's notes, rent averaged over the year, live queue and deadline, recent closings against my days on each closing day, door-to-door travel (SL), links to both floor plans, and a list of what is unknown.
- **Five building profiles** (private): Forum, Jerum, Fyrtalet, Pax, Strix studios.
- **New area ranking** for summer 2027 in `config.yaml` and PRD §3.
- **Tried live** on three listings: a Jerum corridor room, a Forum room with a renovation clause, a Strix studio.
- **Tests first** ([red](evidence/M10-red.txt), also with the 30-minute guard switched off). A fresh review found 12 points, all fixed, with failing tests first for the behaviour ([red](evidence/M10-review-red.txt)). The worst: an old cached answer could hide newer queue figures, and unrecognised contract wording became "standard".
- **Contract rules checked** on 2,882 local listings: every one with SSSB's Swedish clause is classed as having it, and 148 with other wording say "unknown, read the notes".

## Decided by Simon
- Build it as planned, SSSB only at first, with the new ranking (24 Dec).
- The briefs look good. The essentials move from the title into a table (25 Dec, done in the skill and the three briefs).
- Merge into main and fast-forward `mac-digest-main` (25 Dec).

## Changed from the plan
- **Floor plans are linked, not read:** `sssb.bim.cloud` disallows all bots and AI input in robots.txt. So whether the bathroom is private is for Simon to check on the plan.

## Open for Simon
- **Jerum:** SSSB has been asked whether Studentbacken 21–27 will be renovated ([why](sssb-renovation.md)). Its reply (28 Dec): no published decision on a start in 2027.

## Not verified
- Noise: no usable noise map or measurement found, only distances to roads and tracks (OpenStreetMap).
- Resident views: two blogs on Strix corridor rooms and one on Jerum; none on Forum, Fyrtalet or Pax.
- Lines marked (s) in the profiles come from search summaries of SSSB's area pages, not the pages themselves.
- No Lappis profile yet; the skill writes one when a Lappis room comes up.
