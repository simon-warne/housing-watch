"""Privacy audit: no single row of a protected source can be recovered from the public tables.

Protected: sssb-stats (Svadola, unlicensed), Nästet (unlicensed) and BF's per-flat lettings
(addresses with tenants' queue dates). Two published figures over sets that differ by 1 to k-1
rows give those rows away (n=5 nested in n=6: x₆ = 2·median₆ − x₃), and a figure from fewer than
k rows is too close to single rows on its own. k is 5 (SSSB, Nästet) and 10 (BF).

`rebuild` writes every public table that touches these sources, each traced to the exact rows
behind its figures (`trace`): the report's tables, the committed BF aggregates and the dashboard's
offline tables. Cells are kept biggest first, as the dashboard's guard does; a cell that fails
against one already kept, or is too small, keeps only its n. Pairwise only, plus a sampled
three-way count for the report. It prints table names, row numbers and sizes, never a value.

    uv run --group research python -m research.analysis.privacy_audit \\
        --raw ~/Documents/Personal/Housing/history-raw --db <history.sqlite> \\
        --data-commit <sha> --confirm [--check-only --out <scratch dir>]

`--check-only` audits what is committed now (the report as this code builds it, written to
`--out`, plus the committed BF aggregates and dashboard tables) and changes nothing else.
"""

import argparse
import itertools
import json
import pathlib
import random
import re
import sys
import tempfile
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from research.analysis import agg, build_report, dashboard_tables, features, load, trace
from research.history import bf_perflat as bp

K = {"sssb-stats": agg.MIN_CELL, "nastet": agg.MIN_CELL, "bf": bp.MIN_CELL}
STATS = ("median", "p25", "p75")
CI = ("ci_low", "ci_high")
COMPARE = ("median_yes", "median_no", "effect", "ci_low", "ci_high", "p")
WIN = ("exactly_90", *(f"le_{t}" for t in build_report.WIN_THRESHOLDS))
YEARS = ("median_years", "p25_years", "p75_years")
RANGES = (*STATS, "rent", "p10", "p90")

