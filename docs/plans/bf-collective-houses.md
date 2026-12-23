# Plan: BF collective houses in the weekly digest

## Context
Bostadsförmedlingen's collective houses (`Kollektivbostad`) are not a watched type, so they show nowhere ([co-living report](../reports/co-living.md), side finding 2). Of the 10 recorded so far, one was small and cheap: 24 m², 1 room, Hökarängen, 3,792 kr. Small ones should be listed in the digest, and never alert.

## Behaviour
- **Fits:** a type in the new config key `bf.collective_types: [Kollektivbostad]`, in `bf.municipalities`, at most `bf.alert_max_rooms` (1.5) rooms, rent known and at most `rent.max`. Anything else stays hidden, as today.
- **Never alerts:** these get their own category, `collective`. Only `alert` can alert or trigger a detail page, so there are no extra requests to BF.
- **Mac file:** listed last in the BF section, for example `BF Hökarängen, Kollektivbostad, 3,792 kr · apply by 2026-12-08 · collective house, check conditions, closed`. There is no detail page, so the queue dates and the move-in date are unknown; the row shows the deadline instead of "top ? · no detail yet".
- **Push:** one extra line, `BF collective houses: 1`, and none at 0. They are left out of "BF N seen, N winnable", so the title doesn't change. The line comes last in the BF summary: if the push is too long, it is cut before anything shown today.
- **Bostad snabbt:** checked first, as now.

## Steps
1. **Tests first**, made-up data, red output saved:
   - config: the key is read; missing, empty or overlapping with `bf.types` is an error;
   - rules: fits; too many rooms, too expensive, no rent, or outside the municipalities → hidden; Bostad snabbt unchanged;
   - **never alerts:** a collective house with a winning queue date, a move-in in the window and a detail fetched this run gives no alert, both early and in the last-call window. The same listing as a student flat does alert, which proves the test bites;
   - run: no detail page is requested for it, even close to the deadline;
   - digest: row, tag and count line; no line at 0; title and "seen" unchanged; a week with only collective houses.
2. **Code:** `config.yaml`, `config.py`, `rules.py` (`bf_category`), `alerts.py` (`_bf_digest`, `_bf_digest_line`).
3. **Check on real data:** rebuild weeks 49 and 50 to a scratch folder. Hökarängen appears in week 49. No Sandhamnsgatan flat appears in week 50; Hökarängen does, because it closed on 8 December. All other lines are identical before and after.
4. `./scripts/check.sh`, a fresh review of the diff, then the report, PRD §3 (it says collective housing is excluded), BACKLOG, DECISIONS and STATUS. Push the branch.

Not included: any redesign of the push (separate backlog item).

## Needs your call
1. **A collective house let as Bostad snabbt** would still alert as "first come", because Bostad snabbt keeps working as now. None has been seen so far. Default: keep it that way.
2. **PRD §3** changes from "exclude collective housing" to "BF collective houses: digest only, small and within rent". Default: yes.
