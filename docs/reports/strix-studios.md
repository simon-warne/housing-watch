# Report: Strix studios in the watch (16 Dec 2026)

Plan: [plans/strix-studios.md](../plans/strix-studios.md). Branch `strix-studios`.

## Done
- `config.yaml` has a new key, `area_stretch: {Strix: 7500}`: an area's own SSSB stretch cap. `Config.stretch_cap(area)` returns that cap, or `rent.stretch` for `stretch_areas`, or None. `rules.classify` and `run._worth_details` both use it. BF and FV are unchanged.
- A Strix listing of an alert type that costs 6,001–7,500 kr alerts only when I'm winnable or tied, and is tagged "over budget". Detail requests for it depend only on public facts (tested with top days 10,000).
- The loader rejects: a missing key, something other than a mapping, an area not in `area_tiers`, a cap at or below `rent.max`, a cap that isn't an integer (also a bool or None), an area also in `stretch_areas`, and an area listed twice. Area names are stripped and casefolded.
- PRD §3 has a new Strix line. Two DECISIONS lines.
- Tests first ([red output](evidence/strix-studios-red.txt): 9 failures). Now 1,228 pass; full `./scripts/check.sh` is green ([output](evidence/strix-studios-check.txt)).
- The saved SSSB page has two Strix 1 rum & kök listings (6,864 and 7,172 kr, top 94). With the test's 180 days they now alert, so I raised the fixed alert counts in alerts and run tests from 6 to 8, and the detail-request count (`PUBLIC`) from 12 to 14. Kungshamra at 7,179 still doesn't alert.
- Smoke test with the real config: a made-up Strix studio at 7,172, move-in 2027-05-01, nobody applied → eligible, over budget.
- Fresh-subagent review: no bugs and no gaps. One nit fixed (area names stripped).

## Decided by Simon
- Strix gets its own cap of 7,500 kr, under the stretch-band rule.
- Ground-floor studios stay as they are: they alert, ranked last.

## Open for Simon
- Merge `strix-studios` into main (a fast-forward from `origin/main`).

## Not verified
- Live: the next Strix studio with a move-in from April 2027 should get a detail request in a watch run, and it should alert if winnable.
- Worth watching (from the review): 14 listings now qualify for a detail request against a cap of 10 per run. Strix ranks low, so in a busy week its first detail can come one run (30 min) later. The 48-hour rotation still covers every listing within two runs.
