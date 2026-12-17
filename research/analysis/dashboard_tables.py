"""M8: the dashboard's offline tables, built on the Mac from raw sources kept outside git.

- `dashboard_sssb_ranges.csv`: the 2026 collector's (Svadola/sssb-stats) winner days and median
  rent by area × type for every month range in June–November 2026;
- `dashboard_bf_ranges.csv`: BF's tenant queue years and median rent by type × municipality ×
  rooms for every range of let years 2017–2026 (the per-flat pull ends 11 December 2026);
- `dashboard_fv_years.csv`: Förvaltaren's published yearly averages, each year once.

The first two sources are unlicensed or hold addresses and tenants' queue dates, so only
aggregates are written, and a cell keeps its figures only if no other published cell over
the same homes (another range, or a table of the history report) differs from it by fewer
than K homes: otherwise comparing the two would give away single listings (`guarded_ranges`).
Re-run only if a source changes:

    uv run python -m research.analysis.dashboard_tables \
        --raw ~/Documents/Personal/Housing/history-raw
"""

import argparse
import csv
import pathlib
import sys
from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence

from research.analysis import agg, dashboard, load

COLLECTOR = dashboard.month_span(dashboard.COLLECTOR_FIRST, dashboard.COLLECTOR_LAST)
BF_YEARS = [str(y) for y in range(2017, 2027)]
SSSB_K = agg.MIN_CELL
BF_K = dashboard.BF_MIN
ROOT = pathlib.Path(__file__).parents[2]
TABLES = ROOT / "docs/reports/history-analysis/tables"
FV_POINTS = ROOT / "research/history/fv_avg_points_2018_2025.csv"
RANGE_FIELDS = ["from", "to", "area", "type", "n", "median", "p25", "p75", "rent"]
BF_FIELDS = ["from", "to", "type", "kommun", "rooms", "n", "median", "p25", "p75", "rent"]
FV_FIELDS = ["year", "area", "rooms", "contracts", "avg_points"]

Group = tuple[Callable[[Mapping], Hashable | None], int]


def guarded_ranges(
    rows: Sequence[Mapping],
    periods: Sequence[str],
    period: Callable[[Mapping], str],
    keys: tuple[str, ...],
    value: str,
    k: int,
    fixed: Sequence[Group] = (),
    digits: int = 4,
) -> list[dict]:
    """n for every `keys` cell of every range of `periods`; quartiles and median rent only for
    cells of at least `k` rows that no other published cell can be subtracted from.

    Two published sets R and S whose symmetric difference holds 1 to k-1 rows give those rows
    away (n=5 and n=6 nested: the sixth value is 2·median₆ − x₃). Cells are taken biggest first;
    one is shown if, against every range already shown for its key and every `fixed` group
    (a published table elsewhere: a function from row to group, None for none, and the size
    from which that table shows quartiles), the difference is 0 or at least k. `rows` may
    reach beyond `periods`: those only fill the fixed groups. Rent only if every row has one.
    Pairwise only: a combination of three or more cells is not checked.
    """
    rows = [r for r in rows if r[value] is not None]
    published: dict[tuple, set[int]] = defaultdict(set)
    for i, r in enumerate(rows):
        for g, (fn, _) in enumerate(fixed):
            label = fn(r)
            if label is not None:
                published[(g, label)].add(i)
    published = {gk: ix for gk, ix in published.items() if len(ix) >= fixed[gk[0]][1]}
    groups_of: dict[int, list[tuple]] = defaultdict(list)
    for gk, ix in published.items():
        for i in ix:
            groups_of[i].append(gk)

    by_key: dict[tuple, dict[str, set[int]]] = defaultdict(lambda: defaultdict(set))
    for i, r in enumerate(rows):
        p = period(r)
        if p in periods:
            by_key[tuple(r[x] for x in keys)][p].add(i)

    def apart(a: set[int], b: set[int]) -> bool:
        if abs(len(a) - len(b)) >= k:
            return True
        d = len(a) + len(b) - 2 * len(a & b)
        return d == 0 or d >= k

    out = []
    for key in sorted(by_key, key=lambda t: tuple(str(x) for x in t)):
        per = by_key[key]
        cands = []
        for a, first in enumerate(periods):
            ix: set[int] = set()
            for last in periods[a:]:
                ix = ix | per.get(last, set())
                if ix:
                    cands.append((first, last, ix))
        shown: list[set[int]] = []
        for first, last, ix in sorted(cands, key=lambda c: (-len(c[2]), c[0], c[1])):
            ok = len(ix) >= k
            if ok:
                touched = {gk for i in ix for gk in groups_of[i]}
                ok = all(apart(ix, s) for s in shown) and all(
                    apart(ix, published[gk]) for gk in touched
                )
            part = [rows[i] for i in sorted(ix)]
            values = [r[value] for r in part]
            rents = [r.get("rent") for r in part]
            cell = {"from": first, "to": last, **dict(zip(keys, key, strict=True)), "n": len(ix)}
            cell |= dict.fromkeys(("median", "p25", "p75", "rent"))
            if ok:
                shown.append(ix)
                cell |= {
                    "median": agg.num(agg.quantile(values, 0.5), digits),
                    "p25": agg.num(agg.quantile(values, 0.25), digits),
                    "p75": agg.num(agg.quantile(values, 0.75), digits),
                }
                if all(x is not None for x in rents):
                    cell["rent"] = agg.num(agg.quantile(rents, 0.5), 0)
            out.append(cell)
    return sorted(out, key=lambda c: (c["from"], c["to"], *(str(c[x]) for x in keys)))


