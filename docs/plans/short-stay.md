# Plan: short stays in the watch

## Context
Simon is considering a room for about half a year before the summer 2027 move, if he keeps his queue days (25 Dec). Two routes fit: a student sublet on Akademisk kvart (AK), and an SSSB fixed-term room, flag "Tidsbestämt hyresavtal", at most 12 months ([SSSB](https://www.sssb.se/vara-olika-hyresavtal/): the days are kept if you stay the whole period). The watch misses both: move-ins before 1 April never alert, and AK alerts only on whole flats. The flag was last seen on five Kungshamra corridor rooms in January 2026 (web archive) and on none since our watch started on 26 November.

## Approach
New block in `config.yaml`; the normal `move_in` window stays as it is:
```yaml
short_stay:
  move_in_from: 2027-01-01   # up to move_in.to
  ak_room_contracts: [second_hand]   # AK rooms that alert; lodging in someone's home doesn't
```
1. **`config.py`**: parse and check the block (`move_in_from` ≤ `move_in.from`).
2. **SSSB** (`rules.py`): `fixed_term(listing)` matches "tidsbestäm" or "tidsbegräns" in the flags, ignoring case. Such a room uses the earlier start date. Type, rent and winnable/tied rules don't change. Standard rooms before April still don't alert.
3. **`run._worth_details`**: the same date rule, from public data only, so requests still show nothing about my days.
4. **AK** (`rules.ak_classify`): whole 1-room flats alert from the earlier date, and so do rooms with a listed contract type. Rent (6,000, up to 7,000 tagged "over budget") and places don't change.
5. **Alert text**: SSSB adds "Fixed term: you keep your days only if you stay the whole period". AK rooms say "room", and AK alerts show own or shared toilet and kitchen. Those two are read from the ad page for the push only, like the street, so there is no history schema change.
6. **Digest**: the new matches count as fitting; a fixed-term room isn't also counted in the "before April" line.

No new sources and no extra polling.

## Tests first (made-up values)
- Config: valid block; bad date, date after `move_in.from`, and unknown key rejected; the real file loads.
- SSSB: fixed term with a February move-in alerts when winnable or tied, not when behind, over the rent cap or before the start date. The same room without the flag doesn't alert. `_worth_details` gives the same answer whatever my days are.
- AK: a February flat and a second-hand room alert; a lodger room, a place outside the area and 7,001 kr don't. Missing toilet or kitchen details don't break the ad.
- An AK ad already in history that now fits is read again and pings once. Digest: no double count.

## Finish
`./scripts/check.sh`, a fresh-subagent review, PRD §3–§4, a report, STATUS and DECISIONS. Push the branch; the merge is Simon's.

## Needs your call
1. **Shared toilets:** AK rooms with one still alert, clearly marked (default), since the ad may be worth a look. Own bathroom stays a must for the summer room.
2. **First run:** about five AK ads already online would ping at once (default: let them).
