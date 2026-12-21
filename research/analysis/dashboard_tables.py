"""M8: the dashboard's offline tables, built on the Mac from raw sources kept outside git.

- `dashboard_sssb_ranges.csv`: the 2026 collector's (Svadola/sssb-stats) winner days and median
  rent by area × type for every month range in June–November 2026;
- `dashboard_bf_ranges.csv`: BF's tenant queue years and median rent by type × municipality ×
  rooms for every range of let years 2017–2026 (the per-flat pull ends 11 December 2026);
- `dashboard_fv_years.csv`: Förvaltaren's published yearly averages, each year once.

The first two sources are unlicensed or hold addresses and tenants' queue dates, so only
aggregates are written, and a cell keeps its figures only if no other published cell over
the same homes (another range, or a cell the privacy audit kept in the report or the
committed BF aggregates) differs from it by fewer than K homes: otherwise comparing the two
would give away single listings (`guarded_ranges`). They are rebuilt with every other public
table by the privacy audit, which passes those kept cells in:

    uv run --group research python -m research.analysis.privacy_audit \
        --raw ~/Documents/Personal/Housing/history-raw --db <history.sqlite> \
        --data-commit <sha> --confirm
"""

import csv
import pathlib
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence

from research.analysis import agg, dashboard, load, trace

COLLECTOR = dashboard.month_span(dashboard.COLLECTOR_FIRST, dashboard.COLLECTOR_LAST)
BF_YEARS = [str(y) for y in range(2017, 2027)]
SSSB_K = agg.MIN_CELL
BF_K = dashboard.BF_MIN
ROOT = pathlib.Path(__file__).parents[2]
TABLES = ROOT / "docs/reports/history-analysis/tables"
FV_POINTS = ROOT / "research/history/fv_avg_points_2018_2025.csv"
RANGE_STATS = ["median", "p25", "p75", "rent", "p10", "p90"]
RANGE_FIELDS = ["from", "to", "area", "type", "n", *RANGE_STATS]
BF_FIELDS = ["from", "to", "type", "kommun", "rooms", "n", *RANGE_STATS]
FV_FIELDS = ["year", "area", "rooms", "contracts", "avg_points"]

Rid = tuple[str, int]


def guarded_ranges(
    rows: Sequence[Mapping],
    periods: Sequence[str],
    period: Callable[[Mapping], str],
    keys: tuple[str, ...],
    value: str,
    k: int,
    published: Iterable[frozenset[Rid]] = (),
    digits: int = 4,
) -> list[dict]:
    """n for every `keys` cell of every range of `periods`; quartiles and median rent only for
    cells of at least `k` rows that no other published cell can be subtracted from.

    Two published sets R and S whose symmetric difference holds 1 to k-1 rows give those rows
    away (n=5 and n=6 nested: the sixth value is 2·median₆ − x₃). Cells are taken biggest first;
    one is shown if, against every range already shown for its key and every `published` set
    (cells shown elsewhere, as (source, row) ids from `trace`), the difference is 0 or at
    least k. A row is known by its traced id, or by its position if untraced. Rent only if every
    row has one. Pairwise only: a combination of three or more cells is not checked.
    """
    rows = [r for r in rows if r[value] is not None]
    rid = [trace.rid_of(r) or ("", i) for i, r in enumerate(rows)]
    present = set(rid)
    sets_of: dict[Rid, list[frozenset[Rid]]] = defaultdict(list)
    for s in published:
        for x in s:
            if x in present:
                sets_of[x].append(s)

    by_key: dict[tuple, dict[str, set[Rid]]] = defaultdict(lambda: defaultdict(set))
    row_of = dict(zip(rid, rows, strict=True))
    for x, r in zip(rid, rows, strict=True):
        p = period(r)
        if p in periods:
            by_key[tuple(r[c] for c in keys)][p].add(x)

    out = []
    for key in sorted(by_key, key=lambda t: tuple(str(x) for x in t)):
        per = by_key[key]
        cands = []
        for a, first in enumerate(periods):
            ix: set[Rid] = set()
            for last in periods[a:]:
                ix = ix | per.get(last, set())
                if ix:
                    cands.append((first, last, ix))
        shown: list[set[Rid]] = []
        for first, last, ix in sorted(cands, key=lambda c: (-len(c[2]), c[0], c[1])):
            ok = len(ix) >= k
            if ok:
                touched = {id(s): s for x in ix for s in sets_of[x]}
                ok = all(agg.apart(ix, s, k) for s in shown) and all(
                    agg.apart(ix, s, k) for s in touched.values()
                )
            part = [row_of[x] for x in sorted(ix)]
            values = [r[value] for r in part]
            rents = [r.get("rent") for r in part]
            cell = {"from": first, "to": last, **dict(zip(keys, key, strict=True)), "n": len(ix)}
            cell |= dict.fromkeys(RANGE_STATS)
            if ok:
                shown.append(ix)
                cell |= {
                    "median": agg.num(agg.quantile(values, 0.5), digits),
                    "p25": agg.num(agg.quantile(values, 0.25), digits),
                    "p75": agg.num(agg.quantile(values, 0.75), digits),
                }
                if agg.whiskers_allowed(len(values)):
                    cell["p10"] = agg.num(agg.quantile(values, 0.1), digits)
                    cell["p90"] = agg.num(agg.quantile(values, 0.9), digits)
                if all(x is not None for x in rents):
                    cell["rent"] = agg.num(agg.quantile(rents, 0.5), 0)
            out.append(trace.mark(cell, part))
    return sorted(out, key=lambda c: (c["from"], c["to"], *(str(c[x]) for x in keys)))


def collector_rows(stats: Iterable[Mapping]) -> list[dict]:
    """Closed listings with a winner, by deadline month (as `sssb_level` counts them), June to
    November (December's belong to our own watch's span)."""
    return [
        trace.carry(
            {"month": s["deadline"][:7], "area": s["area"], "type": s["type"],
             "final_days": s["final_days"], "rent": s["rent"]},
            s,
        )
        for s in stats
        if s["closed"] and s["final_days"] is not None and s["deadline"][:7] in COLLECTOR
    ]  # fmt: skip


def sssb_ranges(stats: Iterable[Mapping], published: Iterable[frozenset[Rid]] = ()) -> list[dict]:
    return guarded_ranges(
        collector_rows(stats), COLLECTOR, lambda r: r["month"], ("area", "type"),
        "final_days", SSSB_K, published,
    )  # fmt: skip


def bf_ranges(flats: Iterable[Mapping], published: Iterable[frozenset[Rid]] = ()) -> list[dict]:
    return guarded_ranges(
        list(flats), BF_YEARS, lambda r: str(r["let_year"]), ("type", "kommun", "rooms"),
        "queue_years", BF_K, published, digits=2,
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


def write(path: pathlib.Path, fields: Sequence[str], rows: Iterable[Mapping]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: "" if r[k] is None else r[k] for k in fields})
