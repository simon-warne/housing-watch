# Plan: Strix studios in the watch

## Context
Simon decided on 16 Dec (DECISIONS.md:155) to add SSSB studios at Strix to the watch. Today the watch skips them. They are already an alert type ("1 rum & pentry", and since Nov 2026 SSSB labels the same 20 m² units at Armégatan 32 "1 rum & kök"), and Strix is in `area_tiers`. But their rent is above `rent.max` (6,000), and Strix isn't in `stretch_areas`. SSSB's archive shows the 20 m² Strix units at 6,864–7,172 kr in 2026 (6,927–6,978 in 2025, so about +3% a year). By move-in in 2027 they should cost about 7,100–7,400. So `rent.stretch` (7,000) wouldn't be enough even if Strix were a stretch area. Ground floor: at Strix the ground-floor units are *not* cheaper (7,058 at floor 0, versus 6,864 on floors 1–2). The one at 8,777 is a 31 m² unit and stays out.

## Approach: a per-area stretch cap
Add a new key to `config.yaml`, after `stretch_areas`:
```yaml
# Own stretch cap for an area (Simon, 2026-12-16: Strix studios, ~7,200 in 2026).
area_stretch:
  Strix: 7500
```
It works like the stretch band, with its own cap. A listing at Strix with rent ≤ 7,500 alerts only when I'm winnable or tied, and it carries the existing "over budget" tag. BF and FV don't change (they keep using `rent.stretch` in tier 1). Strix corridor rooms are under 6,000 anyway.

1. **`config.py`**: `Config.area_stretch: Mapping[str, int]` (keys casefolded) and `Config.stretch_cap(area) -> int | None` (the area's own cap, else `rent_stretch` if the area is in `stretch_areas`, else None). `is_stretch` stays for BF/FV callers. Validation: each area must be in `area_tiers`, each cap is an int > `rent.max`, and an area can't be in both `stretch_areas` and `area_stretch`. Add the key to `top`.
2. **`rules.classify`** (`src/housing_watch/rules.py:56`): `stretch = cap is not None and rent_max < rent <= cap and not BEHIND`.
3. **`run._worth_details`** (`src/housing_watch/run.py:185`): the same cap, still from public config only (so detail requests don't depend on my days).
4. **Digest**: unchanged. SSSB already lists over-budget 1-room rows with the "over budget" tag (`alerts._digest_line`).
5. **Ground floor**: unchanged. `rules.low_floor` ranks floor ≤ 0 last and never drops one.

## Tests first (made-up values; `config.yaml` stays public, no queue days)
- `tests/test_config.py`: parses `area_stretch`. Rejects: an area not in tiers, a cap ≤ `rent.max`, a non-int or bool cap, and an area in both lists. The real `config.yaml` still loads.
- `tests/test_rules.py`: Strix 7,172 winnable → eligible + over_budget. Tied → eligible. Behind → not eligible. 7,501 → not eligible. Another tier-5 area (Kungshamra) at 7,172 → not eligible. Idun keeps the 7,000 cap (7,001 → not eligible).
- `tests/test_run*.py`: `_worth_details` is true for Strix at 7,172 whatever the status, and false at 7,501. The public-traces test still passes.
- See them fail, then implement. Full `./scripts/check.sh`.

## Steps after green
Fresh-subagent review of the diff against this plan. Report `docs/reports/strix-studios.md` (≤ 1 screen), plan copied to `docs/plans/strix-studios.md`. DECISIONS line for each yes, STATUS updated. Work on a new branch `strix-studios` from `origin/main`, push the branch; merging to main is Simon's call.

## Verification
`./scripts/check.sh` green. Load the real `config.yaml` and classify a made-up Strix listing at 7,172 (move-in 2027-05-01, top days None) → eligible. Live check after merge: the next Strix studio in the move-in window shows up in a watch run's detail requests, and it alerts if winnable.

## Needs your call
- (a) Cap for Strix: **7,500** (default; it covers 2026's 7,172 plus about 4% for 2027). Same rule as the stretch band: alert only when winnable or tied, tagged "over budget".
- (b) Ground floor at Strix: **keep it as it is** (default). Ground-floor studios alert but rank last. At Strix they aren't cheaper in rent; the gain is the ~100–150 fewer days needed.
