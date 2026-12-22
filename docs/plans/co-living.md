# Plan: co-living as a fallback (research only)

## Context
Co-living was skipped in the 17 Dec scan ([other-sources](../reports/other-sources.md)): "~5,000–11,000 kr all-in, not researched, possible fallback". Simon now wants it checked (23 Dec). The question: **if no SSSB room is winnable for summer 2027, is any co-living in Stockholm good enough to fall back on, and does it need watching?**

A first search gives few firm prices. It suggests rents from about 5,000 to 13,000 kr with bills included; the one exact figure found was 8,495 kr (Barkarby). So the likely answer is "over budget", and the session should settle that quickly rather than go deep.

Outcome: a one-screen report with a verdict per operator: **fallback** (and when to contact them), **watch**, or **skip**. No scraper and no code.

## What counts as a fit
From the Housing criteria:
- **Rent:** ≤ 6,000 kr fits, 6,001–7,000 is a stretch, above that is over budget. Compare all-in cost: rent plus membership and fees, noting what is included (electricity, broadband, furniture).
- **Must:** own bathroom. A shared kitchen is fine.
- **Commute:** about 30 min (35 is fine) to KTH, SSE and the centre, estimated from the nearest station.
- **Move-in:** April–October 2027, June–August preferred.
- **Terms:** minimum stay, notice, deposit, who can apply (students, income requirement), contract type, and whether signing affects other queues.

## Steps
1. **Find the operators.** Start with Colive, Homii, K9, Allihoop, Bromma Friends, Udda and the Barkarby residence. Add others that search turns up, and drop any that have closed. Aggregators (coliving.com, Uniplaces) are only used to find operators.
2. **Read each operator's own pages:** prices, room types, locations, terms and how rooms are allocated (first come, queue or selection).
3. **Check watchability only for operators that fit:** terms on automated collection, robots.txt, whether vacancies are public, and whether they have their own alerts.
4. **Compare with what Simon has:** SSSB corridor rooms and Akademisk kvart sublets, on all-in cost and commute.
5. **Write the verdicts**, with what couldn't be checked.

## Rules (same as the 17 and 20 Dec scans)
- Desk research first: web search and the web-fetch tool on public pages. Stop at a site that refuses automated fetches.
- Our own GETs only if a fitting site needs a closer look: at most ~10 per site, logged out, ≥ 5 s apart, user-agent `housing-watch/0.1 (+github.com/simon-warne/housing-watch)`, each one logged.
- Never log in, register, apply, join a waiting list or contact anyone.
- The repo is public: no queue days or personal details in the report.

## Files (worktree `../housing-watch-analysis`, branch `co-living`, already created from `origin/main` with Simon's yes logged)
- New: `docs/plans/co-living.md` (this plan) and `docs/reports/co-living.md`, in the table format of `docs/reports/student-boards.md`.
- New, only if we make our own GETs: `docs/reports/evidence/co-living-requests.log`.
- `docs/BACKLOG.md`: move co-living out of "Later", with the outcome. `docs/reports/other-sources.md`: link the new report from the co-living row.
- `docs/DECISIONS.md`: each further yes, in the same turn. `docs/STATUS.md`: updated at the end.
- **November checks, in the same branch:** record what is confirmed (365 runs in 7 days with 0 gaps over 45 min; digest files for weeks 49–51 written 17:20–17:22; SBS and Heimstaden sections present) in STATUS and the M4 and M7 reports. The Mina sidor comparison, false alerts and the Sunday push stay open until Simon answers.

## Verification
- Every price and term in the report links to its source and says when it was read. Operator pages are kept apart from second-hand claims.
- `./scripts/check.sh` passes (lint, tests, secret scan). No code changes are expected.
- Push the branch. Merging into main waits for Simon's yes.

## Needs your call
1. **Budget:** I use 7,000 kr all-in as the ceiling, and list the cheapest option above it for reference. Default: yes.
2. **Own bathroom stays a must**, even for a fallback. Default: yes; rooms without one are only mentioned if they are otherwise a clear fit.
