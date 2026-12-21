"""M8: the public history dashboard, one self-contained HTML page (docs/plans/history-dashboard.md).

Built from public inputs only: our own `history.sqlite` (the public `data` branch) and the
committed SSSB archives and aggregate tables of the history analysis. It takes no personal value and reads no
process settings: a visitor types their own queue days, BF queue date or FV points into the page,
which keeps them in that browser (localStorage) and never sends them anywhere.

    uv run python -m research.analysis.dashboard --history data/history.sqlite \
        --tables docs/reports/history-analysis/tables --out site/index.html
"""

import argparse
import base64
import hashlib
import json
import pathlib
import re
import sys
from collections import defaultdict
from datetime import UTC, datetime

from research.analysis import agg, load

HERE = pathlib.Path(__file__).parent
TEMPLATE = HERE / "dashboard.html"
JS = HERE / "dashboard.js"
REPORT = "docs/reports/history-analysis.md"

# SSSB months by source, never mixed within one range: the 2026 collector (sssb-stats, only its
# aggregates may be published, so ranges are computed on the Mac) up to November 2026; our own
# watch, which saw all of December (the collector stops on 10 December), from then on.
COLLECTOR_FIRST, COLLECTOR_LAST = "2026-06", "2026-11"
OWN_FIRST = "2026-12"
DEFAULT_MONTHS = 6

# SSSB types in the order the page offers them: the student routes first (report §4.5).
SSSB_ORDER = [
    "Rum i korridor",
    "1 rum & pentry",
    "1 rum & kök",
    "1 rum i dubblettlägenhet",
    "1 rum utan pentry",
    "Rum i kollektiv",
    "2 rum & pentry",
    "2 rum & kök",
    "3 rum & kök",
    "4 rum & kök",
]


def _num(s: str | None) -> float | int | None:
    return None if s in (None, "") else agg.num(float(s))


def _cell(n: int, median, p25, p75, p10=None, p90=None) -> dict:
    """n always; the quartiles only from MIN_CELL up, whatever the source table holds."""
    whiskers = agg.whiskers_allowed(n) and None not in (median, p25, p75, p10, p90)
    shown = n >= agg.MIN_CELL
    return {
        "n": n,
        "p10": p10 if whiskers else None,
        "p90": p90 if whiskers else None,
        "median": median if shown else None,
        "p25": p25 if shown else None,
        "p75": p75 if shown else None,
    }


def _published_cell(row: dict) -> dict:
    stats = (_num(row.get(c)) for c in ("median", "p25", "p75", "p10", "p90"))
    return _cell(int(row["n"]), *stats)


def month_span(first: str, last: str) -> list[str]:
    """Every calendar month (YYYY-MM) from `first` to `last`, both included."""
    y, m = int(first[:4]), int(first[5:])
    out = []
    while f"{y:04d}-{m:02d}" <= last:
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def range_cells(
    rows: list[dict],
    months: list[str],
    keys: tuple[str, ...] = ("area", "type"),
    value: str = "final_days",
    digits: int = 4,
) -> list[dict]:
    """Queue time and median rent per `keys` cell for every month range within `months`.

    `rows` carry month, the keys, `value` and rent (SSSB: closed listings with a winner; BF:
    lettings). The rent is shown only when every row of the cell has one.
    """
    out = []
    for i, first in enumerate(months):
        for last in months[i:]:
            part = [r for r in rows if first <= r["month"] <= last]
            if not part:
                continue
            rents = {
                tuple(c[k] for k in keys): c["median"]
                for c in agg.summarise(part, list(keys), "rent", digits=0)
            }
            missing = {tuple(r[k] for k in keys) for r in part if r.get("rent") is None}
            rents = {key: m for key, m in rents.items() if key not in missing}
            for c in agg.summarise(part, list(keys), value, digits=digits, whiskers=True):
                key = tuple(c[k] for k in keys)
                out.append({"from": first, "to": last, **c, "rent": rents.get(key)})
    return out


def default_range(collector: list[str], own: list[str]) -> dict | None:
    """The collector's whole period until our watch has DEFAULT_MONTHS months of its own."""
    if len(own) >= DEFAULT_MONTHS or (own and not collector):
        last = own[-DEFAULT_MONTHS:]
        return {"from": last[0], "to": last[-1]}
    if not collector:
        return None
    return {"from": collector[0], "to": collector[-1]}


