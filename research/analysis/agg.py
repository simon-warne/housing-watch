"""history-analysis: pure aggregation functions (no files, no clock, no private input).

Definitions used by the report (docs/plans/history-analysis.md):
- winning days = the leader's queue days in the last observation of a listing period;
- a listing period ends when the listing leaves the feed or comes back with a new publication
  date (a relisting is a new period);
- a cell under MIN_CELL observations keeps only its n.
"""

import math
import random
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from research.analysis import trace

MIN_CELL = 5
NIGHT_ENDS = time(3)  # SSSB adds the day's queue day between about 00:00 and 03:00
CI_REPS = 1000  # bootstrap resamples for a median's interval
CI_SEED = 20261216  # fixed: the same input gives the same bytes on every build
STOCKHOLM = ZoneInfo("Europe/Stockholm")
DAYS_PER_YEAR = 365.2425  # Bostadsförmedlingen's own queue-years figures use this


def num(x: float, digits: int = 4) -> float | int:
    """Rounded once for output; a whole number stays an int, so tables read 125, not 125.0."""
    x = round(x, digits)
    return int(x) if x == int(x) else x


def whiskers_allowed(n: int) -> bool:
    """At least 30 lettings; both type-7 deciles must interpolate between ranks."""
    return n >= 30 and (n - 1) % 10 != 0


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
    ci: bool = False,
    whiskers: bool = False,
) -> list[dict]:
    """Per group: n, median and quartiles of `value`; under `min_n` values only n is kept.

    With `ci`, also a 95% bootstrap interval of the median (`ci_low`, `ci_high`).
    """
    groups: dict[tuple, list[float]] = defaultdict(list)
    members: dict[tuple, list[Mapping]] = defaultdict(list)
    for r in rows:
        if r[value] is not None:
            groups[tuple(r[k] for k in by)].append(r[value])
            if trace.on():
                members[tuple(r[k] for k in by)].append(r)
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
        if whiskers:
            allowed = shown and whiskers_allowed(len(xs))
            out[-1].update(
                p10=num(quantile(xs, 0.1), digits) if allowed else None,
                p90=num(quantile(xs, 0.9), digits) if allowed else None,
            )
        if ci:
            low, high = median_ci(xs) if shown else (None, None)
            out[-1].update(
                ci_low=None if low is None else num(low, digits),
                ci_high=None if high is None else num(high, digits),
            )
        trace.mark(out[-1], members[key])
    return out


def apart(a: set, b: set, k: int) -> bool:
    """Two published sets that differ by 0 or at least `k` rows: comparing their figures gives
    no row away. 1 to k-1 rows apart, they do (n=5 inside n=6: x₆ = 2·median₆ − x₃)."""
    if abs(len(a) - len(b)) >= k:
        return True
    d = len(a) + len(b) - 2 * len(a & b)
    return d == 0 or d >= k


def median_ci(values: Sequence[float], level: float = 0.95) -> tuple[float, float]:
    """Percentile bootstrap interval of the median, resampling the values (seeded, so stable).

    It treats every value as independent; rooms in one corridor are not quite, so the interval
    is if anything too narrow.
    """
    xs = list(values)
    rng = random.Random(CI_SEED)
    medians = [quantile(rng.choices(xs, k=len(xs)), 0.5) for _ in range(CI_REPS)]
    tail = (1 - level) / 2
    return quantile(medians, tail), quantile(medians, 1 - tail)


def win_shares(values: Sequence[int], thresholds: Sequence[int], min_n: int = MIN_CELL) -> dict:
    """Share of listings won with exactly 90 and with at most each threshold of queue days."""
    xs = list(values)
    shown = len(xs) >= min_n

    def share(k: int) -> float | int | None:
        return num(k / len(xs)) if shown else None

    return {
        "n": len(xs),
        "exactly_90": share(sum(x == 90 for x in xs)),
        **{f"le_{t}": share(sum(x <= t for x in xs)) for t in thresholds},
    }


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
                    "rent": last.get("rent"),
                    "first_days": led[0]["top_days"] if led else None,
                    "first_led_at": led[0]["seen_at"] if led else None,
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


