# Plan: SSSB contract terms (was: details for every listing)

Part 1 approved by Simon on 25 December 2026, with the line for unclear terms. Part 2 is not built.

## Context
Simon asked for a plan to read the detail page of every SSSB listing (25 Dec). The idea promised three things. Checked before planning, against 2,881 raw listings from the sssb-stats collector (June–12 December 2026) and our own history up to 24 December:

| Promised | Finding |
|---|---|
| Own bathroom or not | **Not on the page.** None of 1,212 corridor rooms mentions a bathroom. Only collective rooms and rooms in a double do, and their type already says it is shared. |
| Exact deadlines | **Mostly known already.** A room leaves the feed on the first run after its deadline: median 7 min later, never before it (163 closings matched). The long gaps are missed or failed runs, up to 5.6 h. |
| Contract terms | **Useful.** They vary within an area. Forum corridor rooms: 97 standard, 24 "may have to leave early", 1 "no right to stay", 1 unclear. Pax: 34 standard, 121 "no right to stay". |

So the plan is built around contract terms. They matter most in the phone alert, when Simon decides whether to book.

## Part 1: contract terms in the alerts (recommended)
No extra requests: the notes are one more widget in the detail request the watch already makes for matching rooms.
1. **`sssb.py`:** move `parse_notes`, `contract` and `Contract` here from `room.py`, which imports them. Add the `objektpubliceringstexter` widget to `detail_url`, and `contract` to `Detail`. Notes that are missing or unreadable give "unknown" and never block the deadline or an alert.
2. **`history.py`, schema v8:** a nullable `contract` column on `observations`, carried forward like the deadline. NULL means never read. Only the category is stored, never the text.
3. **`run.pick_details`:** a matching room with a deadline but no contract is read once more.
4. **`alerts.py`:** one line per alert. A contract change alone never pings.

| Category | Line in the push |
|---|---|
| Standard | none |
| May have to leave early | "May have to leave early: renovation planned" |
| No right to stay | "No right to stay: SSSB can end the contract" |
| Fixed term | today's line, unchanged |
| Unknown | "Contract terms unclear: check the listing" |

## Part 2: the same for every SSSB listing (not recommended now)
The remaining rooms use the spare places under the cap of 25 a run, after the matching ones. That is about 12 extra requests a day on average, but they come in batches: 86 listings appeared on 21 December, which takes four runs (about two hours). It needs a PRD §5 change, since details are limited to matching rooms.

The gain is contract terms for rooms Simon wouldn't book, plus exact deadlines when a room is relisted without leaving the feed. The collector's raw data already has texts and deadlines for June–12 December (unlicensed: aggregates only).

## Tests first (made-up values, saved pages)
- Each category from saved notes; missing, empty and odd notes; a broken note keeps the deadline and the alert.
- Migration v7 → v8 leaves old rows untouched; the contract carries forward; a relisted room starts with none.
- A matching room with a deadline but no contract is read once, not every run.
- Each alert line, the 2,000-byte push cap, and no ping when only the contract changes.
- The room brief gives the same answers as before the move.

## Finish
`./scripts/check.sh`, a fresh-subagent review, PRD §4, a report, STATUS and DECISIONS. The merge is Simon's. `mac-digest-main` must be fast-forwarded with it, because the old code refuses a v8 history.

## Not verified
- Contract lines on a live alert: no room with a move-in from April has been listed yet.

## Needs Simon's call
1. **Scope:** Part 1 only (default), both parts, or neither.
2. **Unclear terms:** show the "check the listing" line (default) or stay silent. The collector's data has 148 such listings of 2,881, 89 of them Kungshamra "1 rum & kök".