def _own(history: pathlib.Path) -> tuple[list[dict], dict | None]:
    """Our closed listing periods with a winner, from OWN_FIRST on, with their month as the
    report's `sssb_level` counts it; and the span of all our observations."""
    periods, observations = load.own_sssb(history)
    rows = [
        {**p, "month": agg.stockholm_month(p["ended_at"] or p["final_seen_at"])}
        for p in agg.listing_periods(periods, observations)
        if p["closed"] and p["final_days"] is not None
    ]
    seen = [o["seen_at"] for o in observations]
    span = (
        {"from": agg.stockholm_date(min(seen)), "to": agg.stockholm_date(max(seen))}
        if seen
        else None
    )
    return [r for r in rows if r["month"] >= OWN_FIRST], span


def _strip(cell: dict) -> dict:
    return {k: v for k, v in cell.items() if k not in ("from", "to")}


def _sssb(history: pathlib.Path, tables: pathlib.Path) -> dict:
    own, span = _own(history)
    own_months = month_span(OWN_FIRST, max(r["month"] for r in own)) if own else []
    cells: dict[str, list[dict]] = defaultdict(list)
    firsts, lasts = [], []
    for r in load.csv_rows(tables / "dashboard_sssb_ranges.csv"):
        firsts.append(r["from"])
        lasts.append(r["to"])
        n = int(r["n"])
        rent = _num(r["rent"]) if n >= agg.MIN_CELL else None
        cells[f"{r['from']}..{r['to']}"].append(
            {"area": r["area"], "type": r["type"],
             **_published_cell(r), "rent": rent}
        )  # fmt: skip
    collector = month_span(min(firsts), max(lasts)) if firsts else []
    for c in range_cells(own, own_months):
        cells[f"{c['from']}..{c['to']}"].append(_strip(c))
    by_month = [
        {"month": r["month"], "type": r["type"],
         **_published_cell(r)}
        for r in load.csv_rows(tables / "sssb_level_month_type.csv")
        if (r["source"], r["measure"]) == ("sssb-stats", "leader_before")
        and r["month"] in collector
    ] + agg.summarise(own, ["month", "type"], "final_days", whiskers=True)  # fmt: skip
    types = {c["type"] for cs in cells.values() for c in cs} | {r["type"] for r in by_month}
    return {
        "types": _type_order(types),
        "areas": sorted({c["area"] for cs in cells.values() for c in cs}),
        "months": [{"month": m, "source": "collector"} for m in collector]
        + [{"month": m, "source": "own"} for m in own_months],
        "default": default_range(collector, own_months),
        "own_range": span,
        "cells": dict(sorted(cells.items())),
        "by_month": by_month,
    }


def _type_order(types: set[str]) -> list[str]:
    known = [t for t in SSSB_ORDER if t in types]
    return known + sorted(types - set(known))


BF_MIN = 10  # BF decision 2026-12-16: quartiles only from 10 flats
BF_COLS = ["type", "kommun", "rooms", "n", "median", "p25", "p75", "rent", "p10", "p90"]


def _bf(tables: pathlib.Path) -> dict:
    """BF lettings by range of let years: compact rows (the page holds thousands), only cells
    whose figures the offline guard kept, and never under BF_MIN lettings."""
    cells: dict[str, list[list]] = defaultdict(list)
    years: set[str] = set()
    for r in load.csv_rows(tables / "dashboard_bf_ranges.csv"):
        years |= {r["from"], r["to"]}
        n = int(r["n"])
        if n < BF_MIN or not r["median"]:
            continue
        stats = _published_cell(r)
        cells[f"{r['from']}..{r['to']}"].append(
            [r["type"], r["kommun"], r["rooms"], n,
             stats["median"], stats["p25"], stats["p75"], _num(r["rent"]),
             stats["p10"], stats["p90"]]
        )  # fmt: skip
    span = [str(y) for y in range(int(min(years)), int(max(years)) + 1)] if years else []
    return {
        "years": span,
        "default": {"from": span[-2:][0], "to": span[-1]} if span else None,
        "cols": BF_COLS,
        "cells": {k: sorted(v) for k, v in sorted(cells.items())},
        "kommuner": sorted({c[1] for cs in cells.values() for c in cs}),
    }


def _fv(tables: pathlib.Path) -> dict:
    """Förvaltaren's published yearly averages; the page combines years, weighted by contracts."""
    rows = sorted(
        [int(r["year"]), r["area"], r["rooms"], int(r["contracts"]), _num(r["avg_points"])]
        for r in load.csv_rows(tables / "dashboard_fv_years.csv")
    )
    years = sorted({r[0] for r in rows})
    return {
        "years": years,
        "default": {"from": years[-1], "to": years[-1]} if years else None,
        "rows": rows,
        "areas": sorted({r[1] for r in rows}),
    }