# Every table that holds a figure from a protected source: the columns that reveal a value.
# Keys and sizes (n, listings, cells, n_yes …) stay; a blanked cell keeps them.
FIGURES: dict[str, tuple[str, ...]] = {
    "sssb_level_type": (*STATS, *CI),
    "sssb_level_area_type": STATS,
    "sssb_level_month_type": (*STATS, *CI, "p10", "p90"),
    "sssb_level_month_fixed_area": ("index",),
    "sssb_win_share": WIN,
    "sssb_status_vs_leader": agg.STATUS_OUTCOMES,
    "sssb_status_vs_leader_month": agg.STATUS_OUTCOMES,
    "sssb_within_listing": ("median_gap", "p25_gap", "p75_gap", "same_leader", "overtaken",
                            "fell", "median_applicants", "median_final_applicants"),
    "sssb_relisting": build_report.RELIST_FIGURES,
    "routes": YEARS,
    "validity_timing": STATS,  # the collector's sample time per listing is one of its values
    "validity_sssb": ("identical", "within_1", "within_7", "median_diff", "p10_diff",
                      "p90_diff", "only_we_saw_a_leader", "only_they_saw_a_leader"),
    "validity_diff_hist": ("n",),  # a histogram's counts are its figures
    "d_explore": COMPARE,
    "d_win_share": tuple(features.SHARES),
    "d_tail": ("tail_n", "share_all", "share_tail"),  # the tail is cut by every row's value
    "d_cluster_90": ("exactly_90",),
    "d_status_lower": ("lower", "share"),
    "d_area_distance": ("median_resid",),
    "d_confirm": (*COMPARE, "p_holm", "verdict"),
    "d_confirm_nulls": COMPARE,
    "d_confirm_sensitivity": COMPARE,
    "d_confirm_win_share": tuple(features.SHARES),
    "bf_trend_year_type": STATS,
    "bf_level": STATS,
    "bf_level_area": STATS,
    "bf_perflat_agg": (*YEARS, "median_rent"),
    "bf_perflat_month_agg": YEARS,
    "dashboard_sssb_ranges": RANGES,
    "dashboard_bf_ranges": RANGES,
}  # fmt: skip
# Tables built from a protected source that show no value of it.
NOT_FIGURES = {
    "sssb_open_days": "deadline minus publication date: both public on SSSB's own pages",
    "d_split": "how many units and listings each set holds",
    "d_relisting": "whether a flat came back, from publication dates public on SSSB's pages",
}
# Tables with no protected row at all (own watch, SSSB archive, Förvaltaren), or computed
# only from the committed BF aggregates, so they add nothing those don't show.
PUBLIC = {
    name: "public source"
    for name in (
        "sssb_trend_area_avg",
        "sssb_trend_capture",
        "sssb_trend_capture_area",
        "sssb_trend_capture_fixed_mix",
        "sssb_season_vacancies",
        "sssb_growth_own",
        "bf_level_own",
        "fv_trend",
        "fv_trend_fixed_mix",
        "fv_level",
        "fv_own_applicants",
        "dashboard_fv_years",
    )
} | {  # fmt: skip
    "bf_trend_fixed_mix": "from bf_perflat_agg.csv only",
    "bf_season_month": "from bf_perflat_month_agg.csv only",
}
# Columns that give each other away: blank one, blank all (effect = median_yes − median_no).
LINKED: dict[str, tuple[str, ...]] = {
    "d_explore": COMPARE,
    "d_confirm": (*COMPARE, "p_holm", "verdict"),
    "d_confirm_nulls": COMPARE,
    "d_confirm_sensitivity": COMPARE,
}
HOLM_FAMILIES = ("S", "N")  # Holm-adjusted together (features.confirm_tables)
AGGREGATES = {"bf_perflat_agg": bp.AGG_FIELDS, "bf_perflat_month_agg": bp.MONTH_FIELDS}
DASHBOARD = {
    "dashboard_sssb_ranges": dashboard_tables.RANGE_FIELDS,
    "dashboard_bf_ranges": dashboard_tables.BF_FIELDS,
}
UNMATCHED = "_unmatched"
THREE_WAY_BUDGET = 200_000
SEED = 20261217
LINE = re.compile(r"[a-z0-9_ ,:·=\[\]()|–\-]*")  # what `render` may print: no decimals, no keys


@dataclass(frozen=True)
class Cell:
    """One published figure group: these columns of this row come from these source rows."""

    table: str
    row: int
    cols: tuple[str, ...]
    source: str
    ids: frozenset[int] = field(repr=False)


@dataclass(frozen=True)
class Failure:
    cell: Cell
    reason: str  # "small" or "pair"
    other: Cell | None = None


@dataclass
class Result:
    check_only: bool
    before: list[Failure]
    blanked: set[Cell]
    after: list[Failure]
    three: dict[str, dict[str, int]]
    shown: dict[str, int]  # figure cells per table before the fix
    unmatched: dict[str, int] = field(default_factory=dict)  # committed rows with no raw cell


def k_of(source: str) -> int:
    return K.get(source, agg.MIN_CELL)


def _shown(v: object) -> bool:
    return v is not None and v != ""


def cells(tables: Mapping[str, Sequence[Mapping]]) -> list[Cell]:
    """Every published figure group of the tables in FIGURES, one per protected source."""
    out = []
    for name in sorted(tables):
        figs = FIGURES.get(name)
        if not figs:
            continue
        for i, row in enumerate(tables[name]):
            groups = trace.sets(row)
            named = {c for g in groups if g for c in g}
            for g, by_source in groups.items():
                cols = tuple(c for c in figs if c not in named) if g is None else tuple(g)
                if not any(_shown(row.get(c)) for c in cols):
                    continue
                for source, ix in by_source.items():
                    if ix:
                        out.append(Cell(name, i, cols, source, ix))
    return out


