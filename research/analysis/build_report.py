"""history-analysis: build every table (CSV) and figure (SVG) of the report.

    uv run --group research python -m research.analysis.build_report \\
        --db <history.sqlite> --data-commit <sha> [--raw <history-raw dir>] [--out <dir>]

Inputs: the cleaned CSVs in `research/history/`, a copy of our public `history.sqlite` (the
`data` branch at `--data-commit`) and, when `--raw` is given, three sources kept outside git:
`github/sssb-stats`, `github/nastet-data` (both unlicensed) and `bf_perflat/bf_perflat.csv`.
Only aggregates leave this script; a cell under five observations keeps only its n.
Nothing private is read: no queue days, no stored secret, no network.
"""

import argparse
import csv
import hashlib
import pathlib
import re
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence

from research.analysis import agg, load

ROOT = pathlib.Path(__file__).resolve().parents[2]
HISTORY_DIR = ROOT / "research" / "history"
OUT = ROOT / "docs" / "reports" / "history-analysis"

PAIR_HOURS = 12  # Nästet notices a closing within hours of the last time we saw the listing
FIXED_MIX_FROM = 2010  # BF: cells must have a median in every year from here on
CAPTURE_PERIODS = ((2007, 2010), (2011, 2014), (2015, 2018), (2019, 2022), (2023, 2026))
LAGS = (("≤ 1 h", float("-inf"), 1), ("1–12 h", 1, 12), ("> 12 h", 12, float("inf")))
DIFF_BINS = (
    ("≤ −31", float("-inf"), -31),
    ("−30 … −8", -30, -8),
    ("−7 … −2", -7, -2),
    ("−1", -1, -1),
    ("0", 0, 0),
    ("+1", 1, 1),
    ("+2 … +7", 2, 7),
    ("+8 … +30", 8, 30),
    ("≥ +31", 31, float("inf")),
)
_CAPTURE_DATE = re.compile(r"\d{8}")
STATS = ["n", "median", "p25", "p75"]
AGREEMENT = ["n", "identical", "within_1", "within_7", "median_diff", "p10_diff", "p90_diff"]
VALIDITY = ["other", "lag", *AGREEMENT, "only_we_saw_a_leader", "only_they_saw_a_leader"]


def write_table(out: pathlib.Path, name: str, fields: Sequence[str], rows: Iterable[Mapping]):
    path = out / "tables" / f"{name}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: "" if r[k] is None else r[k] for k in fields})


def _sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def _git_head(root: pathlib.Path) -> str:
    """The checked-out commit of a clone, read from its files (no process is started)."""
    git = pathlib.Path(root) / ".git"
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return head
        ref = head[5:]
        if (git / ref).exists():
            return (git / ref).read_text(encoding="utf-8").strip()
        for line in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
            if line.endswith(" " + ref):
                return line.split()[0]
    except OSError:
        pass
    return ""


def _span(stamps: Iterable[str]) -> str:
    """First and last Stockholm date among timestamps, as "2026-11-26 to 2026-12-15"."""
    days = sorted(agg.stockholm_date(s) for s in stamps if s)
    return f"{days[0]} to {days[-1]}" if days else ""


def _int(s: str) -> int | None:
    return int(s) if s not in ("", None) else None


def _float(s: str) -> float | None:
    return float(s) if s not in ("", None) else None


def _with(rows: Iterable[Mapping], **fixed) -> list[dict]:
    return [{**fixed, **r} for r in rows]


# --- SSSB --------------------------------------------------------------------------------------


