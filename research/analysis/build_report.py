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
import calendar
import csv
import hashlib
import pathlib
import re
import sys
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence

from research.analysis import agg, dashboard, features, load, trace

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
BALANCED_HOURS = (48, 24, 6, 1)  # the panel: listings with a leader at each of these
WIN_THRESHOLDS = (90, 120, 180, 365, 730)  # queue days: "won with at most …"
FV_INCOMPLETE_YEARS = ("2024",)  # Förvaltaren's 2024 page lists only part of the contracts
WITHIN_HOURS = (72, 48, 24, 6, 1)  # SSSB listings are open 3–4 days: 72 h is about the start
RELIST_DAYS = 30  # a flat listed again within this many days of its deadline counts as relisted
BF_SEASON_TYPES = ("Hyresrätt", "Studentlägenhet", "Ungdom korttid", "Korttid", "Studentkorridor")
ROUTE_SSSB = ("Rum i korridor", "Rum i kollektiv", "1 rum & pentry", "1 rum & kök", "2 rum & kök")
ROUTE_BF = ("Studentkorridor", "Studentlägenhet", "Ungdom korttid", "Ungdom", "Korttid",
            "Hyresrätt")  # fmt: skip
_CAPTURE_DATE = re.compile(r"\d{8}")
STATS = ["n", "median", "p25", "p75"]
CI = ["ci_low", "ci_high"]  # 95% bootstrap interval of the median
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
        by_type += _with(agg.summarise(rows, ["type"], value, ci=True), **fixed)
        by_area += _with(agg.summarise(rows, ["area", "type"], value), **fixed)
        month_cells = agg.summarise(
            rows,
            ["month", "type"],
            value,
            ci=True,
            whiskers=(source, measure) == ("sssb-stats", "leader_before"),
        )
        for cell in month_cells:
            if (source, measure) != ("sssb-stats", "leader_before") or not (
                dashboard.COLLECTOR_FIRST <= cell["month"] <= dashboard.COLLECTOR_LAST
            ):
                cell.update(p10=None, p90=None)
        by_month += _with(month_cells, **fixed)
    return by_type, by_area, by_month


def _closed_led(stats: list[dict]) -> list[dict]:
    return [
        {**s, "month": s["deadline"][:7]}
        for s in stats
        if s["closed"] and s["final_days"] is not None
    ]


def sssb_win_share(stats: list[dict]) -> list[dict]:
    """Share of sssb-stats listings won with at most 90, 120 … days, over all months and each."""
    rows = _closed_led(stats)
    months = sorted({r["month"] for r in rows})
    first, last = (calendar.month_abbr[int(m[5:])] for m in (months[0], months[-1]))
    periods = [(f"{first}–{last}", rows)] + [
        (m, [r for r in rows if r["month"] == m]) for m in months
    ]
    out = []
    for period, part in periods:
        for type_, cell in _by_type(part):
            values = [r["final_days"] for r in cell]
            out.append({"period": period, "type": type_,
                        **agg.win_shares(values, WIN_THRESHOLDS)})  # fmt: skip
            trace.mark(out[-1], cell)
    return out


def sssb_month_fixed_area(stats: list[dict]) -> list[dict]:
    """Median leader days by deadline month with the area mix held constant (sssb-stats)."""
    rows = _closed_led(stats)
    out = []
    for type_ in sorted({r["type"] for r in rows}):
        cells = agg.summarise([r for r in rows if r["type"] == type_], ["month", "area"],
                              "final_days")  # fmt: skip
        out += _with(agg.fixed_mix(cells, ["area"], "month", "median", "n", digits=1), type=type_)
    return out