def capture_row(r: Mapping) -> dict:
    """Common grouping and usable leader for the archive report and dashboard."""
    return {
        "year": r["first_seen"][:4],
        "summer": r["first_seen"][5:7] in ("06", "07", "08"),
        "area": r["area"],
        "type": sssb_type(r["type"]),
        "days": int(r["last_top_days"]) if r["last_top_days"] not in ("", None) else None,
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
    behind: dict[tuple, list[Mapping]] = defaultdict(list)  # privacy audit: the cells' rows
    for c in cells:
        behind[c[year]].append(c)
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
        used = [c for c in behind[y] if tuple(c[k] for k in by) in total]
        trace.mark(out[-1], [r for c in used for r in _traced(c)])
    return out


def _traced(cell: Mapping) -> list[dict]:
    """Stand-in rows for a summarised cell's traced rows, so a mark can merge cells."""
    out = []
    for sets in trace.sets(cell).values():
        out += [{trace.RID: (s, i)} for s, ix in sets.items() for i in ix]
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


# --- session B: season, within a listing, relisting --------------------------------------------

# Stockholm's four inner-city district areas (stadsdelsområden Norrmalm, Östermalm, Kungsholmen,
# Södermalm) by the district names Bostadsförmedlingen uses.
INNER_CITY = frozenset(
    {
        "Norrmalm", "Vasastaden", "Skeppsholmen",
        "Östermalm", "Djurgården", "Ladugårdsgärdet", "Norra Djurgården", "Hjorthagen",
        "Kungsholmen", "Kristineberg", "Marieberg", "Stadshagen", "Fredhäll",
        "Lilla Essingen", "Stora Essingen",
        "Södermalm", "Gamla Stan", "Långholmen", "Reimersholme", "Södra Hammarbyhamnen",
    }
)  # fmt: skip


def bf_area_group(kommun: str, stadsdel: str) -> str:
    if kommun != "Stockholm":
        return "Övriga kommuner"
    return "Stockholm innerstad" if stadsdel in INNER_CITY else "Stockholm ytterstad"


def calendar_days(ts: str | datetime, later: str | datetime) -> int:
    """Stockholm calendar days from `ts` to `later`: how many nights a queue gained a day."""
    return (_date(stockholm_date(later)) - _date(stockholm_date(ts))).days


def nights_ahead(ts: str | datetime, later: str | datetime) -> int:
    """Nights between `ts` and `later` on which SSSB could still add a queue day.

    A night counts if its window (00:00 to NIGHT_ENDS, Stockholm) ends after `ts` and starts
    before `later`: a sample taken at 01:00 may not have that night's day yet. The most days a
    leader can gain by ageing alone, so a larger gap is surely a new leader.
    """
    start = _aware(ts).astimezone(STOCKHOLM)
    end = _aware(later).astimezone(STOCKHOLM)
    nights, day = 0, start.date()
    while datetime.combine(day, time(0), STOCKHOLM) < end:
        if datetime.combine(day, NIGHT_ENDS, STOCKHOLM) > start:
            nights += 1
        day += timedelta(days=1)
    return nights


def leader_gaps(
    listings: Iterable[Mapping], hours: Sequence[float], first: bool = False
) -> list[dict]:
    """How far the final leader's days lie above the leader seen `h` hours before the deadline.

    Each listing has `deadline`, `final_days` and `samples` (ts, days, applicants). For every h
    the last sample at or before the cutoff counts; with none the listing was not listed yet
    (no row). With `first`, also the first sample that shows a leader (`hours_before` "first").
    A leader who only grew older gains at most one day a night, so a gap above the nights left
    (`nights_ahead`) means someone with more days applied later ("overtaken", a lower bound);
    below zero, the leader seen then had left ("fell"). `applicants` is the count seen then.
    """
    out = []
    for i, listing in enumerate(listings):
        deadline = _aware(listing["deadline"])
        samples = sorted(
            ((_aware(ts), d, n) for ts, d, n in listing["samples"]), key=lambda s: s[0]
        )
        picks: list[tuple[float | str, tuple]] = []
        for h in hours:
            before = [s for s in samples if s[0] <= deadline - timedelta(hours=h)]
            if before:
                picks.append((h, before[-1]))
        if first:
            led = [s for s in samples if s[0] <= deadline and s[2] and s[1] is not None]
            if led:
                picks.append(("first", led[0]))
        for h, (ts, days, applicants) in picks:
            row = {"listing": i, "type": listing["type"], "hours_before": h, "leader": False,
                   "gap": None, "outcome": None, "applicants": applicants}  # fmt: skip
            if applicants and days is not None:
                gap = listing["final_days"] - days
                aged = nights_ahead(ts, deadline)
                outcome = "overtaken" if gap > aged else "fell" if gap < 0 else "same leader"
                row.update(leader=True, gap=gap, outcome=outcome)
            out.append(row)
    return out


def relistings(rows: Iterable[Mapping], data_end: str, window_days: int) -> list[dict]:
    """Closed listings whose flat came back (same objektNr, a later publication date) within
    `window_days` of the deadline; only listings whose window ends by `data_end` count."""
    by_flat: dict[str, list[Mapping]] = defaultdict(list)
    for r in rows:
        by_flat[r["objekt_nr"]].append(r)
    end = _date(data_end)
    out = []
    for flat in sorted(by_flat):
        listed = sorted(by_flat[flat], key=lambda r: r["published"])
        for i, r in enumerate(listed):
            closed = _date(r["deadline"])
            if closed + timedelta(days=window_days) > end:
                continue
            nxt = next(
                (
                    m
                    for m in listed[i + 1 :]
                    if (_date(m["published"]) - closed).days <= window_days
                ),
                None,
            )
            out.append(
                trace.carry(
                    {
                        "objekt_nr": flat,
                        "published": r["published"],
                        "type": r["type"],
                        "final_days": r["final_days"],
                        "relisted": nxt is not None,
                        "days_to_relist": (_date(nxt["published"]) - closed).days if nxt else None,
                        "relist_final_days": nxt["final_days"] if nxt else None,
                    },
                    r,
                    *([nxt] if nxt else []),
                )
            )
    return out


STATUS_OUTCOMES = ("same", "higher", "lower by 1–30", "lower by more than 30", "nobody booked")


def status_vs_leader(
    final_days: int | None, status_days: int | None, status_applicants: int | None
) -> str | None:
    """SSSB's status line after the deadline against the last leader before it."""
    if final_days is None or status_applicants is None:
        return None
    if status_days is None:
        return "nobody booked"
    d = final_days - status_days
    if d == 0:
        return "same"
    if d < 0:
        return "higher"
    return "lower by 1–30" if d <= 30 else "lower by more than 30"


def late_competition(
    listings: Iterable[Mapping], hours: Sequence[int], *, max_age: int = 1
) -> list[dict]:
    """Local rows only. Excess is the final lead over a continuously ageing queue
    tied at the cutoff sample. A margin m trails if excess > m. Ties depend on registration order.
    Net growth is a benchmark under no withdrawals, not observed new arrivals.
    """
    rows = []
    for item in listings:
        if item["final_days"] is None or not item["final_applicants"]:
            continue
        end = _aware(item["deadline"]).astimezone(UTC)
        last = _aware(item["final_ts"]).astimezone(UTC)
        if not timedelta() <= end - last <= timedelta(hours=1):
            continue
        samples = sorted(
            [(_aware(ts).astimezone(UTC), days, n) for ts, days, n in item["samples"]],
            key=lambda s: s[0],
        )
        for h in hours:
            cutoff = end - timedelta(hours=h)
            pick = next((s for s in reversed(samples) if s[0] <= cutoff), None)
            if not pick:
                continue
            start, days, n = pick
            if days is None or not n or cutoff - start > timedelta(hours=max_age) or last <= start:
                continue
            final = item["final_applicants"]
            counts = [n] + [k for ts, _, k in samples if start < ts < last] + [final]
            rows.append(
                dict(
                    hours=h,
                    type=item["type"],
                    day=end.astimezone(STOCKHOLM).date(),
                    excess=item["final_days"] - days - nights_ahead(start, last),
                    net_share=max(0, final - n) / final,
                    decline=any(a > b for a, b in zip(counts, counts[1:], strict=False)),
                    start_days=days,
                )
            )
    return rows


def margin_summary(rows: Sequence[Mapping], margin: int) -> dict:
    """Compare a hypothetical lead with the final sample. The benchmark and
    its deadline-day bootstrap apply only to overtakes from an initial tie.
    """
    n = len(rows)
    if n < MIN_CELL:
        return {"n": n}
    result = dict(
        n=n,
        lost=sum(r["excess"] > margin for r in rows) / n,
        tied=sum(r["excess"] == margin for r in rows) / n,
    )
    if margin:
        return result
    groups = defaultdict(list)
    for r in rows:
        groups[r["day"]].append((r["excess"] > 0) - r["net_share"])
    totals = [(sum(g), len(g)) for g in groups.values()]
    result.update(days=len(groups), benchmark=sum(r["net_share"] for r in rows) / n)
    if len(groups) >= MIN_CELL:
        rng = random.Random(CI_SEED)
        draws = []
        for _ in range(CI_REPS):
            sample = rng.choices(totals, k=len(totals))
            draws.append(sum(x for x, _ in sample) / sum(k for _, k in sample))
        draws.sort()
        result["difference_ci"] = (draws[int(0.025 * CI_REPS)], draws[int(0.975 * CI_REPS)])
    return result