def older_leaders(listings: list[dict]) -> list[dict]:
    """The report groups by first sighting. A new subset must be safe against both
    its annual area/type and its annual type total. Other years and types are disjoint.
    """
    full_area = defaultdict(set)
    full_type = defaultdict(set)
    kept = defaultdict(set)
    rows = []
    cutoff = COLLECTOR_FIRST + "-01"
    for i, listing in enumerate(listings):
        row = agg.capture_row(listing)
        if row["days"] is None:
            continue
        key = row["year"], row["type"], row["area"]
        full_area[key].add(i)
        full_type[key[:2]].add(i)
        if all(listing[k] and listing[k] < cutoff for k in ("first_seen", "last_seen")):
            kept[key].add(i)
            rows.append(row)

    out = []
    for c in agg.summarise(rows, ["year", "type", "area"], "days"):
        key = c["year"], c["type"], c["area"]
        # Identical full-year cells already appear in the report.
        if kept[key] != full_area[key] and not all(
            agg.apart(kept[key], other, agg.MIN_CELL)
            for other in (full_area[key], full_type[key[:2]])
        ):
            c["median"] = None
        out.append({k: c[k] for k in ("year", "area", "type", "n", "median")})
    return out


def official_periods(rows: list[dict]) -> list[dict]:
    """Keep distinct rolling windows, withholding conflicting averages."""
    periods = defaultdict(set)
    for r in rows:
        key = (
            agg.sssb_area(r["area_code"]),
            agg.sssb_type(r["type"]),
            r["period_to"],
            r["period_from"],
        )
        periods[key].add(int(r["avg_days"]))
    return [
        dict(
            area=area,
            type=kind,
            start=start,
            end=end,
            avg=next(iter(values)) if len(values) == 1 else None,
        )
        for (area, kind, end, start), values in sorted(periods.items())
    ]


def data(history: pathlib.Path, tables: pathlib.Path, built_at: datetime) -> dict:
    """Everything the page shows, as plain JSON-ready values."""
    return {
        "built": agg.stockholm_date(built_at),
        "sssb": _sssb(history, tables),
        "older": {
            "leaders": older_leaders(load.csv_rows(HERE.parent / "history/sssb_listings.csv")),
            "official": official_periods(
                load.csv_rows(HERE.parent / "history/sssb_area_kotid.csv")
            ),
        },
        "bf": _bf(tables),
        "fv": _fv(tables),
    }


def _json_for_script(value: dict) -> str:
    """JSON that cannot close or confuse its <script> block, whatever a name holds."""
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _sha256(text: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() + "'"


def render(payload: dict, repo_url: str | None = None) -> str:
    """The page, in one pass over the template (no value is ever read as a placeholder).

    Its CSP (a content policy in a meta tag) allows only the page's own inline script and
    style, by hash: the browser itself refuses any request, image, frame or form.
    """
    template = TEMPLATE.read_text(encoding="utf-8")
    script = "\n" + JS.read_text(encoding="utf-8") + "\n"
    (style,) = re.findall(r"<style>(.*?)</style>", template, re.S)
    csp = "; ".join(
        [
            "default-src 'none'",
            f"script-src {_sha256(script)}",
            f"style-src {_sha256(style)}",
            "img-src 'none'",
            "connect-src 'none'",
            "frame-src 'none'",
            "object-src 'none'",
            "form-action 'none'",
            "base-uri 'none'",
        ]
    )
    report = (
        f'<a href="{_escape(repo_url.rstrip("/"))}/blob/main/{REPORT}">the research report</a>'
        if repo_url
        else f"the research report (<code>{REPORT}</code> in the repository)"
    )
    values = {
        "CSP": csp,
        "BUILT": _escape(payload["built"]),
        "REPORT": report,
        "DATA": _json_for_script(payload),
        "JS": script[1:-1],
    }
    found = re.findall(r"\{\{([A-Z]+)\}\}", template)
    assert sorted(found) == sorted(values), found
    return re.sub(r"\{\{([A-Z]+)\}\}", lambda m: values[m.group(1)], template)


def build(
    history: pathlib.Path, tables: pathlib.Path, built_at: datetime, repo_url: str | None = None
) -> str:
    return render(data(pathlib.Path(history), pathlib.Path(tables), built_at), repo_url)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--history", type=pathlib.Path, required=True)
    ap.add_argument("--tables", type=pathlib.Path, required=True)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--built", type=datetime.fromisoformat, help="default: now")
    ap.add_argument("--repo-url", help="link the report on GitHub, e.g. the Action's repo URL")
    args = ap.parse_args(argv)
    page = build(args.history, args.tables, args.built or datetime.now(UTC), args.repo_url)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(page, encoding="utf-8")
    print(f"wrote {args.out} ({len(page):,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