def sssb_status_month(stats: list[dict]) -> list[dict]:
    """SSSB's status line against the leader, by deadline month, for both sssb-stats measures."""
    out = []
    for measure, rows in (("leader_before", [s for s in stats if s["closed"]]),
                          ("leader_before_1h", _near(stats))):  # fmt: skip
        by_month: dict[str, list[str]] = defaultdict(list)
        members: dict[str, list[dict]] = defaultdict(list)
        for s in rows:
            o = agg.status_vs_leader(s["final_days"], s["status_days"], s["status_applicants"])
            if o:
                by_month[s["deadline"][:7]].append(o)
                members[s["deadline"][:7]].append(s)
        for month in sorted(by_month):
            part = by_month[month]
            shown = len(part) >= agg.MIN_CELL
            counts = {o: part.count(o) if shown else None for o in agg.STATUS_OUTCOMES}
            out.append({"measure": measure, "month": month, "n": len(part), **counts})
            trace.mark(out[-1], members[month])
    return out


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
    fixed = []
    # the last period is mostly 2026 (sssb-stats' own year), so also without it
    last_lo = CAPTURE_PERIODS[-1][0]
    without = (*CAPTURE_PERIODS[:-1], (last_lo, CAPTURE_PERIODS[-1][1] - 1))
    for periods in (CAPTURE_PERIODS, without):
        variant = f"{periods[0][0]}–{periods[-1][1]}"
        labels = {str(y): f"{lo}–{hi}" for lo, hi in periods for y in range(lo, hi + 1)}
        in_period = [{**r, "period": labels[r["year"]]} for r in rows if r["year"] in labels]
        for type_ in sorted({r["type"] for r in in_period}):
            cells = agg.summarise(
                [r for r in in_period if r["type"] == type_], ["period", "area"], "days"
            )
            index = agg.fixed_mix(cells, ["area"], "period", "median", "n", digits=1)
            fixed += _with(index, type=type_, variant=variant)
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


