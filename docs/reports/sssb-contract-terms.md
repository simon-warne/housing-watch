# Report: SSSB contract terms in the alerts (25 Dec 2026)

[Plan](../plans/sssb-contract-terms.md), Part 1 approved by Simon on 25 December. Branch `sssb-contract-terms`, not merged.

## Done
- **Winnable and last-call pushes for SSSB rooms** say when the contract isn't standard: "May have to leave early: renovation planned", "No right to stay: SSSB can end the contract", the fixed-term line, or "Contract terms unclear: check the listing". Standard contracts get no line. Terms not read yet count as unclear, since silence would look like a standard contract.
- **No extra polling:** the notes come with the detail request the watch already makes. History schema v8 stores the category, never the text.
- **Older bug fixed:** SSSB sometimes publishes a room again at its deadline without it leaving the list (10 times between 26 November and 24 December). The watch kept the old deadline, so a matching room would have counted as closed and never alerted. None of the 10 was affected: no room has matched yet.

## Checked
- Tests first ([red](evidence/contract-terms-red.txt)), then the full suite, ruff and gitleaks.
- The real history (24 December copy) migrates from v7 to v8 with its rows unchanged.
- On 2,881 real listings the categories are 2,144 standard, 464 leave early, 125 no right to stay and 148 unclear (from the notes alone, without the flags).
- A room without notes gets an empty text from SSSB (seen on a Jerum room, 24 December), read as standard.
- A fresh review found no leak and no duplicate pings. Five gaps are fixed test-first ([red](evidence/contract-terms-review-red.txt)): a detail page that lags the list, contract limits under a harmless heading, a room back after one run off the list, an unreadable page erasing known terms, and old rooms competing with new ones for detail requests.

## Known limits
- "Renovation planned" is slightly off for 6 of the 464: SSSB wants those as evacuation homes for other tenants.
- New wordings can still be misread: a note saying a contract is *not* fixed term would read as fixed term. None has been seen.
- If SSSB sent an empty note by mistake, the room would look standard.

## Not verified
- A live alert with a contract line: no room with a move-in from April has been listed yet.

## At the merge
Fast-forward `mac-digest-main` too: the Sunday digest and `/room` run from it, and older code refuses a v8 history.
