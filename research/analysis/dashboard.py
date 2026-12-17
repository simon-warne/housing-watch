"""M8: the public history dashboard, one self-contained HTML page (docs/plans/history-dashboard.md).

Built from public inputs only: our own `history.sqlite` (the public `data` branch) and the
committed aggregate tables of the history analysis. It takes no personal value and reads no
process settings: a visitor types their own queue days, BF queue date or FV points into the page,
which keeps them in that browser (localStorage) and never sends them anywhere.

    uv run python -m research.analysis.dashboard --history data/history.sqlite \
        --tables docs/reports/history-analysis/tables --out site/index.html
"""

import argparse
import json
import pathlib
import sys
from datetime import UTC, datetime

from research.analysis import agg, load

HERE = pathlib.Path(__file__).parent
TEMPLATE = HERE / "dashboard.html"
JS = HERE / "dashboard.js"
REPORT = "docs/reports/history-analysis.md"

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


def _cell(n: int, median, p25, p75) -> dict:
    """n always; the quartiles only from MIN_CELL up, whatever the source table holds."""
    shown = n >= agg.MIN_CELL
    return {
        "n": n,
        "median": median if shown else None,
        "p25": p25 if shown else None,
        "p75": p75 if shown else None,
    }


def _stats_rows(path: pathlib.Path, key: str) -> list[dict]:
    """sssb-stats' last leader before the deadline (the report's headline measure)."""
    return [
        {"key": r[key], "type": r["type"], **_cell(int(r["n"]), *(_num(r[c]) for c in
                                                                   ("median", "p25", "p75")))}
        for r in load.csv_rows(path)
        if (r["source"], r["measure"]) == ("sssb-stats", "leader_before")
    ]  # fmt: skip


def _own_rows(closed: list[dict], key: str) -> list[dict]:
    return [
        {"key": r[key], "type": r["type"], **_cell(r["n"], r["median"], r["p25"], r["p75"])}
        for r in agg.summarise(closed, [key, "type"], "final_days")
    ]


def _own(history: pathlib.Path) -> tuple[list[dict], dict]:
    """Closed listing periods with their month, as the report's `sssb_level` counts them."""
    periods, observations = load.own_sssb(history)
    closed = [
        {**p, "month": agg.stockholm_month(p["ended_at"] or p["final_seen_at"])}
        for p in agg.listing_periods(periods, observations)
        if p["closed"]
    ]
    seen = [o["seen_at"] for o in observations]
    span = (
        {"from": agg.stockholm_date(min(seen)), "to": agg.stockholm_date(max(seen))}
        if seen
        else None
    )
    return closed, span


def _type_order(types: set[str]) -> list[str]:
    known = [t for t in SSSB_ORDER if t in types]
    return known + sorted(types - set(known))


def _bf(path: pathlib.Path) -> list[dict]:
    return [
        {"type": r["type"], "kommun": r["kommun"], "rooms": r["rooms"],
         **_cell(int(r["n"]), *(_num(r[c]) for c in ("median", "p25", "p75")))}
        for r in load.csv_rows(path)
    ]  # fmt: skip


def _fv(path: pathlib.Path) -> dict:
    rows = load.csv_rows(path)
    year = max(int(r["year"]) for r in rows)
    out = []
    for r in sorted(
        (r for r in rows if int(r["year"]) == year), key=lambda r: (r["area"], r["rooms"])
    ):
        n = int(r["contracts"])
        out.append({"area": r["area"], "rooms": r["rooms"], "contracts": n,
                    "avg": _num(r["avg_points"]) if n >= agg.MIN_CELL else None})  # fmt: skip
    return {"year": year, "rows": out}


def data(history: pathlib.Path, tables: pathlib.Path, built_at: datetime) -> dict:
    """Everything the page shows, as plain JSON-ready values."""
    closed, span = _own(history)
    area = {
        "stats": _stats_rows(tables / "sssb_level_area_type.csv", "area"),
        "own": _own_rows(closed, "area"),
    }
    month = {
        "stats": _stats_rows(tables / "sssb_level_month_type.csv", "month"),
        "own": _own_rows(closed, "month"),
    }
    types = {r["type"] for part in (area, month) for rows in part.values() for r in rows}
    return {
        "built": agg.stockholm_date(built_at),
        "sssb": {
            "types": _type_order(types),
            "stats_months": sorted({r["key"] for r in month["stats"]}),
            "own_range": span,
            "area": area,
            "month": month,
        },
        "bf": {"rows": _bf(tables / "bf_level_area.csv")},
        "fv": _fv(tables / "fv_level.csv"),
    }


def _json_for_script(value: dict) -> str:
    """JSON that cannot close or confuse its <script> block, whatever a name holds."""
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def render(payload: dict, repo_url: str | None = None) -> str:
    report = (
        f'<a href="{_escape(repo_url.rstrip("/"))}/blob/main/{REPORT}">the research report</a>'
        if repo_url
        else f"the research report (<code>{REPORT}</code> in the repository)"
    )
    page = TEMPLATE.read_text(encoding="utf-8")
    for name, value in (
        ("{{BUILT}}", _escape(payload["built"])),
        ("{{REPORT}}", report),
        ("{{DATA}}", _json_for_script(payload)),
        ("{{JS}}", JS.read_text(encoding="utf-8")),
    ):
        assert page.count(name) == 1, name
        page = page.replace(name, value)
    return page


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
