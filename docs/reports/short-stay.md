# Report: short stays in the watch (25 Dec 2026)

[Plan](../plans/short-stay.md), approved by Simon on 25 December.

## Done
- **SSSB fixed-term rooms** ("Tidsbestämt hyresavtal") alert from a move-in of 1 January 2027 when winnable or tied, with the same rent limits. The push says the queue days are kept only by staying the whole period. Standard rooms still wait for April.
- **Akademisk kvart:** whole 1-room flats alert from the same date, and so do rooms let second-hand. The push shows own or shared toilet and kitchen, and the title marks a shared toilet or one that isn't stated. Rooms in someone's home stay digest only. A whole flat let as lodging ("Inneboende") still counts as a flat, as before.
- **Digest:** the new matches are in the list to apply for, and a fixed-term room isn't also counted as "before April".
- No extra polling, no history schema change. Toilet and kitchen never reach the public history.

## Checked
- Tests written first (18 failed), then the full suite, ruff and gitleaks passed.
- Dry run on the 24 December history: five AK ads fit, so expect about five pings on the first run after the merge.

- A fresh review found no blockers and five small issues. Fixed test-first: a broken ad page was retried every run; the Mac list and the room brief called a fixed-term room too early; a typo in the contract list was accepted. The fifth was PRD wording (whole flats let as lodging).

## Decided by Simon
Shared toilets alert, clearly marked. Ads already online may ping at once.

## Not verified
- A live fixed-term room: none has been listed since 26 November. The flag's wording comes from archived pages (January 2026).
- Whether SSSB in practice lets you keep your days on such a contract: its general queue page doesn't mention the exception.