def _by_source(cs: Iterable[Cell]) -> dict[str, list[Cell]]:
    out: dict[str, list[Cell]] = defaultdict(list)
    for c in cs:
        out[c.source].append(c)
    return dict(sorted(out.items()))


def _probe(c: Cell, k: int) -> list[int]:
    """Any k of a cell's rows: a set 1 to k-1 rows away from it holds at least one of them."""
    return list(itertools.islice(c.ids, k))


def _index(group: Sequence[Cell]) -> dict[int, list[int]]:
    index: dict[int, list[int]] = defaultdict(list)
    for j, c in enumerate(group):
        for x in c.ids:
            index[x].append(j)
    return index


def failures(cs: Iterable[Cell]) -> list[Failure]:
    """Cells under k rows, and pairs of cells 1 to k-1 rows apart (each pair once)."""
    out = []
    for source, group in _by_source(cs).items():
        k = k_of(source)
        index = _index(group)
        for j, c in enumerate(group):
            if len(c.ids) < k:
                out.append(Failure(c, "small"))
                continue
            near = {m for x in _probe(c, k) for m in index[x] if m > j}
            for m in sorted(near):
                other = group[m]
                if len(other.ids) >= k and not agg.apart(c.ids, other.ids, k):
                    out.append(Failure(c, "pair", other))
    return out


FIRST = ("d_confirm", "d_confirm_nulls", "d_confirm_sensitivity")  # pre-registered (Simon)


def _rank(c: Cell) -> tuple:
    return (c.table not in FIRST, -len(c.ids), c.table, c.row, c.cols)


def choose(cs: Iterable[Cell]) -> set[Cell]:
    """The cells to blank: the confirm step's tests first, then biggest first; a cell is kept if
    it is big enough and apart from every cell already kept (as `guarded_ranges` does)."""
    blanked = set()
    for source, group in _by_source(cs).items():
        k = k_of(source)
        kept: list[Cell] = []
        index: dict[int, list[int]] = defaultdict(list)
        for c in sorted(group, key=_rank):
            near = {m for x in _probe(c, k) for m in index.get(x, ())}
            if len(c.ids) < k or not all(agg.apart(c.ids, kept[m].ids, k) for m in near):
                blanked.add(c)
                continue
            for x in c.ids:
                index[x].append(len(kept))
            kept.append(c)
    return blanked


def blank(tables: Mapping[str, Sequence[dict]], blanked: Iterable[Cell]) -> None:
    """Empty each cell's columns, with every column linked to them; a blanked confirm test also
    empties its family's Holm values, which are m·p of its own p otherwise."""
    families: set[str] = set()
    for c in blanked:
        row = tables[c.table][c.row]
        linked = LINKED.get(c.table, ())
        for col in (*c.cols, *(linked if set(c.cols) & set(linked) else ())):
            if not (col == "verdict" and row.get("family") not in HOLM_FAMILIES):
                row[col] = None  # a seed test's "seen before" is a label, not a figure
        if c.table == "d_confirm":
            families.add(row["family"])
    for row in tables.get("d_confirm", ()):
        if row["family"] in families & set(HOLM_FAMILIES):
            row["p_holm"] = row["verdict"] = None


