"""history-analysis: pure aggregation functions (no files, no clock, no private input).

Definitions used by the report (docs/plans/history-analysis.md):
- winning days = the leader's queue days in the last observation of a listing period;
- a listing period ends when the listing leaves the feed or comes back with a new publication
  date (a relisting is a new period);
- a cell under MIN_CELL observations keeps only its n.
"""

import math
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

MIN_CELL = 5
STOCKHOLM = ZoneInfo("Europe/Stockholm")
DAYS_PER_YEAR = 365.2425  # Bostadsförmedlingen's own queue-years figures use this


def num(x: float, digits: int = 4) -> float | int:
    """Rounded once for output; a whole number stays an int, so tables read 125, not 125.0."""
    x = round(x, digits)
    return int(x) if x == int(x) else x


def quantile(values: Iterable[float], q: float) -> float:
    """Linear interpolation between the two nearest ranks (the common "type 7" quantile)."""
    xs = sorted(values)
    if not xs:
        raise ValueError("quantile of no values")
    pos = q * (len(xs) - 1)
    lo = math.floor(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def summarise(
    rows: Iterable[Mapping],
    by: Sequence[str],
    value: str,
    min_n: int = MIN_CELL,
    digits: int = 4,
) -> list[dict]:
    """Per group: n, median and quartiles of `value`; under `min_n` values only n is kept."""
    groups: dict[tuple, list[float]] = defaultdict(list)
    for r in rows:
        if r[value] is not None:
            groups[tuple(r[k] for k in by)].append(r[value])
    out = []
    for key in sorted(groups, key=lambda k: tuple(str(x) for x in k)):
        xs = groups[key]
        shown = len(xs) >= min_n
        out.append(
            {
                **dict(zip(by, key, strict=True)),
                "n": len(xs),
                "median": num(quantile(xs, 0.5), digits) if shown else None,
                "p25": num(quantile(xs, 0.25), digits) if shown else None,
                "p75": num(quantile(xs, 0.75), digits) if shown else None,
            }
        )
    return out


def listing_periods(periods: Iterable[Mapping], observations: Iterable[Mapping]) -> list[dict]:
    """One row per listing period with its final (winning) and first leader days.

    `periods` are the feed's presence periods (listing_id, first_seen, removed_at);
    `observations` hold one row per distinct state, so `final_seen_at` is when the final state
    was first seen, not the last look. A new `published` date inside a presence period starts a
    new listing period: the flat was relisted and no removal was recorded in between. Such a
    period is closed, but when it ended is unknown (`ended_at` None); it was before
    `ended_before`, the first sighting of the relisting.
    """
    by_listing: dict[str, list[Mapping]] = defaultdict(list)
    for o in observations:
        by_listing[o["listing_id"]].append(o)
    out = []
    for p in sorted(periods, key=lambda p: (p["listing_id"], p["first_seen"])):
        inside = sorted(
            (
                o
                for o in by_listing[p["listing_id"]]
                if o["seen_at"] >= p["first_seen"]
                and (p["removed_at"] is None or o["seen_at"] < p["removed_at"])
            ),
            key=lambda o: o["seen_at"],
        )
        runs: list[list[Mapping]] = []
        for o in inside:
            if runs and runs[-1][-1]["published"] == o["published"]:
                runs[-1].append(o)
            else:
                runs.append([o])
        for i, run in enumerate(runs):
            last = run[-1]
            relisted = i + 1 < len(runs)
            ended = None if relisted else p["removed_at"]
            led = [o for o in run if o["applicants"] > 0 and o["top_days"] is not None]
            out.append(
                {
                    "listing_id": p["listing_id"],
                    "published": last["published"],
                    "area": last["area"],
                    "type": last["type"],
                    "first_seen": run[0]["seen_at"],
                    "ended_at": ended,
                    "ended_before": runs[i + 1][0]["seen_at"] if relisted else ended,
                    "closed": relisted or ended is not None,
                    "final_days": last["top_days"] if last["applicants"] > 0 else None,
                    "final_applicants": last["applicants"],
                    "final_seen_at": last["seen_at"],
                    "first_days": led[0]["top_days"] if led else None,
                    "states": len(run),
                }
            )
    return out


def growth(first_days: int | None, final_days: int | None) -> int | None:
    """How much the leader's days grew from the first leader seen to the final one."""
    if first_days is None or final_days is None:
        return None
    return final_days - first_days


def _aware(ts: str | datetime) -> datetime:
    """A timestamp as an aware datetime; one without an offset is Stockholm time."""
    dt = datetime.fromisoformat(ts) if isinstance(ts, str) else ts
    return dt if dt.tzinfo else dt.replace(tzinfo=STOCKHOLM)


def hours_before(deadline: str | datetime, ts: str | datetime) -> float:
    """Hours from `ts` to the deadline (Stockholm time when it has no offset); negative = after."""
    # in UTC: two times in the same zone are subtracted as wall-clock time, wrong across DST
    return (_aware(deadline).astimezone(UTC) - _aware(ts).astimezone(UTC)).total_seconds() / 3600


def stockholm_month(ts: str | datetime) -> str:
    """The calendar month (YYYY-MM) in Stockholm that `ts` falls in."""
    return _aware(ts).astimezone(STOCKHOLM).strftime("%Y-%m")


def stockholm_date(ts: str | datetime) -> str:
    """The calendar day (YYYY-MM-DD) in Stockholm that `ts` falls on."""
    return _aware(ts).astimezone(STOCKHOLM).date().isoformat()


def _date(d: str | date) -> date:
    return date.fromisoformat(d[:10]) if isinstance(d, str) else d


def queue_years(start: str | date, at: str | date) -> float:
    """Queue time in years from a BF queue start to `at` (a deadline or a let date)."""
    return (_date(at) - _date(start)).days / DAYS_PER_YEAR


# SSSB has renamed its types several times since 2007 and the archive holds English pages too.
_ROOMS = re.compile(r"(\d)\s*(?:rum|rooms?)\b")
SSSB_GROUPS = {
    "Rum i korridor": "Studentrum",
    "Rum i kollektiv": "Studentrum",
    "1 rum i dubblettlägenhet": "Studentrum",
    "1 rum utan pentry": "Studentrum",
    "1 rum & pentry": "Studentetta",
    "1 rum & kök": "Studentetta",
}


def sssb_type(name: str) -> str:
    """Today's SSSB type name for any name used on the site between 2007 and 2026."""
    s = name.lower().strip()
    if "korridor" in s or "corridor" in s:
        return "Rum i korridor"
    if "kollektiv" in s or "collective" in s:
        return "Rum i kollektiv"
    if "dubblett" in s or "twin apartment" in s:
        return "1 rum i dubblettlägenhet"
    if s == "ett rum utan pentry" or "no kitchenette" in s:
        return "1 rum utan pentry"
    s = s.replace("ett rum", "1 rum")
    m = _ROOMS.search(s)
    if m and ("pentry" in s or "kitchenett" in s):
        return f"{m.group(1)} rum & pentry"
    if m and ("kök" in s or "kitchen" in s):
        return f"{m.group(1)} rum & kök"
    raise ValueError(f"unknown SSSB type: {name!r}")


def sssb_type_group(type_: str) -> str:
    """SSSB's three headline groups (its `typOvergripande`)."""
    return SSSB_GROUPS.get(type_, "Studentlägenhet")


# The area pages' six-letter codes (`omrade.kotid` captures) → the names the listing feed uses.
SSSB_AREAS = {
    "apeln": "Apeln",
    "domus": "Domus",
    "forum": "Forum",
    "freja": "Freja",
    "fyrtal": "Fyrtalet",
    "idun": "Idun",
    "jerum": "Jerum",
    "kungsh": "Kungshamra",
    "kurlan": "Kurland",
    "lappis": "Lappkärrsberget",
    "lucido": "Lucidor",
    "marieb": "Marieberg",
    "munin": "Munin",
    "nypone": "Nyponet",
    "pax": "Pax",
    "roslag": "Roslagstull",
    "söderm": "Södermalm",
    "vätan": "Vätan",
}


def sssb_area(code: str) -> str:
    return SSSB_AREAS.get(code.lower(), code)


def fixed_mix(
    cells: Iterable[Mapping],
    by: Sequence[str],
    year: str,
    value: str,
    weight: str,
    years: Sequence | None = None,
    digits: int = 4,
) -> list[dict]:
    """A yearly index that holds the mix of cells constant.

    Only cells with a value in every year count; each keeps one weight (its total `weight`
    over all years), so a year's index moves only when the cells' own values move, not when
    easier or harder cells are let more often. `n_all` is the year's total over every cell.
    `years` names the years that must all be there (default: every year found in `cells`).
    """
    cells = list(cells)
    years = sorted({c[year] for c in cells}) if years is None else list(years)
    cells = [c for c in cells if c[year] in years]
    values: dict[tuple, dict] = defaultdict(dict)
    weights: dict[tuple, dict] = defaultdict(dict)
    for c in cells:
        key = tuple(c[k] for k in by)
        weights[key][c[year]] = c[weight]
        if c[value] is not None:
            values[key][c[year]] = c[value]
    common = [k for k in values if len(values[k]) == len(years)]
    if not common:
        return []
    total = {k: sum(weights[k].values()) for k in common}
    out = []
    for y in years:
        out.append(
            {
                year: y,
                "index": num(
                    sum(values[k][y] * total[k] for k in common) / sum(total.values()), digits
                ),
                "cells": len(common),
                "n": sum(weights[k][y] for k in common),
                "n_all": sum(w.get(y, 0) for w in weights.values()),
            }
        )
    return out


def pair_window(
    ours: Sequence[Mapping], theirs: Sequence[Mapping], slack_hours: float
) -> list[tuple[Mapping, Mapping]]:
    """Pair each of ours with one of theirs sharing its `key` whose `at` lies between ours'
    `after` and `before` + `slack_hours`; one-to-one, the earliest such time first."""
    by_key: dict[str, list[tuple[datetime, int, Mapping]]] = defaultdict(list)
    for j, t in enumerate(theirs):
        by_key[t["key"]].append((_aware(t["at"]), j, t))
    used: set[int] = set()
    pairs = []
    for o in ours:
        lo, hi = _aware(o["after"]), _aware(o["before"]) + timedelta(hours=slack_hours)
        for at, j, t in sorted(by_key.get(o["key"], []), key=lambda c: c[:2]):
            if j not in used and lo <= at <= hi:
                used.add(j)
                pairs.append((o, t))
                break
    return pairs


def agreement(diffs: Sequence[float], min_n: int = MIN_CELL) -> dict:
    """How well two collectors' values agree, from the differences (ours − theirs)."""
    n = len(diffs)
    if n < min_n:
        empty = ("identical", "within_1", "within_7", "median_diff", "p10_diff", "p90_diff")
        return {"n": n, **dict.fromkeys(empty)}
    return {
        "n": n,
        "identical": sum(d == 0 for d in diffs),
        "within_1": sum(abs(d) <= 1 for d in diffs),
        "within_7": sum(abs(d) <= 7 for d in diffs),
        "median_diff": num(quantile(diffs, 0.5)),
        "p10_diff": num(quantile(diffs, 0.1)),
        "p90_diff": num(quantile(diffs, 0.9)),
    }
