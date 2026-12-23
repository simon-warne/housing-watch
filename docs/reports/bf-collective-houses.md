# BF collective houses in the weekly digest (2026-12-23)

[Plan](../plans/bf-collective-houses.md). Branch `bf-collective-houses`.

## Done
- Bostadsförmedlingen's collective houses (`Kollektivbostad`) with at most 1.5 rooms and rent up to `rent.max`, in the watched municipalities, are listed last in the Mac file's BF section, tagged "collective house, check conditions". The type is set in `config.yaml` (`bf.collective_types`).
- They never alert and never trigger a detail page, so there are no extra requests to BF.
- The push gets one line, `BF collective houses: N`, and none at 0. They are not counted in "BF N seen", so the title is unchanged.
- Larger or more expensive ones stay hidden, as before.

## Checked
- Tests first ([red output](evidence/bf-collective-houses-red.txt)). The never-alert tests passed from the start, because these houses were hidden, so they were proved by a deliberate break: with the type treated as an ordinary watched one, [they fail](evidence/bf-collective-houses-mutation.txt).
- Weeks 49 and 50 rebuilt from the real history to a scratch folder with the old and the new code. The only differences are the count line, the BF section's row count and one row: Hökarängen, 3,792 kr. It is in both weeks because it closed on 8 December. None of the nine Sandhamnsgatan flats appears.
- Full check green: lint, secret scan and 1,498 tests. A fresh review of the diff found nothing to fix.

## Decided by Simon (23 December)
- A collective house let as Bostad snabbt still alerts as "first come". None has been seen so far.
- PRD §3 now lists this exception to "exclude collective housing".

## Limits
- Without a detail page, the queue dates and move-in date are unknown: the row shows the deadline instead, and a move-in outside the window is not filtered out.
- Age limits and own queues are not read. The tag says to check the ad.