def collector_rows(stats: Iterable[Mapping]) -> list[dict]:
    """Closed listings with a winner, by deadline month (as `sssb_level` counts them), June to
    November. December's are left out of the guard as well: all 111 are in our own public
    history (`data` branch), so recovering them from the report's June–December cells gives
    nothing away that is not public already."""
    return [
        {"month": s["deadline"][:7], "area": s["area"], "type": s["type"],
         "final_days": s["final_days"], "rent": s["rent"],
         "near": 0 <= agg.hours_before(s["deadline"], s["final_ts"]) <= 1}
        for s in stats
        if s["closed"] and s["final_days"] is not None and s["deadline"][:7] in COLLECTOR
    ]  # fmt: skip


def _report_sssb() -> list[Group]:
    """sssb_level's cells (type, area × type, month × type), both measures, and routes."""
    out: list[Group] = []
    for near in (False, True):
        for by in (("type",), ("area", "type"), ("month", "type")):

            def fn(r, by=by, near=near):
                return tuple(r[x] for x in by) if r["near"] or not near else None

            out.append((fn, agg.MIN_CELL))
    return out


def sssb_ranges(stats: Iterable[Mapping]) -> list[dict]:
    return guarded_ranges(
        collector_rows(stats), COLLECTOR, lambda r: r["month"], ("area", "type"),
        "final_days", SSSB_K, _report_sssb(),
    )  # fmt: skip


def _report_bf() -> list[Group]:
    """The BF cells the history report and bf_perflat publish with quartiles."""
    recent = 2025  # bf_level and bf_level_area: the last two let years

    def last_two(*by: str):
        return lambda r: tuple(r[x] for x in by) if r["let_year"] >= recent else None

    return [
        (lambda r: (r["let_year"], r["kommun"], r["stadsdel"], r["rooms"], r["type"]), 5),
        (lambda r: (r["let_year"], r["type"]), agg.MIN_CELL),  # bf_trend_year_type, routes
        (last_two("type", "rooms"), agg.MIN_CELL),  # bf_level
        (last_two("type", "kommun", "rooms"), agg.MIN_CELL),  # bf_level_area
        (
            lambda r: (
                r["let_year"],
                r["let_date"][5:7],
                agg.bf_area_group(r["kommun"], r["stadsdel"]),
                r["type"],
            ),
            10,
        ),  # fmt: skip
    ]


def bf_ranges(flats: Iterable[Mapping]) -> list[dict]:
    return guarded_ranges(
        list(flats), BF_YEARS, lambda r: str(r["let_year"]), ("type", "kommun", "rooms"),
        "queue_years", BF_K, _report_bf(), digits=2,
    )  # fmt: skip


def fv_years(path: pathlib.Path) -> list[dict]:
    """One row per year, area and rooms (2025 was captured twice, from Wayback and live)."""
    seen = {}
    for r in load.csv_rows(path):
        key = (int(r["data_year"]), r["omrade"], r["antal_rum"])
        row = {
            "year": key[0],
            "area": key[1],
            "rooms": key[2],
            "contracts": int(r["antal_kontrakt"]),
            "avg_points": _int(r["snittpoang"]),
        }
        if key in seen and seen[key] != row:
            raise ValueError(f"two different rows for {key}")
        seen[key] = row
    return [seen[k] for k in sorted(seen)]


def _int(s: str) -> int | None:
    return int(s) if s else None


def _write(path: pathlib.Path, fields: Sequence[str], rows: Iterable[Mapping]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: "" if r[k] is None else r[k] for k in fields})


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", type=pathlib.Path, required=True, help="history-raw folder")
    ap.add_argument("--fv", type=pathlib.Path, default=FV_POINTS)
    ap.add_argument("--out", type=pathlib.Path, default=TABLES)
    args = ap.parse_args(argv)
    stats = load.sssb_stats(args.raw / "github" / "sssb-stats")
    flats = load.bf_perflat(args.raw / "bf_perflat" / "bf_perflat.csv")
    ranges = sssb_ranges(stats)
    bf = bf_ranges(flats)
    fv = fv_years(args.fv)
    _write(args.out / "dashboard_sssb_ranges.csv", RANGE_FIELDS, ranges)
    _write(args.out / "dashboard_bf_ranges.csv", BF_FIELDS, bf)
    _write(args.out / "dashboard_fv_years.csv", FV_FIELDS, fv)
    print(f"wrote {len(ranges)} SSSB, {len(bf)} BF and {len(fv)} FV rows to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