def sssb_level(own: list[dict], stats: list[dict] | None) -> tuple[list[dict], ...]:
    """Leader's days by type, by area × type and by month × type, per source and measure.

    The month is the deadline's (sssb-stats) or the one our last look before the removal fell
    in (own; a relisted period with no recorded removal counts by its last state's month).
    """
    own_closed = [
        {**p, "month": agg.stockholm_month(p["ended_at"] or p["final_seen_at"])}
        for p in own
        if p["closed"]
    ]
    sets = [("own", "leader_before", own_closed, "final_days")]
    if stats is not None:
        closed = [{**s, "month": s["deadline"][:7]} for s in stats if s["closed"]]
        near = [s for s in closed if 0 <= agg.hours_before(s["deadline"], s["final_ts"]) <= 1]
        sets += [
            ("sssb-stats", "leader_before", closed, "final_days"),
            ("sssb-stats", "leader_before_1h", near, "final_days"),
            ("sssb-stats", "status_after", closed, "status_days"),
        ]
    by_type, by_area, by_month = [], [], []
    for source, measure, rows, value in sets:
        fixed = {"source": source, "measure": measure}
        by_type += _with(agg.summarise(rows, ["type"], value), **fixed)
        by_area += _with(agg.summarise(rows, ["area", "type"], value), **fixed)
        by_month += _with(agg.summarise(rows, ["month", "type"], value), **fixed)
    return by_type, by_area, by_month


def sssb_trend_area_avg(kotid: list[dict]) -> list[dict]:
    """SSSB's own 12-month average winning days per area and type, by the year the period ends."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in kotid:
        key = (agg.sssb_area(r["area_code"]), agg.sssb_type(r["type"]), r["period_to"][:4])
        groups[key].append(r)
    return [
        {
            "area": area,
            "type": type_,
            "year": year,
            "captures": len(rows),
            "avg_days": round(sum(int(r["avg_days"]) for r in rows) / len(rows)),
            "min_days": min(int(r["min_days"]) for r in rows),
            "max_days": max(int(r["max_days"]) for r in rows),
        }
        for (area, type_, year), rows in sorted(groups.items())
    ]


def sssb_trend_capture(listings: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """Archived listings 2007–2026: the leader's days in the last capture of each listing.

    The capture was taken at an unknown time before the deadline, so the value is usually below
    the final one. By year × type (with the share first archived in June–August, since summer
    listings need fewer days), by year × area × type, and as a fixed-area index over periods of
    years: only areas with at least five listings in every period, at fixed weights.
    """
    rows = [
        {
            "year": r["first_seen"][:4],
            "summer": r["first_seen"][5:7] in ("06", "07", "08"),
            "area": r["area"],
            "type": agg.sssb_type(r["type"]),
            "days": _int(r["last_top_days"]),
        }
        for r in listings
    ]
    by_year = agg.summarise(rows, ["year", "type"], "days")
    for cell in by_year:
        led = [
            r["summer"]
            for r in rows
            if (r["year"], r["type"]) == (cell["year"], cell["type"]) and r["days"] is not None
        ]
        shown = cell["median"] is not None
        cell["summer_share"] = agg.num(sum(led) / len(led), 2) if shown else None
    labels = {str(y): f"{lo}–{hi}" for lo, hi in CAPTURE_PERIODS for y in range(lo, hi + 1)}
    in_period = [{**r, "period": labels[r["year"]]} for r in rows if r["year"] in labels]
    fixed = []
    for type_ in sorted({r["type"] for r in in_period}):
        cells = agg.summarise(
            [r for r in in_period if r["type"] == type_], ["period", "area"], "days"
        )
        index = agg.fixed_mix(cells, ["area"], "period", "median", "n", digits=1)
        fixed += _with(index, type=type_)
    return by_year, agg.summarise(rows, ["year", "area", "type"], "days"), fixed


# --- BF ----------------------------------------------------------------------------------------


def bf_fixed_mix(cells: list[dict]) -> list[dict]:
    """BF queue years with the mix of areas and sizes held constant, per type."""
    parsed = [
        {
            "year": int(c["let_year"]),
            "type": c["type"],
            "rooms": c["rooms"],
            "cell": (c["kommun"], c["stadsdel"], c["rooms"]),
            "n": int(c["n"]),
            "median": _float(c["median_years"]),
        }
        for c in cells
        if int(c["let_year"]) >= FIXED_MIX_FROM
    ]
    years = range(FIXED_MIX_FROM, max(c["year"] for c in parsed) + 1)
    out = []
    for type_ in sorted({c["type"] for c in parsed}):
        for rooms in ("all", "1"):
            subset = [
                c for c in parsed if c["type"] == type_ and (rooms == "all" or c["rooms"] == "1")
            ]
            index = agg.fixed_mix(subset, ["cell"], "year", "median", "n", years, digits=2)
            out += _with(index, type=type_, rooms=rooms)
    return out


def bf_own_level(listings: list[dict]) -> list[dict]:
    """Our own closed BF listings: the longest-queued applicant's years at the deadline."""
    rows = [
        {"type": r["type"], "years": agg.queue_years(min(r["top_dates"]), r["deadline"])}
        for r in listings
        if r["removed_at"] and r["top_dates"]
    ]
    return agg.summarise(rows, ["type"], "years", digits=2)


