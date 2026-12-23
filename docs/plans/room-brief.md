# Plan: room brief (M10)

## Context
The watch says whether Simon can win a room. Nothing says what living there would mean, so he would have to dig through listings, maps and landlord pages himself. First find: SSSB's notes tie some shortlist buildings to renovations that start before or soon after a summer 2027 move-in ([report](../reports/sssb-renovation.md)).

## Behaviour
`/room <SSSB link>` in Claude Code gives one page, saved in the private Housing folder:

1. **Recommendation:** book, skip, or book only if (one condition).
2. **Needs you:** the 2–3 trade-offs data can't settle.
3. **Facts:** contract type and renovation date, rent averaged over the year, size, floor, own bathroom, door-to-door travel, move-in, my days against recent winners. A fact that simply meets the criteria gets one line.
4. **Unknown:** what to ask a resident or check on a visit.

Every fact has a source and a date. A missing fact is listed as unknown, never guessed. No scores.

## How
- **Building profile** (Markdown, private, written once per address): contract and renovation, travel, laundry, shops, noise, kitchen. Older than 60 days: the brief says "re-check". Start with Forum, Jerum, Fyrtalet, Pax and the Strix studios; Lappis is one profile.
- **Script** `housing_watch.room`: reads the listing from the public history, then makes one SSSB detail request (adding `objektpubliceringstexter` and `objektdokument`), at most one per 30 min, cached. Travel comes from SL's open journey planner. Queue days come from the Keychain, as in `digest_md`. It writes the facts as JSON to the private folder and prints only the path.
- **Skill** `.claude/skills/room/SKILL.md`: turns facts and profile into the page. Criteria are read from the Housing `status.md`, never copied into the repo.
- **Private:** briefs, profiles, destinations and queue days. **In the repo:** code, skill, made-up test data.

## Steps
1. Save one detail response with notes and a floor plan link as a fixture (one GET). Read robots.txt and terms for the floor plan host, `sssb.bim.cloud`; if it says no, the brief only links to the plan.
2. Tests first: contract type from the notes (standard, no right to stay, may have to leave early, fixed term, unrecognised text = unknown), yearly average rent, the 30-minute guard, nothing private on stdout.
3. Script, then skill, then the first five profiles.
4. Try it on three real listings: one good, one with a renovation clause, one studio. Simon says what was missing or noise.
5. `./scripts/check.sh`, a fresh review, report, STATUS. Push the branch.

Out: scores, a dashboard, automatic briefs, booking, reading Facebook groups.

## Needs your call
1. **Ranking for summer 2027.** Default: Forum › Jerum, Fyrtalet › Pax › Lappis › Roslagstull, Strix, Kungshamra. It only orders alerts (`area_tiers`); nothing is excluded.
2. **SSSB only at first.** Default: yes; Bostadsförmedlingen links come after the first real use.