def three_way(cs: Iterable[Cell], budget: int = THREE_WAY_BUDGET) -> dict[str, dict[str, int]]:
    """Sampled: cells A with two disjoint cells B, C inside them that leave 1 to k-1 of A's rows
    (A − B − C). Only counted, for the report; the fix is pairwise."""
    out = {}
    rng = random.Random(SEED)
    for source, group in _by_source(cs).items():
        k = k_of(source)
        index = _index(group)
        tried = hits = 0
        order = list(range(len(group)))
        rng.shuffle(order)
        per_cell = max(1, budget // max(1, len(group)))
        for j in order:
            a = group[j]
            probe = rng.sample(sorted(a.ids), min(len(a.ids), 32))
            inside = sorted(
                {
                    m
                    for x in probe
                    for m in index[x]
                    if m != j and len(group[m].ids) < len(a.ids) and group[m].ids <= a.ids
                }
            )
            n_pairs = len(inside) * (len(inside) - 1) // 2
            pairs = (rng.sample(inside, 2) for _ in range(min(n_pairs, per_cell)))
            for b, c in pairs:
                tried += 1
                sb, sc = group[b].ids, group[c].ids
                if sb.isdisjoint(sc) and 1 <= len(a.ids) - len(sb) - len(sc) < k:
                    hits += 1
            if tried >= budget:
                break
        out[source] = {"triples": tried, "hits": hits}
    return out


# --- the committed tables and the rebuild ------------------------------------------------------


def _adopt(rows: list[dict], computed: Iterable[Mapping], keys: Sequence[str]) -> list[dict]:
    """Give committed rows (read from CSV) the traced row sets of the same cells built anew.
    A row the raw source doesn't produce keeps no set and is counted as unmatched."""
    marks = {tuple(str(c[x]) for x in keys): trace.sets(c) for c in computed}
    for r in rows:
        key = tuple(r[x] for x in keys)
        if key in marks:
            r[trace.SET] = marks[key]
        else:
            r[UNMATCHED] = True
    return rows


def _committed(
    history_dir: pathlib.Path,
    tables_dir: pathlib.Path | None,
    flats_csv: list[dict] | None,
    flats: list[dict] | None,
    stats: list[dict] | None,
) -> dict[str, list[dict]]:
    """The committed BF aggregates and dashboard tables, with the rows behind each cell."""
    out = {}
    if flats_csv is not None:
        for name, build, keys in (
            ("bf_perflat_agg", bp.aggregate_cells, bp.AGG_FIELDS[:5]),
            ("bf_perflat_month_agg", bp.aggregate_month_cells, bp.MONTH_FIELDS[:4]),
        ):
            path = history_dir / f"{name}.csv"
            if path.exists():
                out[name] = _adopt(load.csv_rows(path), build(flats_csv), keys)
    if tables_dir is not None:
        sssb_keys = ("from", "to", "area", "type")
        bf_keys = ("from", "to", "type", "kommun", "rooms")
        path = tables_dir / "dashboard_sssb_ranges.csv"
        if stats is not None and path.exists():
            out[path.stem] = _adopt(
                load.csv_rows(path), dashboard_tables.sssb_ranges(stats), sssb_keys
            )
        path = tables_dir / "dashboard_bf_ranges.csv"
        if flats is not None and path.exists():
            out[path.stem] = _adopt(load.csv_rows(path), dashboard_tables.bf_ranges(flats), bf_keys)
    return out


def _sets(cs: Iterable[Cell], source: str) -> list[frozenset[tuple[str, int]]]:
    return [frozenset((source, i) for i in c.ids) for c in cs if c.source == source]


def _where(cs: Iterable[Cell]) -> set[tuple]:
    return {(c.table, c.row, c.cols) for c in cs}


def rebuild(
    *,
    history_dir: pathlib.Path,
    db: pathlib.Path,
    data_commit: str,
    out: pathlib.Path,
    sssb_stats: pathlib.Path | None = None,
    nastet: pathlib.Path | None = None,
    bf_perflat: pathlib.Path | None = None,
    figures: bool = True,
    confirm: bool = False,
    check_only: bool = False,
    committed: pathlib.Path | None = None,
    budget: int = THREE_WAY_BUDGET,
) -> Result:
    """Audit, and unless `check_only`, write every public table of the protected sources with
    the failing cells blanked: the report (`out`), the BF aggregates (`history_dir`) and the
    dashboard tables (`out`/tables), plus `out`/privacy_audit.json."""
    history_dir, out = pathlib.Path(history_dir), pathlib.Path(out)
    args = dict(history_dir=history_dir, db=db, data_commit=data_commit, sssb_stats=sssb_stats,
                nastet=nastet, bf_perflat=bf_perflat, confirm=confirm)  # fmt: skip
    with trace.recording():
        stats = trace.tag(load.sssb_stats(sssb_stats), "sssb-stats") if sssb_stats else None
        flats = trace.tag(load.bf_perflat(bf_perflat), "bf") if bf_perflat else None
        flats_csv = trace.tag(load.csv_rows(bf_perflat), "bf") if bf_perflat else None
        report: dict[str, list[dict]] = {}

        if check_only:
            build_report.build(out=out, figures=False, audit=report.update, **args)
            pool = report | _committed(history_dir, committed, flats_csv, flats, stats)
            found = failures(cells(pool))
            shown = _count(cells(pool))
            unmatched = {name: n for name, rows in pool.items()
                         if (n := sum(UNMATCHED in r for r in rows))}  # fmt: skip
            three = three_way(cells(pool), budget)
            return Result(True, found, set(), found, three, shown, unmatched)

        # pass 1: decide over the report and the BF aggregates together, biggest first
        with tempfile.TemporaryDirectory() as tmp:
            build_report.build(out=pathlib.Path(tmp), figures=False, audit=report.update, **args)
        aggs: dict[str, list[dict]] = {}
        if flats_csv is not None:
            aggs = {
                "bf_perflat_agg": bp.aggregate_cells(flats_csv),
                "bf_perflat_month_agg": bp.aggregate_month_cells(flats_csv),
            }
        pool = report | aggs
        audited = cells(pool)
        before = failures(audited)
        shown = _count(audited)
        blanked = choose(audited)
        blank(pool, blanked)
        for name, rows in aggs.items():
            newline = bp.AGG_NEWLINE if name == "bf_perflat_agg" else "\n"
            bp.write_cells(history_dir / f"{name}.csv", AGGREGATES[name], rows, newline)
        kept = cells(pool)

        # pass 2: the report again (its BF trend and season tables read the new aggregates),
        # the same cells blanked, and the dashboard guarded against every cell kept
        dash: dict[str, list[dict]] = {}
        final: dict[str, list[dict]] = {}

        def apply(tables: dict[str, list[dict]]) -> None:
            again = {c for c in choose(cells(tables) + cells(aggs)) if c.table not in aggs}
            if _where(again) != _where(c for c in blanked if c.table not in aggs):
                raise RuntimeError("the second pass would blank different cells")
            blank(tables, again)
            if stats is not None:
                dash["dashboard_sssb_ranges"] = dashboard_tables.sssb_ranges(
                    stats, _sets(kept, "sssb-stats")
                )
            if flats is not None:
                dash["dashboard_bf_ranges"] = dashboard_tables.bf_ranges(flats, _sets(kept, "bf"))
            final.update(tables)

        build_report.build(out=out, figures=figures, audit=apply, **args)
        tables_dir = out / "tables"
        for name, rows in dash.items():
            dashboard_tables.write(tables_dir / f"{name}.csv", DASHBOARD[name], rows)
        fv = history_dir / "fv_avg_points_2018_2025.csv"
        if fv.exists():
            dashboard_tables.write(
                tables_dir / "dashboard_fv_years.csv",
                dashboard_tables.FV_FIELDS,
                dashboard_tables.fv_years(fv),
            )
        final |= aggs | dash
        after = failures(cells(final))
        _manifest(out / "privacy_audit.json", final, audited + cells(dash), blanked)
        return Result(False, before, blanked, after, three_way(cells(final), budget), shown)


def _count(cs: Iterable[Cell]) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for c in cs:
        out[c.table] += 1
    return dict(sorted(out.items()))


def _manifest(
    path: pathlib.Path,
    tables: Mapping[str, Sequence[Mapping]],
    audited: list[Cell],
    blanked: set[Cell],
) -> None:
    """Which cells of which committed table were audited, and whether they show figures, so a
    test can check the committed files without the raw sources. Sizes and row numbers only."""
    info: dict[str, dict] = {
        name: {"rows": len(rows), "cells": []} for name, rows in tables.items() if name in FIGURES
    }
    for c in sorted(audited, key=lambda c: (c.table, c.row, c.cols, c.source)):
        t = info.setdefault(c.table, {"rows": len(tables[c.table]), "cells": []})
        t["cells"].append([c.row, list(c.cols), c.source, len(c.ids), c not in blanked])
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"k": K, "tables": dict(sorted(info.items()))}, ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8")