def fv_fixed_mix(points: list[dict]) -> list[dict]:
    """Förvaltaren's average points per rooms with the area mix held constant.

    Only areas with at least five contracts in every complete year count, each at its total
    contracts as weight; FV_INCOMPLETE_YEARS are left out.
    """
    rows = [r for r in _fv_points(points) if r["data_year"] not in FV_INCOMPLETE_YEARS]
    cells = [
        {
            "rooms": r["antal_rum"],
            "area": r["omrade"],
            "year": r["data_year"],
            "contracts": int(r["antal_kontrakt"]),
            "points": int(r["snittpoang"]) if int(r["antal_kontrakt"]) >= agg.MIN_CELL else None,
        }
        for r in rows
    ]
    years = sorted({c["year"] for c in cells})
    out = []
    for rooms in sorted({c["rooms"] for c in cells}):
        part = [c for c in cells if c["rooms"] == rooms]
        out += _with(
            agg.fixed_mix(part, ["area"], "year", "points", "contracts", years=years, digits=0),
            rooms=rooms,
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

    def add(other: str, lag: str, both: list[tuple[int | None, int | None]], members: list) -> None:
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
        trace.mark(table[-1], members)
        if lag == "all":
            for label, lo, hi in DIFF_BINS:
                hist.append({"other": other, "bin": label, "n": sum(lo <= d <= hi for d in diffs)})
                trace.mark(hist[-1], members)  # a histogram is one figure of all its rows

    last = [(o, t, agg.hours_before(t["deadline"], t["final_ts"])) for o, t in pairs]
    add(
        "sssb-stats last sample",
        "all",
        [(o["final_days"], t["final_days"]) for o, t, _ in last],
        [t for _, t, _ in last],
    )
    for label, lo, hi in LAGS:
        lag = [(o, t) for o, t, h in last if lo < h <= hi]
        add(
            "sssb-stats last sample",
            label,
            [(o["final_days"], t["final_days"]) for o, t in lag],
            [t for _, t in lag],
        )
    # "not booked" in the status line means nobody; a line never read says nothing
    status = [(o, t) for o, t in pairs if t["status_applicants"] is not None]
    add(
        "sssb-stats status after deadline",
        "all",
        [(o["final_days"], t["status_days"]) for o, t in status],
        [t for _, t in status],
    )
    removed = [(o, t) for o, t in pairs if o["ended_at"]]
    timing = [
        trace.mark(
            {
                "measure": "our removal detected after the deadline (h)",
                **_spread([-agg.hours_before(t["deadline"], o["ended_at"]) for o, t in removed]),
            },
            [t for _, t in removed],
        ),
        trace.mark(
            {
                "measure": "sssb-stats last sample before the deadline (h)",
                **_spread([h for _, _, h in last]),
            },
            [t for _, t, _ in last],
        ),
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
        paired = agg.pair_window(ours_n, theirs_n, PAIR_HOURS)
        add(
            "Nästet",
            "all",
            [(o["final_days"], n["final_days"]) for o, n in paired],
            [n for _, n in paired],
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


# --- session B: season ------------------------------------------------------------------------


def bf_season(cells: list[dict]) -> list[dict]:
    """BF lettings by calendar month: each month's share of a type's lettings, and its median
    queue years with year and area group held constant (cells = let year × area group that have
    a median in all twelve months, each at one weight). Full years from FIXED_MIX_FROM only."""
    last_full = max(int(c["let_year"]) for c in cells) - 1
    parsed = [
        {
            "month": int(c["let_month"]),
            "cell": (int(c["let_year"]), c["area_group"]),
            "type": c["type"],
            "n": int(c["n"]),
            "median": _float(c["median_years"]),
        }
        for c in cells
        if FIXED_MIX_FROM <= int(c["let_year"]) <= last_full
    ]
    out = []
    for type_ in BF_SEASON_TYPES:
        subset = [c for c in parsed if c["type"] == type_]
        if not subset:
            continue
        total = sum(c["n"] for c in subset)
        index = {
            r["month"]: r
            for r in agg.fixed_mix(subset, ["cell"], "month", "median", "n", range(1, 13), 2)
        }
        for month in range(1, 13):
            n = sum(c["n"] for c in subset if c["month"] == month)
            out.append(
                {
                    "type": type_,
                    "month": month,
                    "n": n,
                    "share": agg.num(n / total, 4),
                    "index": index[month]["index"] if index else None,
                    "cells": index[month]["cells"] if index else 0,
                    "years": f"{FIXED_MIX_FROM}–{last_full}",
                }
            )
    return out


def sssb_season_vacancies(rows: list[dict]) -> list[dict]:
    """SSSB's count of vacant flats and rooms by calendar month: per year the month's median
    against that year's median month (years with at least six months captured)."""
    by_month: dict[tuple[int, int], list[int]] = defaultdict(list)
    for r in rows:
        by_month[(int(r["capture_date"][:4]), int(r["capture_date"][5:7]))].append(int(r["vacant"]))
    years: dict[int, dict[int, float]] = defaultdict(dict)
    for (year, month), values in by_month.items():
        years[year][month] = agg.quantile(values, 0.5)
    ratios, levels = defaultdict(list), defaultdict(list)
    for months in years.values():
        if len(months) < 6:
            continue
        typical = agg.quantile(months.values(), 0.5)
        for month, v in months.items():
            ratios[month].append(v / typical)
            levels[month].append(v)
    return [
        {
            "month": m,
            "captures": sum(len(v) for (_, mm), v in by_month.items() if mm == m),
            "years": len(ratios[m]),
            "median_ratio": agg.num(agg.quantile(ratios[m], 0.5), 2) if ratios[m] else None,
            "median_vacant": agg.num(agg.quantile(levels[m], 0.5), 1) if levels[m] else None,
        }
        for m in range(1, 13)
    ]


# --- session B: within a listing ---------------------------------------------------------------


def _near(stats: list[dict]) -> list[dict]:
    """sssb-stats listings whose last sample was at most an hour before the deadline."""
    return [
        s for s in stats if s["closed"] and 0 <= agg.hours_before(s["deadline"], s["final_ts"]) <= 1
    ]


def _by_type(rows: list[dict]) -> list[tuple[str, list[dict]]]:
    types = sorted({r["type"] for r in rows})
    return [(t, [r for r in rows if r["type"] == t]) for t in types] + [("Alla", rows)]


def sssb_within(stats: list[dict], snapshots: dict) -> list[dict]:
    """How far the final leader lies above the first leader seen and the one 72 … 1 h before.

    Set "all" takes every listing with a leader at that time, so the rows hold different
    listings; set "balanced" only those with a leader at every BALANCED_HOURS time.
    """
    near = [s for s in _near(stats) if s["final_days"] is not None]
    gaps = agg.leader_gaps(
        [{**s, "samples": snapshots.get(s["key"], [])} for s in near], WITHIN_HOURS, first=True
    )
    led_at: dict[int, set] = defaultdict(set)
    for g in gaps:
        if g["leader"]:
            led_at[g["listing"]].add(g["hours_before"])
    panel = {i for i, hs in led_at.items() if set(BALANCED_HOURS) <= hs}
    sets = (
        ("all", gaps, near, ("first", *WITHIN_HOURS)),
        ("balanced", [g for g in gaps if g["listing"] in panel],
         [s for i, s in enumerate(near) if i in panel], ("first", *BALANCED_HOURS)),
    )  # fmt: skip
    out = []
    for name, set_gaps, listings, hours in sets:
        counts = {t: len(rs) for t, rs in _by_type(listings)}
        for type_, rows in _by_type(set_gaps):
            for h in hours:
                at = [g for g in rows if g["hours_before"] == h]
                led = [g for g in at if g["leader"]]
                (spread,) = agg.summarise(led, [], "gap") or [dict.fromkeys(STATS, None)]
                finals = [{"v": near[g["listing"]]["final_applicants"]} for g in led]
                out.append(
                    {
                        "set": name,
                        "type": type_,
                        "hours_before": h,
                        "listings": counts[type_],
                        "n": len(led),
                        "no_leader": len(at) - len(led),
                        "median_gap": spread["median"],
                        "p25_gap": spread["p25"],
                        "p75_gap": spread["p75"],
                        **{
                            key: sum(g["outcome"] == outcome for g in led)
                            if len(led) >= agg.MIN_CELL
                            else None
                            for key, outcome in (
                                ("same_leader", "same leader"),
                                ("overtaken", "overtaken"),
                                ("fell", "fell"),
                            )
                        },
                        "median_applicants": _median([g["applicants"] for g in led]),
                        "median_final_applicants": _median([f["v"] for f in finals]),
                    }
                )
                trace.mark(out[-1], [near[g["listing"]] for g in led])
    return out


def sssb_growth_own(own: list[dict]) -> list[dict]:
    """Our own data: leader's days at the first sighting with a leader against the final days."""
    rows = []
    for p in own:
        g = agg.growth(p["first_days"], p["final_days"]) if p["closed"] else None
        if g is not None:
            aged = agg.nights_ahead(p["first_led_at"], p["final_seen_at"])
            rows.append({"type": p["type"], "growth": g, "overtaken": g > aged})
    out = []
    for type_, part in _by_type(rows):
        (row,) = agg.summarise(part, [], "growth")
        shown = len(part) >= agg.MIN_CELL
        overtaken = sum(r["overtaken"] for r in part) if shown else None
        out.append({"type": type_, **row, "overtaken": overtaken})
    return out


def sssb_relisting(stats: list[dict], own: list[dict]) -> list[dict]:
    """How often a flat comes back within RELIST_DAYS of its deadline, and at what level."""
    closed = [s for s in stats if s["closed"]]
    end = max(s["published"] for s in stats)
    rows = agg.relistings(closed, end, RELIST_DAYS)
    out = []
    for type_, part in _by_type(rows):
        back = [r for r in part if r["relisted"]]
        pairs = [
            r for r in back if r["final_days"] is not None and r["relist_final_days"] is not None
        ]
        change = [{"d": r["relist_final_days"] - r["final_days"]} for r in pairs]
        (spread,) = agg.summarise(change, [], "d") or [dict.fromkeys(STATS, None)]
        out.append(
            {
                "source": "sssb-stats",
                "type": type_,
                "listings": len(part),
                "relisted": len(back),
                "share": agg.num(len(back) / len(part), 3) if len(part) >= agg.MIN_CELL else None,
                "median_days_to_relist": _median([r["days_to_relist"] for r in back]),
                "pairs": len(pairs),
                "median_final_first": _median([r["final_days"] for r in pairs]),
                "median_final_relisted": _median([r["relist_final_days"] for r in pairs]),
                "median_change": spread["median"],
            }
        )
        trace.mark(out[-1], pairs, cols=RELIST_FIGURES)
    mine = [p for p in own if p["closed"]]
    again = [p for p in mine if p["ended_at"] is None]
    out.append(
        {
            "source": "own (relisted with no removal in between)",
            "type": "Alla",
            "listings": len(mine),
            "relisted": len(again),
            "share": agg.num(len(again) / len(mine), 3) if len(mine) >= agg.MIN_CELL else None,
            **dict.fromkeys(
                (
                    "median_days_to_relist",
                    "pairs",
                    "median_final_first",
                    "median_final_relisted",
                    "median_change",
                ),
            ),  # fmt: skip
        }
    )
    return out


RELIST_FIGURES = ("median_final_first", "median_final_relisted", "median_change")


def _median(values: list) -> float | int | None:
    values = [v for v in values if v is not None]
    return agg.num(agg.quantile(values, 0.5), 1) if len(values) >= agg.MIN_CELL else None


def sssb_status(stats: list[dict]) -> list[dict]:
    """SSSB's status line read after the deadline against the leader in the last hour."""
    rows = []
    for s in _near(stats):
        outcome = agg.status_vs_leader(s["final_days"], s["status_days"], s["status_applicants"])
        if outcome:
            rows.append(trace.carry({"type": s["type"], "outcome": outcome}, s))
    out = []
    for t, part in _by_type(rows):
        shown = len(part) >= agg.MIN_CELL
        counts = {o: sum(r["outcome"] == o for r in part) if shown else None
                  for o in agg.STATUS_OUTCOMES}  # fmt: skip
        out.append({"type": t, "n": len(part), **counts})
        trace.mark(out[-1], part)
    return out


def sssb_open_days(stats: list[dict]) -> list[dict]:
    """How long SSSB listings are open: deadline date − publication date, closed listings."""
    days: dict[int, int] = defaultdict(int)
    for s in stats:
        if s["closed"]:
            open_for = agg.calendar_days(s["published"] + "T12:00", s["deadline"])
            days[open_for] += 1
    return [{"days_open": d, "n": days[d]} for d in sorted(days)]


# --- session B: routes -------------------------------------------------------------------------


def routes(stats: list[dict] | None, flats: list[dict] | None, fv_points: list[dict]) -> list[dict]:
    """Every route a student has, in years of queueing at the median winner (FV: mean)."""
    out = []
    if stats is not None:
        closed = [s for s in stats if s["closed"] and s["final_days"] is not None]
        months = sorted({s["deadline"][:7] for s in closed})
        for type_ in ROUTE_SSSB:
            rows = [
                trace.carry({"y": s["final_days"] / agg.DAYS_PER_YEAR}, s)
                for s in closed
                if s["type"] == type_
            ]
            (r,) = agg.summarise(rows, [], "y", digits=2) or [dict.fromkeys(STATS, 0)]
            out.append(_route("SSSB", type_, "leader's days at the last sample ÷ 365.2425",
                              f"deadlines {months[0]} to {months[-1]}", r))  # fmt: skip
    if flats is not None:
        year = max(f["let_year"] for f in flats) - 1
        for type_ in ROUTE_BF:
            rows = [f for f in flats if f["let_year"] == year and f["type"] == type_]
            (r,) = agg.summarise(rows, [], "queue_years", digits=2) or [dict.fromkeys(STATS, 0)]
            out.append(_route("Bostadsförmedlingen", type_, "tenant's queue years at letting",
                              str(year), r))  # fmt: skip
    points = _fv_points(fv_points)
    year = max(r["data_year"] for r in points)
    latest = [r for r in points if r["data_year"] == year]
    for label, rows in (("1 rum", [r for r in latest if r["antal_rum"] == "1"]),
                        ("Alla storlekar", latest)):  # fmt: skip
        contracts = sum(int(r["antal_kontrakt"]) for r in rows)
        mean = sum(int(r["antal_kontrakt"]) * int(r["snittpoang"]) for r in rows) / contracts
        shown = contracts >= agg.MIN_CELL
        out.append(
            _route(
                "Förvaltaren",
                label,
                "mean points ÷ 365.2425 (1 point a day)",
                str(year),
                {
                    "n": contracts,
                    "median": agg.num(mean / agg.DAYS_PER_YEAR, 2) if shown else None,
                    "p25": None,
                    "p75": None,
                },
            )  # fmt: skip
        )
    return out


def _route(provider: str, route: str, measure: str, period: str, r: Mapping) -> dict:
    return trace.copy_marks(r, {
        "provider": provider,
        "route": route,
        "measure": measure,
        "period": period,
        "n": r["n"],
        "median_years": r["median"],
        "p25_years": r["p25"],
        "p75_years": r["p75"],
    })  # fmt: skip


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
    confirm: bool = False,
    audit: Callable[[dict[str, list[dict]]], None] | None = None,
) -> dict:
    """Every table and figure. `confirm` runs session D's single confirm step
    (docs/reports/history-analysis/d-hypotheses.md): only after that file's last change.
    `audit` sees every table before anything is written and may blank figures in place
    (research/analysis/privacy_audit.py)."""
    history_dir, out = pathlib.Path(history_dir), pathlib.Path(out)
    tables: dict[str, list[dict]] = {}
    fields_of: dict[str, Sequence[str]] = {}
    inputs = []
    meta: dict[str, str] = {}

    def table(name: str, fields: Sequence[str], rows: list[dict]) -> None:
        fields_of[name] = fields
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
    stats = trace.tag(load.sssb_stats(sssb_stats), "sssb-stats") if sssb_stats else None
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
    closings = trace.tag(load.nastet(nastet), "nastet") if nastet else None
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
    table("sssb_level_type", ["source", "measure", "type", *STATS, *CI], by_type)
    table("sssb_level_area_type", ["source", "measure", "area", "type", *STATS], by_area)
    table(
        "sssb_level_month_type",
        ["source", "measure", "month", "type", *STATS, *CI, "p10", "p90"],
        by_month,
    )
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
        ["variant", "type", "period", "index", "cells", "n", "n_all"],
        cap_fixed,
    )

    table(
        "sssb_season_vacancies",
        ["month", "captures", "years", "median_ratio", "median_vacant"],
        sssb_season_vacancies(history_csv("sssb_vacancies.csv")),
    )
    table(
        "bf_season_month",
        ["type", "month", "n", "share", "index", "cells", "years"],
        bf_season(history_csv("bf_perflat_month_agg.csv")),
    )
    table("sssb_growth_own", ["type", *STATS, "overtaken"], sssb_growth_own(own))
    table(
        "bf_trend_fixed_mix",
        ["type", "rooms", "year", "index", "cells", "n", "n_all"],
        bf_fixed_mix(history_csv("bf_perflat_agg.csv")),
    )
    flats = None
    if bf_perflat:
        flats = trace.tag(load.bf_perflat(bf_perflat), "bf")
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
    table(
        "fv_trend_fixed_mix",
        ["rooms", "year", "index", "cells", "n", "n_all"],
        fv_fixed_mix(fv_points),
    )
    table("fv_level", ["year", "area", "rooms", "contracts", "avg_points"], fv_level(fv_points))
    table("fv_own_applicants", ["rooms", *STATS], fv_own_applicants(load.own_fv(db)))

    table(
        "routes",
        ["provider", "route", "measure", "period", "n", "median_years", "p25_years", "p75_years"],
        routes(stats, flats, fv_points),
    )
    if stats is not None:
        snapshots = load.sssb_snapshots(sssb_stats)
        table(
            "sssb_within_listing",
            [
                "set",
                "type",
                "hours_before",
                "listings",
                "n",
                "no_leader",
                "median_gap",
                "p25_gap",
                "p75_gap",
                "same_leader",
                "overtaken",
                "fell",
                "median_applicants",
                "median_final_applicants",
            ],  # fmt: skip
            sssb_within(stats, snapshots),
        )
        table(
            "sssb_relisting",
            [
                "source",
                "type",
                "listings",
                "relisted",
                "share",
                "median_days_to_relist",
                "pairs",
                "median_final_first",
                "median_final_relisted",
                "median_change",
            ],  # fmt: skip
            sssb_relisting(stats, own),
        )
        table("sssb_open_days", ["days_open", "n"], sssb_open_days(stats))
        table("sssb_status_vs_leader", ["type", "n", *agg.STATUS_OUTCOMES], sssb_status(stats))
        table(
            "sssb_status_vs_leader_month",
            ["measure", "month", "n", *agg.STATUS_OUTCOMES],
            sssb_status_month(stats),
        )
        table(
            "sssb_win_share",
            ["period", "type", "n", "exactly_90", *(f"le_{t}" for t in WIN_THRESHOLDS)],
            sssb_win_share(stats),
        )
        table(
            "sssb_level_month_fixed_area",
            ["type", "month", "index", "cells", "n", "n_all"],
            sssb_month_fixed_area(stats),
        )
        prepared = features.prepare(stats)
        data_end = max(s["published"] for s in stats)  # as sssb_relisting
        for name, rows in features.explore_tables(prepared, data_end).items():
            table(name, features.TABLES[name], rows)
        if confirm:
            archive = features.archive_rows(load.csv_rows(history_dir / "sssb_listings.csv"))
            bf = features.bf_rows(flats) if flats else None
            for name, rows in features.confirm_tables(prepared, archive, bf).items():
                table(name, features.CONFIRM_TABLES[name], rows)
        v = validity(own, stats, closings)
        meta["validity"] = v["span"]
        table("validity_sssb", VALIDITY, v["table"])
        table("validity_diff_hist", ["other", "bin", "n"], v["hist"])
        table("validity_timing", ["measure", *STATS], v["timing"])

    if audit is not None:
        audit(tables)
    for name, rows in tables.items():
        write_table(out, name, fields_of[name], rows)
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
    ap.add_argument("--out", type=pathlib.Path, required=True, help="not the committed folder")
    ap.add_argument(
        "--confirm", action="store_true", help="session D's confirm step (reads the hold-out)"
    )
    args = ap.parse_args(argv)
    if args.out.resolve() == OUT.resolve():
        ap.error("the committed tables come from research.analysis.privacy_audit (blanks applied)")
    raw = args.raw
    done = build(
        history_dir=HISTORY_DIR,
        db=args.db,
        out=args.out,
        data_commit=args.data_commit,
        sssb_stats=raw / "github" / "sssb-stats" if raw else None,
        nastet=raw / "github" / "nastet-data" if raw else None,
        bf_perflat=raw / "bf_perflat" / "bf_perflat.csv" if raw else None,
        confirm=args.confirm,
    )
    print(f"{len(done['tables'])} tables, {len(done['figures'])} figures → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