# --- FV ----------------------------------------------------------------------------------------


def _fv_points(points: list[dict]) -> list[dict]:
    """One row per year, area and rooms: a page captured twice gives the same row twice."""
    latest: dict[tuple, dict] = {}
    for r in sorted(points, key=lambda r: _CAPTURE_DATE.search(r["source_file"]).group()):
        latest[(r["data_year"], r["omrade"], r["antal_rum"])] = r
    return [latest[k] for k in sorted(latest)]


def fv_trend(points: list[dict]) -> list[dict]:
    """Förvaltaren's average points per year and rooms, weighted by contracts over its areas."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in _fv_points(points):
        groups[(r["data_year"], r["antal_rum"])].append(r)
    out = []
    for (year, rooms), rows in sorted(groups.items()):
        contracts = sum(int(r["antal_kontrakt"]) for r in rows)
        total = sum(int(r["antal_kontrakt"]) * int(r["snittpoang"]) for r in rows)
        out.append(
            {
                "year": year,
                "rooms": rooms,
                "contracts": contracts,
                "avg_points": round(total / contracts) if contracts >= agg.MIN_CELL else None,
                "areas": len(rows),
            }
        )
    return out


def fv_level(points: list[dict]) -> list[dict]:
    """Förvaltaren's latest year by area and rooms (its own averages; under five contracts: n)."""
    rows = _fv_points(points)
    year = max(r["data_year"] for r in rows)
    return [
        {
            "year": year,
            "area": r["omrade"],
            "rooms": r["antal_rum"],
            "contracts": int(r["antal_kontrakt"]),
            "avg_points": int(r["snittpoang"])
            if int(r["antal_kontrakt"]) >= agg.MIN_CELL
            else None,
        }
        for r in rows
        if r["data_year"] == year
    ]


def fv_own_applicants(listings: list[dict]) -> list[dict]:
    """Our own closed Förvaltaren listings: applicants in the last state we saw, by rooms."""
    return agg.summarise([r for r in listings if r["removed_at"]], ["rooms"], "applicants")


# --- validity ----------------------------------------------------------------------------------


def validity(own: list[dict], stats: list[dict], nastet: list[dict] | None) -> dict:
    """Our final leader days against the two other collectors', listing by listing.

    sssb-stats is joined on objektNr + publication date, which names one listing period in both.
    Nästet has no publication date: its closing must fall between our last state and the end of
    our period (plus PAIR_HOURS, since it polls hourly and we every half hour).
    """
    ours = [p for p in own if p["closed"]]
    theirs = {(s["objekt_nr"], s["published"]): s for s in stats if s["closed"]}
    by_listing = {(p["listing_id"], p["published"]): p for p in ours}  # the last such period
    pairs = [(p, theirs[key]) for key, p in by_listing.items() if key in theirs]
    table, hist = [], []

    def add(other: str, lag: str, both: list[tuple[int | None, int | None]]) -> None:
        diffs = [a - b for a, b in both if a is not None and b is not None]
        table.append(
            {
                "other": other,
                "lag": lag,
                **agg.agreement(diffs),
                "only_we_saw_a_leader": sum(a is not None and b is None for a, b in both),
                "only_they_saw_a_leader": sum(a is None and b is not None for a, b in both),
            }
        )
        if lag == "all":
            for label, lo, hi in DIFF_BINS:
                hist.append({"other": other, "bin": label, "n": sum(lo <= d <= hi for d in diffs)})

    last = [(o, t, agg.hours_before(t["deadline"], t["final_ts"])) for o, t in pairs]
    add("sssb-stats last sample", "all", [(o["final_days"], t["final_days"]) for o, t, _ in last])
    for label, lo, hi in LAGS:
        add(
            "sssb-stats last sample",
            label,
            [(o["final_days"], t["final_days"]) for o, t, h in last if lo < h <= hi],
        )
    # "not booked" in the status line means nobody; a line never read says nothing
    status = [(o, t) for o, t in pairs if t["status_applicants"] is not None]
    add(
        "sssb-stats status after deadline",
        "all",
        [(o["final_days"], t["status_days"]) for o, t in status],
    )
    timing = [
        {
            "measure": "our removal detected after the deadline (h)",
            **_spread(
                [-agg.hours_before(t["deadline"], o["ended_at"]) for o, t in pairs if o["ended_at"]]
            ),
        },
        {
            "measure": "sssb-stats last sample before the deadline (h)",
            **_spread([h for _, _, h in last]),
        },
    ]
    if nastet is not None:
        ours_n = [
            {
                **o,
                "key": load.nastet_unit(o["area"], o["address"]),
                "after": o["final_seen_at"],
                "before": o["ended_before"],
            }
            for o in ours
        ]
        theirs_n = [{**n, "key": n["unit"], "at": n["closed_at"]} for n in nastet]
        add(
            "Nästet",
            "all",
            [
                (o["final_days"], n["final_days"])
                for o, n in agg.pair_window(ours_n, theirs_n, PAIR_HOURS)
            ],
        )
    return {
        "table": table,
        "hist": hist,
        "timing": timing,
        "span": _span(t["deadline"] for _, t in pairs),
    }


