"""M8: the dashboard's two offline tables, built on the Mac from raw sources kept outside git.

- `dashboard_sssb_ranges.csv`: the 2026 collector's (Svadola/sssb-stats) winner days and median
  rent by area × type for every month range in June–November 2026;
- `dashboard_bf_ranges.csv`: BF's tenant queue years and median rent by type × municipality ×
  rooms for every month range of 2026 lettings (the per-flat pull ends 11 December 2026), only
  cells of at least five lettings;
- `dashboard_fv_years.csv`: Förvaltaren's published yearly averages, each year once.

The first two sources are unlicensed or hold addresses and tenants' queue dates, so only these
aggregates are written, with the small-cell rule (no listing, address or single value).
Re-run only if a source changes:

    uv run python -m research.analysis.dashboard_tables \
        --raw ~/Documents/Personal/Housing/history-raw
"""

import argparse
import csv
import pathlib
import sys
from collections.abc import Iterable, Mapping, Sequence

from research.analysis import agg, dashboard, load

COLLECTOR = dashboard.month_span(dashboard.COLLECTOR_FIRST, dashboard.COLLECTOR_LAST)
BF_MONTHS = dashboard.month_span("2026-01", "2026-12")
ROOT = pathlib.Path(__file__).parents[2]
TABLES = ROOT / "docs/reports/history-analysis/tables"
FV_POINTS = ROOT / "research/history/fv_avg_points_2018_2025.csv"
RANGE_FIELDS = ["from", "to", "area", "type", "n", "median", "p25", "p75", "rent"]
BF_FIELDS = ["from", "to", "type", "kommun", "rooms", "n", "median", "p25", "p75", "rent"]
FV_FIELDS = ["year", "area", "rooms", "contracts", "avg_points"]


def collector_rows(stats: Iterable[Mapping]) -> list[dict]:
    """Closed listings with a winner, by deadline month (as `sssb_level` counts them)."""
    return [
        {"month": s["deadline"][:7], "area": s["area"], "type": s["type"],
         "final_days": s["final_days"], "rent": s["rent"]}
        for s in stats
        if s["closed"] and s["final_days"] is not None and s["deadline"][:7] in COLLECTOR
    ]  # fmt: skip


def sssb_ranges(stats: Iterable[Mapping]) -> list[dict]:
    return dashboard.range_cells(collector_rows(stats), COLLECTOR)


def bf_ranges(flats: Iterable[Mapping]) -> list[dict]:
    rows = [{**f, "month": f["let_date"][:7]} for f in flats if f["let_date"][:7] in BF_MONTHS]
    cells = dashboard.range_cells(
        rows, BF_MONTHS, keys=("type", "kommun", "rooms"), value="queue_years", digits=2
    )
    return [c for c in cells if c["n"] >= agg.MIN_CELL]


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