def render(result: Result, detail: int = 25) -> str:
    """The audit as text: table names, row numbers, column names, sizes. Never a value."""
    lines = [f"privacy audit · {'check only' if result.check_only else 'fix'}"]
    lines.append("k: " + ", ".join(f"{s}={k}" for s, k in sorted(K.items())))

    def section(title: str, found: list[Failure]) -> None:
        lines.append(f"{title}: {len(found)} failures")
        by_table: dict[str, list[Failure]] = defaultdict(list)
        for f in found:
            by_table[f.cell.table].append(f)
        for table, fs in sorted(by_table.items()):
            small = sum(f.reason == "small" for f in fs)
            lines.append(
                f"  {table}: {result.shown.get(table, 0)} figure cells, {small} too small, "
                f"{len(fs) - small} in a pair"
            )
            for f in fs[:detail]:
                c = f.cell
                where = f"{c.table} row {c.row} [{'|'.join(c.cols)}] n={len(c.ids)}"
                if f.other is None:
                    lines.append(f"    {where}: too small")
                else:
                    o = f.other
                    d = len(c.ids ^ o.ids)
                    lines.append(f"    {where}: {d} rows from {o.table} row {o.row} n={len(o.ids)}")
            if len(fs) > detail:
                lines.append(f"    and {len(fs) - detail} more")

    for table, n in sorted(result.unmatched.items()):
        lines.append(f"unmatched: {table} has {n} rows the raw source does not produce")
    section("before", result.before)
    if not result.check_only:
        lines.append(f"blanked: {len(result.blanked)} cells")
        for t, n in _count(result.blanked).items():
            lines.append(f"  {t}: {n} of {result.shown.get(t, 0)}")
        section("after", result.after)
    for source, t in result.three.items():
        lines.append(
            f"three-way {source}: {t['hits']} of {t['triples']} sampled triples leave 1 to k-1 rows"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", type=pathlib.Path, required=True, help="history-raw folder")
    ap.add_argument("--db", type=pathlib.Path, required=True, help="copy of history.sqlite")
    ap.add_argument("--data-commit", required=True)
    ap.add_argument("--out", type=pathlib.Path, default=build_report.OUT)
    ap.add_argument("--confirm", action="store_true", help="include session D's confirm tables")
    ap.add_argument("--check-only", action="store_true", help="audit what is committed now")
    args = ap.parse_args(argv)
    if (
        not args.check_only
        and not args.confirm
        and args.out.resolve() == build_report.OUT.resolve()
    ):
        ap.error("the committed tables include d_confirm*: rebuild them with --confirm")
    raw = args.raw
    result = rebuild(
        history_dir=build_report.HISTORY_DIR,
        db=args.db,
        data_commit=args.data_commit,
        out=args.out,
        sssb_stats=raw / "github" / "sssb-stats",
        nastet=raw / "github" / "nastet-data",
        bf_perflat=raw / "bf_perflat" / "bf_perflat.csv",
        confirm=args.confirm,
        check_only=args.check_only,
        committed=build_report.OUT / "tables",
    )
    sys.stdout.write(render(result))
    return 0 if not result.after else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