def _spread(values: list[float]) -> dict:
    (row,) = agg.summarise([{"v": v} for v in values], [], "v") or [dict.fromkeys(STATS)]
    return {**row, "n": len(values)}


# --- the build ---------------------------------------------------------------------------------


def build(
    *,
    history_dir: pathlib.Path,
    db: pathlib.Path,
    out: pathlib.Path,
    data_commit: str,
    sssb_stats: pathlib.Path | None = None,
    nastet: pathlib.Path | None = None,
    bf_perflat: pathlib.Path | None = None,
    figures: bool = True,
) -> dict:
    history_dir, out = pathlib.Path(history_dir), pathlib.Path(out)
    tables: dict[str, list[dict]] = {}
    inputs = []
    meta: dict[str, str] = {}

    def table(name: str, fields: Sequence[str], rows: list[dict]) -> None:
        write_table(out, name, fields, rows)
        tables[name] = rows

    def history_csv(name: str) -> list[dict]:
        rows = load.csv_rows(history_dir / name)
        inputs.append(
            {
                "source": f"research/history/{name}",
                "version": "this commit",
                "range": "",
                "rows": len(rows),
                "sha256": _sha256(history_dir / name),
            }
        )
        return rows

    periods, observations = load.own_sssb(db)
    address = {o["listing_id"]: o["address"] for o in observations}
    own = [
        {**p, "address": address[p["listing_id"]]}
        for p in agg.listing_periods(periods, observations)
    ]
    meta["own"] = _span(o["seen_at"] for o in observations)
    inputs.append(
        {
            "source": "own history.sqlite",
            "version": f"data commit {data_commit}",
            "range": meta["own"],
            "rows": len(observations),
            "sha256": _sha256(db),
        }
    )
    stats = load.sssb_stats(sssb_stats) if sssb_stats else None
    if stats is not None:
        meta["sssb-stats"] = _span([s["deadline"] for s in stats if s["closed"]])
        inputs.append(
            {
                "source": "Svadola/sssb-stats (unlicensed, not redistributed)",
                "version": f"commit {_git_head(sssb_stats)[:7]}",
                "range": meta["sssb-stats"],
                "rows": len(stats),
                "sha256": "",
            }
        )
    closings = load.nastet(nastet) if nastet else None
    if closings is not None:
        inputs.append(
            {
                "source": "ivarhak/Nastet-Stockholm-Student-Housing-Finder, data branch "
                "(unlicensed, not redistributed)",
                "version": f"commit {_git_head(nastet)[:7]}",
                "range": _span([c["closed_at"] for c in closings]),
                "rows": len(closings),
                "sha256": "",
            }
        )

    by_type, by_area, by_month = sssb_level(own, stats)
    table("sssb_level_type", ["source", "measure", "type", *STATS], by_type)
    table("sssb_level_area_type", ["source", "measure", "area", "type", *STATS], by_area)
    table("sssb_level_month_type", ["source", "measure", "month", "type", *STATS], by_month)
    table(
        "sssb_trend_area_avg",
        ["area", "type", "year", "captures", "avg_days", "min_days", "max_days"],
        sssb_trend_area_avg(history_csv("sssb_area_kotid.csv")),
    )
    cap, cap_area, cap_fixed = sssb_trend_capture(history_csv("sssb_listings.csv"))
    table("sssb_trend_capture", ["year", "type", *STATS, "summer_share"], cap)
    table("sssb_trend_capture_area", ["year", "area", "type", *STATS], cap_area)
    table(
        "sssb_trend_capture_fixed_mix",
        ["type", "period", "index", "cells", "n", "n_all"],
        cap_fixed,
    )

    table(
        "bf_trend_fixed_mix",
        ["type", "rooms", "year", "index", "cells", "n", "n_all"],
        bf_fixed_mix(history_csv("bf_perflat_agg.csv")),
    )
    if bf_perflat:
        flats = load.bf_perflat(bf_perflat)
        inputs.append(
            {
                "source": "BF per-flat lettings (outside git: addresses with queue dates)",
                "version": "pull of 13–14 Dec 2026",
                "range": _span([f["let_date"] for f in flats]),
                "rows": len(flats),
                "sha256": "",
            }
        )
        table(
            "bf_trend_year_type",
            ["let_year", "type", *STATS],
            agg.summarise(flats, ["let_year", "type"], "queue_years", digits=2),
        )
        last_year = max(f["let_year"] for f in flats)
        meta["bf_level"] = f"{last_year - 1}–{last_year}"
        recent = [f for f in flats if f["let_year"] >= last_year - 1]
        table(
            "bf_level",
            ["type", "rooms", *STATS],
            agg.summarise(recent, ["type", "rooms"], "queue_years", digits=2),
        )
        table(
            "bf_level_area",
            ["type", "kommun", "rooms", *STATS],
            agg.summarise(recent, ["type", "kommun", "rooms"], "queue_years", digits=2),
        )
    table("bf_level_own", ["type", *STATS], bf_own_level(load.own_bf(db)))

    fv_points = history_csv("fv_avg_points_2018_2025.csv")
    table("fv_trend", ["year", "rooms", "contracts", "avg_points", "areas"], fv_trend(fv_points))
    table("fv_level", ["year", "area", "rooms", "contracts", "avg_points"], fv_level(fv_points))
    table("fv_own_applicants", ["rooms", *STATS], fv_own_applicants(load.own_fv(db)))

    if stats is not None:
        v = validity(own, stats, closings)
        meta["validity"] = v["span"]
        table("validity_sssb", VALIDITY, v["table"])
        table("validity_diff_hist", ["other", "bin", "n"], v["hist"])
        table("validity_timing", ["measure", *STATS], v["timing"])

    out.mkdir(parents=True, exist_ok=True)
    with open(out / "inputs.csv", "w", encoding="utf-8", newline="") as f:
        fields = ["source", "version", "range", "rows", "sha256"]
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        w.writerows(inputs)

    drawn = []
    if figures:
        from research.analysis import figures as fig

        drawn = fig.draw_all(tables, out / "figures", meta)
    return {"tables": sorted(tables), "figures": drawn}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", type=pathlib.Path, required=True, help="copy of history.sqlite")
    ap.add_argument("--data-commit", required=True, help="the data-branch commit it came from")
    ap.add_argument("--raw", type=pathlib.Path, help="history-raw folder (outside git)")
    ap.add_argument("--out", type=pathlib.Path, default=OUT)
    args = ap.parse_args(argv)
    raw = args.raw
    done = build(
        history_dir=HISTORY_DIR,
        db=args.db,
        out=args.out,
        data_commit=args.data_commit,
        sssb_stats=raw / "github" / "sssb-stats" if raw else None,
        nastet=raw / "github" / "nastet-data" if raw else None,
        bf_perflat=raw / "bf_perflat" / "bf_perflat.csv" if raw else None,
    )
    print(f"{len(done['tables'])} tables, {len(done['figures'])} figures → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
