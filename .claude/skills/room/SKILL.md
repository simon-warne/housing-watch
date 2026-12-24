---
name: room
description: "One-page brief on an SSSB room Simon considers booking: what living there would mean, the trade-offs that need him, what is still unknown. Use for /room plus an SSSB listing link or objektNr, \"should I book this room?\", or \"what's this room like?\"."
---

# Room brief

Turns one SSSB listing into a page Simon can decide from. He weighs in on trade-offs; the data work is yours. Plan: `docs/plans/room-brief.md`.

## 1. Collect
1. `uv run python -m housing_watch.room <link or objektNr>` prints the path of the facts file. An error line starting with `room:` says what's wrong; pass it on in plain words.
2. Read the facts file. Read the building profile it points to (`profile.path`).
3. Read Simon's criteria in `~/Documents/Personal/Housing/_claude/status.md`, under "Where I am". They live only there: never copy them into this repo.

SSSB gets one request per 30 minutes and the script enforces it. If the contract is unknown because of the wait, say when to run it again; don't fetch the page another way. Never fetch `sssb.bim.cloud` (its robots.txt forbids it): give Simon the link.

**No profile, or `recheck` is true:** write or refresh it first (§3).

## 2. Write the brief
Save as `~/Documents/Personal/Housing/_claude/rooms/<YYYY-MM-DD> <area> <objektNr>.md`, at most one page:

- **Title:** area and type only ("Jerum corridor room").
- **Table** right under it, one row: rent (with months charged a year, and the effective rent per month over 12, bold: `rent.average_per_month`), area, size and floor, move-in, book by (day and time, bold), address (linked to the listing).
- **Recommendation:** book, skip, or book only if (one condition), and the main reason in one or two sentences.
- **Needs you:** the 2–3 trade-offs data can't settle, each as a choice with its consequence. None is a fine answer.
- **What living there means:** contract and how long he can stay, cost over the year, travel, the room, the building, everyday things. Only what differs from his criteria gets a sentence; everything that simply fits shares one line.
- **Odds:** his days, the leader's, and recent closings. Say that people with many days often apply late.
- **Unknown:** what to ask a resident, look for on a visit, or open himself (the room plan shows whether the bathroom is private).
- **Sources:** with dates.

Then answer in the chat with the recommendation, "Needs you" and the link to the file.

## Rules
- A fact needs a source and a date. No source: it goes under Unknown. Never fill a gap from general knowledge about student housing.
- Queue days are deleted on signing, and a second declined offer deletes them too. So never recommend booking a room he wouldn't accept.
- `may have to leave early` or `no right to stay`: set the renovation date in the profile against the move-in date, and say what happens to his queue days (`docs/reports/sssb-renovation.md`).
- `standard` only means the listing has no contract note. If the profile knows of a planned renovation, say so first.
- `queue.recent` counts last leaders, not winners.
- No scores or stars. Never book, decline or log in.
- Queue days, destinations and briefs never go into this repo, a commit or a web search.

## 3. Building profiles
One Markdown file per building or area in `~/Documents/Personal/Housing/_claude/rooms/buildings/`, at most a page. Front matter: `area` (as SSSB writes it), `addresses` (a list such as `[Emmylundsvägen 1, Emmylundsvägen 3]`, or `all`), `checked` (the date).

Sections: contract and renovation, the building, everyday things (kitchen, laundry, internet, storage), around it (shops, gym, parks), noise, what residents say, unknown. Every line has its source; mark what is only a search summary or older than two years. Look for a renovation even when the listing says nothing: Jerum's listings didn't mention one.

SSSB's website: ask Simon before reading pages he hasn't approved, and never within 30 minutes of the last SSSB request.
