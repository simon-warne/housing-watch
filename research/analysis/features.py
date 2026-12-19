"""history-analysis session D: what makes a listing cheaper (pure functions, no files).

Pre-registration: docs/reports/history-analysis/d-hypotheses.md. Features are read from the
listing alone (or from all listings, never from an outcome); a listing is compared only with
the other listings of its cell (area × type × deadline month), and only in cells that hold
listings both with and without the feature.
"""

import hashlib
import html
import math
import random
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import date

from research.analysis import agg, trace

EXPLORE_SHARE = 0.6  # of units, by a hash of objektNr
BASE_MIN = 4  # listings a cell needs before its residuals are computed
PERM_REPS = 2000
BOOT_REPS = 1000
SEED = 20261216
CHECK_MIN = 20  # a deciding test needs this many listings with the feature (S1–S5)
SHORT_MOVE_IN = 14  # days from the deadline date to move-in
THRESHOLDS = (90, 180, 365, 730)
KTH = (59.3472, 18.0727)  # Valhallavägen
SU = (59.3650, 18.0580)  # Frescati
POPULATIONS = ("Rum i korridor", "1 rum & pentry", "1 rum & kök")
CELL = ("area", "type", "month")

# --- the pre-registered tests (keep in step with d-hypotheses.md) ------------------------------

PENTRY = "1 rum & pentry"
CONFIRM = (
    {"id": "H1", "family": "seed", "data": "confirm", "population": PENTRY,
     "feature": "ground", "outcome": "days", "direction": "fewer"},
    {"id": "H2", "family": "seed", "data": "confirm", "population": PENTRY,
     "feature": "short_move_in", "outcome": "days", "direction": "fewer"},
    {"id": "H3a", "family": "seed", "data": "confirm", "population": PENTRY,
     "feature": "open_1", "outcome": "days", "direction": "fewer"},
    {"id": "H3b", "family": "seed", "data": "confirm", "population": PENTRY,
     "feature": "open_1", "outcome": "applicants", "direction": "fewer"},
    {"id": "S1", "family": "S", "data": "archive", "population": PENTRY,
     "feature": "ground", "outcome": "days", "direction": "fewer"},
    {"id": "S2", "family": "S", "data": "bf", "population": "Studentlägenhet|1",
     "feature": "ground", "outcome": "years", "direction": "fewer"},
    {"id": "S3", "family": "S", "data": "bf", "population": "Hyresrätt|1",
     "feature": "ground", "outcome": "years", "direction": "fewer"},
    {"id": "S4", "family": "S", "data": "archive", "population": PENTRY,
     "feature": "short_move_in", "outcome": "days", "direction": "fewer"},
    {"id": "S5", "family": "S", "data": "archive", "population": PENTRY,
     "feature": "open_1", "outcome": "days", "direction": "fewer"},
    # family N: added after exploration of the explore set (d-hypotheses.md, 16 Dec)
    {"id": "N1", "family": "N", "data": "confirm", "population": "Rum i korridor",
     "feature": "same_day_high", "outcome": "days", "direction": "fewer"},
    {"id": "N2", "family": "N", "data": "confirm", "population": "Rum i korridor",
     "feature": "same_day_high", "outcome": "applicants", "direction": "fewer"},
    {"id": "N3", "family": "N", "data": "confirm", "population": "1 rum & kök",
     "feature": "semester_start", "outcome": "days", "direction": "more"},
    {"id": "N4", "family": "N", "data": "confirm", "population": "1 rum & kök",
     "feature": "semester_start", "outcome": "applicants", "direction": "more"},
    {"id": "N5", "family": "N", "data": "confirm", "population": "1 rum & kök",
     "feature": "same_day_high", "outcome": "days", "direction": "fewer"},
    {"id": "N6", "family": "N", "data": "confirm", "population": "1 rum & kök",
     "feature": "same_day_high", "outcome": "applicants", "direction": "fewer"},
)  # fmt: skip

NULLS = (
    ("H4a", ("Rum i korridor",), "ground"),
    ("H4b", ("Rum i korridor",), "short_move_in"),
    ("H4c", ("Rum i korridor",), "open_1"),
    ("H5a", (PENTRY, "Rum i korridor"), "rent_high"),
    ("H5b", (PENTRY, "Rum i korridor"), "size_high"),
    ("H5c", (PENTRY, "Rum i korridor"), "deadline_16"),
    ("H5d", (PENTRY, "Rum i korridor"), "renovated"),
)

TEXT_CATEGORIES = (
    "special_contract", "renovated", "works_nearby", "metering", "ground_notice",
    "not_sssb_owned", "no_storage", "view_notice", "protected", "rent_pending",
)  # fmt: skip
EXPLORE_FEATURES = (
    "ground", "short_move_in", "open_1", "top_floor", "no_lift", "stairs", "rent_high",
    "size_high", "rent_m2_low", "few_photos", "many_photos", "deadline_16", "monday",
    "semester_start", "same_day_high", "recurs", *TEXT_CATEGORIES,
)  # fmt: skip
OUTCOMES = {"days": "final_days", "applicants": "final_applicants", "years": "queue_years"}

# --- feature extraction ------------------------------------------------------------------------


def floor_level(vaning: str | None) -> int | None:
    """SSSB's floor: Bottenvåning is 0, Sutterängvåning (semi-basement) −1."""
    s = (vaning or "").strip()
    if not s:
        return None
    if s.startswith("Botten"):
        return 0
    if s.startswith("Sutter"):
        return -1
    if s.lstrip("-").isdigit():
        return int(s)
    raise ValueError(f"unknown floor: {vaning!r}")


def bf_floor(raw: str | None) -> float | None:
    """BF's floor: BV (bottenvåning) is 0, below ground is negative, a split level is a half
    ("0,5")."""
    s = (raw or "").strip()
    if not s:
        return None
    if s.upper() == "BV":
        return 0
    x = float(s.replace(",", "."))
    return int(x) if x == int(x) else x


def lift(hiss: str | None) -> bool | None:
    return {"Ja": True, "Nej": False}.get(hiss or "")


def _day(s: str) -> date:
    return date.fromisoformat(s[:10])


def move_in_lead(deadline: str, move_in: str | None) -> int | None:
    """Days from the deadline's date (Stockholm, as SSSB writes it) to move-in."""
    if not move_in:
        return None
    return (_day(move_in) - _day(deadline)).days


def days_open(published: str, deadline: str) -> int:
    return agg.calendar_days(published[:10] + "T12:00", deadline)


def semester_start(move_in: str | None) -> bool | None:
    """Move-in in January or from 1 August to 15 September."""
    if not move_in:
        return None
    d = _day(move_in)
    return d.month == 1 or d.month == 8 or (d.month == 9 and d.day <= 15)


_TAGS = re.compile(r"<[^>]+>")
_RULES = (
    ("special_contract", re.compile(r"max(imum of)? 4 (år|years)|besittningsskydd")),
    ("renovated", re.compile(r"nyrenoverad")),
    ("works_nearby", re.compile(r"vi renoverar|sanering|fasadrenovering|renovering av fönster")),
    ("metering", re.compile(r"individuell \w*mätning")),
    ("ground_notice", re.compile(r"markplan|marknivå|suterräng")),
    ("not_sssb_owned", re.compile(r"ägs ej av sssb")),
    ("no_storage", re.compile(r"förråd saknas|inget förråd")),
    ("view_notice", re.compile(r"utsikt")),
    ("protected", re.compile(r"q-märkt")),
    ("rent_pending", re.compile(r"förhandlingar gällande \d{4} års hyresnivå")),
)


def text_categories(text: str | None) -> frozenset[str]:
    """Categories of a listing's publication text (headings and their paragraphs)."""
    plain = html.unescape(_TAGS.sub(" ", text or "")).lower()
    plain = re.sub(r"\s+", " ", plain)
    return frozenset(name for name, rule in _RULES if rule.search(plain))


def photos(files: Sequence[Mapping] | None) -> int:
    """Pictures of the flat: every image but the area map (`…_zoom_in_full`)."""
    return sum(not (f.get("text") or "").endswith("zoom_in_full") for f in files or [])


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance in km."""
    (lat1, lon1), (lat2, lon2) = a, b
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(h))


def campus_km(lat: float | None, lon: float | None) -> float | None:
    if lat is None or lon is None:
        return None
    return min(km((lat, lon), KTH), km((lat, lon), SU))


def split(objekt_nr: str) -> str:
    """explore (60 % of units) or confirm, from a hash of the unit: every listing of a unit
    falls on the same side, whatever its date."""
    h = int(hashlib.sha256(objekt_nr.encode("utf-8")).hexdigest()[:8], 16)
    return "explore" if h < EXPLORE_SHARE * 2**32 else "confirm"


def first_per_unit(rows: Iterable[Mapping]) -> list[Mapping]:
    first: dict[str, Mapping] = {}
    for r in rows:
        k = r["objekt_nr"]
        if k not in first or r["published"] < first[k]["published"]:
            first[k] = r
    return [first[k] for k in sorted(first)]


def _above_median(rows: list[dict], by: Sequence[str], value: str, name: str, below=False):
    groups: dict[tuple, list[float]] = defaultdict(list)
    for r in rows:
        if r[value] is not None:
            groups[tuple(r[k] for k in by)].append(r[value])
    medians = {k: agg.quantile(v, 0.5) for k, v in groups.items()}
    for r in rows:
        m = medians.get(tuple(r[k] for k in by))
        r[name] = None if r[value] is None or m is None else (
            r[value] < m if below else r[value] > m
        )  # fmt: skip


def prepare(stats: Iterable[Mapping]) -> list[dict]:
    """sssb-stats listings (`load.sssb_stats`) with every feature the hypotheses name.

    Features that compare a listing with others (rent above the area's median, the building's
    top floor, how many close the same day) use every listing, never an outcome.
    """
    rows = []
    for s in stats:
        r = dict(s)
        fl = floor_level(s.get("vaning"))
        lt = lift(s.get("hiss"))
        lead = move_in_lead(s["deadline"], s.get("move_in"))
        cats = text_categories(s.get("text"))
        n_photos = photos(s.get("images")) if s.get("images") is not None else None
        rent, size = s.get("rent"), s.get("size")
        r.update(
            set=split(s["objekt_nr"]),
            month=agg.stockholm_month(s["deadline"]),
            floor=fl,
            ground=None if fl is None else fl <= 0,
            no_lift=None if lt is None else not lt,
            stairs=None if lt is None or fl is None else (not lt and fl >= 3),
            move_in_lead=lead,
            short_move_in=None if lead is None else lead <= SHORT_MOVE_IN,
            days_open=days_open(s["published"], s["deadline"]),
            semester_start=semester_start(s.get("move_in")),
            monday=_day(s["deadline"]).weekday() == 0,
            deadline_16=s["deadline"][11:13] == "16",
            rent_m2=rent / size if rent and size else None,
            few_photos=None if n_photos is None else n_photos <= 1,
            many_photos=None if n_photos is None else n_photos >= 6,
            campus_km=campus_km(s.get("lat"), s.get("lon")),
            close_day=agg.stockholm_date(s["deadline"]),
            **{c: (c in cats) if s.get("text") is not None else None for c in TEXT_CATEGORIES},
        )
        r["open_1"] = r["days_open"] == 1
        rows.append(r)
    _above_median(rows, ("area", "type"), "rent", "rent_high")
    _above_median(rows, ("area", "type"), "size", "size_high")
    _above_median(rows, ("area", "type"), "rent_m2", "rent_m2_low", below=True)
    floors: dict[str, set[int]] = defaultdict(set)
    for r in rows:
        if r.get("building") and r["floor"] is not None:
            floors[r["building"]].add(r["floor"])
    same_day = Counter((r["type"], r["close_day"]) for r in rows)
    by_type: dict[str, list[int]] = defaultdict(list)
    for r in rows:
        by_type[r["type"]].append(same_day[r["type"], r["close_day"]])
    type_median = {t: agg.quantile(v, 0.5) for t, v in by_type.items()}
    listed = Counter(r["objekt_nr"] for r in rows)
    for r in rows:
        seen = floors.get(r.get("building") or "", set())
        r["top_floor"] = r["floor"] == max(seen) if len(seen) >= 3 else None
        r["same_day"] = same_day[r["type"], r["close_day"]]
        r["same_day_high"] = r["same_day"] > type_median[r["type"]]
        r["recurs"] = listed[r["objekt_nr"]] > 1
    return rows


def archive_rows(rows: Iterable[Mapping]) -> list[dict]:
    """The SSSB archive (`sssb_listings.csv`) before 2026, as rows the checks S1, S4, S5 read:
    one per unit (its first capture), outcome the last captured leader's days."""
    out = []
    for r in rows:
        year = int(r["first_seen"][:4])
        if year > 2025 or not r["last_top_days"]:
            continue
        fl = int(r["floor"]) if r["floor"] else None
        dl, pub = r["deadline"], r["published"]
        lead = move_in_lead(dl, r["move_in"]) if dl else None
        out.append(
            {
                "objekt_nr": r["objekt_nr"],
                "published": r["first_seen"],
                "area": r["area"],
                "type": agg.sssb_type(r["type"]),
                "year": year,
                "ground": None if fl is None else fl <= 0,
                "short_move_in": None if lead is None else lead <= SHORT_MOVE_IN,
                "move_in_lead": lead,
                "open_1": days_open(pub, dl) == 1 if pub and dl else None,
                "final_days": int(r["last_top_days"]),
            }
        )
    return first_per_unit(out)


def bf_rows(rows: Iterable[Mapping]) -> list[dict]:
    """BF per-flat lettings 2010–2025 for S2 and S3 (one row is one letting)."""
    out = []
    for r in rows:
        if not 2010 <= r["let_year"] <= 2025:
            continue
        fl = bf_floor(r["floor"])
        out.append(
            trace.carry(
                {
                    "kommun": r["kommun"],
                    "stadsdel": r["stadsdel"],
                    "type": r["type"],
                    "rooms": r["rooms"],
                    "let_year": r["let_year"],
                    "population": f"{r['type']}|{r['rooms']}",
                    "ground": None if fl is None else fl <= 0,
                    "queue_years": r["queue_years"],
                    "years": r["queue_years"],
                },
                r,
            )  # fmt: skip
        )
    return out


# --- comparisons -------------------------------------------------------------------------------


def residuals(
    rows: Sequence[Mapping], cell: Sequence[str], value: str, min_n: int = BASE_MIN
) -> list[float | None]:
    """Each row's value minus the median of its cell, itself included (None if too few).

    Not leave-one-out: within a cell, the median residual with a feature minus the one
    without is then exactly the difference of the two groups' medians, while leaving each
    listing out pulls its baseline towards the other group and inflates the difference.
    """
    groups: dict[tuple, list[float]] = defaultdict(list)
    for r in rows:
        if r[value] is not None:
            groups[tuple(r[k] for k in cell)].append(r[value])
    out = []
    for r in rows:
        if r[value] is None:
            out.append(None)
            continue
        xs = groups[tuple(r[k] for k in cell)]
        out.append(r[value] - agg.quantile(xs, 0.5) if len(xs) >= min_n else None)
    return out


def _median(xs: Sequence[float]) -> float:
    return agg.quantile(xs, 0.5)


def compare(
    rows: Sequence[Mapping],
    feature: str,
    value: str,
    cell: Sequence[str] = CELL,
    alternative: str = "two-sided",
    min_n: int = agg.MIN_CELL,
) -> dict:
    """The within-cell effect of a yes/no feature on `value`.

    effect = median residual with the feature − median residual without it, with a percentile
    bootstrap interval; p from shuffling the feature within cells (`alternative` "less" means
    the feature lowers the value). Only cells with both kinds count; groups under `min_n` keep
    only their n.
    """
    res = residuals(rows, cell, value)
    kept = [
        (tuple(r[k] for k in cell), r[feature], x)
        for r, x in zip(rows, res, strict=True)
        if x is not None and r[feature] is not None
    ]
    kinds: dict[tuple, set] = defaultdict(set)
    for c, f, _ in kept:
        kinds[c].add(bool(f))
    kept = [k for k in kept if len(kinds[k[0]]) == 2]
    yes = [x for _, f, x in kept if f]
    no = [x for _, f, x in kept if not f]
    out = {"n_yes": len(yes), "n_no": len(no), "cells": len({c for c, _, _ in kept}),
           "median_yes": None, "median_no": None, "effect": None, "ci_low": None,
           "ci_high": None, "p": None}  # fmt: skip
    # privacy audit: each side's median from its own rows, the rest from every row of the cells
    # used (each residual depends on its whole cell)
    used = {c for c, _, _ in kept}
    in_use = [r for r in rows if r[value] is not None and tuple(r[k] for k in cell) in used]
    sides = [
        r
        for r, x in zip(rows, res, strict=True)
        if x is not None and r[feature] is not None and tuple(r[k] for k in cell) in used
    ]
    trace.mark(out, in_use)
    trace.mark(out, [r for r in sides if r[feature]], cols=("median_yes",))
    trace.mark(out, [r for r in sides if not r[feature]], cols=("median_no",))
    if len(yes) < min_n or len(no) < min_n:
        return out
    effect = _median(yes) - _median(no)
    rng = random.Random(SEED)
    boot = sorted(
        _median(rng.choices(yes, k=len(yes))) - _median(rng.choices(no, k=len(no)))
        for _ in range(BOOT_REPS)
    )
    by_cell: dict[tuple, list[float]] = defaultdict(list)
    n_yes: Counter = Counter()
    for c, f, x in kept:
        by_cell[c].append(x)
        n_yes[c] += bool(f)
    cells = [(by_cell[c], n_yes[c]) for c in sorted(by_cell, key=str)]
    rng = random.Random(SEED + 1)
    hits = 0
    for _ in range(PERM_REPS):
        py, pn = [], []
        for xs, k in cells:
            shuffled = rng.sample(xs, len(xs))
            py += shuffled[:k]
            pn += shuffled[k:]
        stat = _median(py) - _median(pn)
        if alternative == "less":
            hits += stat <= effect
        elif alternative == "greater":
            hits += stat >= effect
        else:
            hits += abs(stat) >= abs(effect) - 1e-9
    out.update(
        median_yes=agg.num(_median(yes), 2),
        median_no=agg.num(_median(no), 2),
        effect=agg.num(effect, 2),
        ci_low=agg.num(agg.quantile(boot, 0.025), 2),
        ci_high=agg.num(agg.quantile(boot, 0.975), 2),
        p=agg.num((hits + 1) / (PERM_REPS + 1), 4),
    )
    return out


def holm(ps: Sequence[float | None]) -> list[float | None]:
    """Holm-adjusted p-values (None stays None and doesn't count towards the family)."""
    order = sorted((p, i) for i, p in enumerate(ps) if p is not None)
    m = len(order)
    out: list[float | None] = [None] * len(ps)
    running = 0.0
    for j, (p, i) in enumerate(order):
        running = max(running, min(1.0, (m - j) * p))
        out[i] = running
    return out


def win_share(
    rows: Sequence[Mapping], feature: str, value: str, thresholds: Sequence[int] = THRESHOLDS
) -> list[dict]:
    """Share won with at most each threshold of days, with and without the feature (raw)."""
    out = []
    for v in (True, False):
        part = [r for r in rows if r[feature] is v and r[value] is not None]
        xs = [r[value] for r in part]
        if not xs:
            continue
        shown = len(xs) >= agg.MIN_CELL
        out.append({"value": v, "n": len(xs),
                    **{f"le_{t}": agg.num(sum(x <= t for x in xs) / len(xs)) if shown else None
                       for t in thresholds}})  # fmt: skip
        trace.mark(out[-1], part)
    return out


def tail_share(rows: Sequence[Mapping], feature: str, value: str, q: float = 0.1) -> dict:
    """The feature's share among the cheapest `q` of residuals against its share overall."""
    part = [r for r in rows if r[value] is not None and r[feature] is not None]
    xs = [(r[value], bool(r[feature])) for r in part]
    if not xs:
        return {"n": 0, "tail_n": 0, "share_all": None, "share_tail": None}
    cut = agg.quantile([x for x, _ in xs], q)
    tail = [f for x, f in xs if x <= cut]
    shown = len(tail) >= agg.MIN_CELL
    out = {
        "n": len(xs),
        "tail_n": len(tail),
        "share_all": agg.num(sum(f for _, f in xs) / len(xs)) if shown else None,
        "share_tail": agg.num(sum(tail) / len(tail)) if shown else None,
    }
    return trace.mark(out, part)  # the tail is cut by every row's value


# --- tables ------------------------------------------------------------------------------------

SETS = ("explore", "confirm")
COMPARE = ["n_yes", "n_no", "cells", "median_yes", "median_no", "effect", "ci_low", "ci_high",
           "p"]  # fmt: skip
SHARES = [f"le_{t}" for t in THRESHOLDS]
TABLES = {
    "d_split": ["set", "type", "units", "listings"],
    "d_explore": ["set", "population", "feature", "outcome", *COMPARE],
    "d_win_share": ["set", "population", "feature", "value", "n", *SHARES],
    "d_tail": ["set", "population", "feature", "n", "tail_n", "share_all", "share_tail"],
    "d_cluster_90": ["set", "dimension", "value", "n", "exactly_90"],
    "d_relisting": ["set", "type", "feature", "value", "listings", "relisted", "share"],
    "d_status_lower": ["set", "population", "feature", "value", "n", "lower", "share"],
    "d_area_distance": ["set", "type", "area", "campus_km", "n", "median_resid"],
}
CONFIRM_TABLES = {
    "d_confirm": [
        "family",
        "id",
        "set",
        "population",
        "feature",
        "outcome",
        "direction",
        *COMPARE,
        "p_holm",
        "verdict",
    ],  # fmt: skip
    "d_confirm_nulls": ["id", "population", "feature", *COMPARE],
    "d_confirm_win_share": ["id", "population", "feature", "value", "n", *SHARES],
    "d_confirm_sensitivity": ["id", "population", "feature", *COMPARE],
}
APPLICANT_BANDS = (("0", 0, 0), ("1–3", 1, 3), ("4–9", 4, 9), ("10+", 10, 10**9))


def analysed(prepared: Iterable[Mapping], set_: str) -> list[Mapping]:
    """One set's units: their first listing that closed with at least one applicant."""
    return first_per_unit(
        r for r in prepared if r["set"] == set_ and r["closed"] and r["final_days"] is not None
    )


def _share(k: int, n: int):
    return agg.num(k / n) if n >= agg.MIN_CELL else None


def _band(n: int | None) -> str | None:
    if n is None:
        return None
    return next(name for name, lo, hi in APPLICANT_BANDS if lo <= n <= hi)


def explore_tables(prepared: list[dict], data_end: str) -> dict[str, list[dict]]:
    """Everything exploration reads: the explore set only (and the split's sizes)."""
    out: dict[str, list[dict]] = {name: [] for name in TABLES}
    for s in SETS:
        closed = [r for r in prepared if r["set"] == s and r["closed"]
                  and r["final_days"] is not None]  # fmt: skip
        units = analysed(prepared, s)
        for t in [*sorted({r["type"] for r in closed}), "Alla"]:
            out["d_split"].append({
                "set": s, "type": t,
                "units": sum(t in ("Alla", r["type"]) for r in units),
                "listings": sum(t in ("Alla", r["type"]) for r in closed),
            })  # fmt: skip
    s = "explore"
    ex = analysed(prepared, s)
    for pop in POPULATIONS:
        rows = [r for r in ex if r["type"] == pop]
        res = residuals(rows, CELL, "final_days")
        with_res = [{**r, "resid": x} for r, x in zip(rows, res, strict=True)]
        for f in EXPLORE_FEATURES:
            for outcome in ("days", "applicants"):
                c = compare(rows, f, OUTCOMES[outcome], CELL)
                out["d_explore"].append({"set": s, "population": pop, "feature": f,
                                         "outcome": outcome, **c})  # fmt: skip
            for w in win_share(rows, f, "final_days"):
                out["d_win_share"].append({"set": s, "population": pop, "feature": f, **w})
            out["d_tail"].append({"set": s, "population": pop, "feature": f,
                                  **tail_share(with_res, f, "resid")})  # fmt: skip
            status = [r for r in rows if r[f] is not None and r["status_applicants"] is not None]
            for v in (True, False):
                part = [r for r in status if r[f] is v]
                lower = sum(
                    (agg.status_vs_leader(r["final_days"], r["status_days"],
                                          r["status_applicants"]) or "").startswith("lower")
                    for r in part
                )  # fmt: skip
                shown = len(part) >= agg.MIN_CELL
                out["d_status_lower"].append({"set": s, "population": pop, "feature": f,
                    "value": v, "n": len(part), "lower": lower if shown else None,
                    "share": _share(lower, len(part))})  # fmt: skip
                trace.mark(out["d_status_lower"][-1], part)
    # the 90-day cluster, by type, area, month and feature
    for name in ("type", "area", "month", "days_open", "applicants", *EXPLORE_FEATURES):
        groups: dict = defaultdict(list)
        members: dict = defaultdict(list)
        for r in ex:
            v = _band(r["final_applicants"]) if name == "applicants" else r[name]
            if v is not None:
                groups[v].append(r["final_days"] == 90)
                members[v].append(r)
        for v in sorted(groups, key=str):
            xs = groups[v]
            out["d_cluster_90"].append({"set": s, "dimension": name, "value": v, "n": len(xs),
                                        "exactly_90": _share(sum(xs), len(xs))})  # fmt: skip
            trace.mark(out["d_cluster_90"][-1], members[v])
    # relisting: every closed listing of the set, not only first ones
    closed = [r for r in prepared if r["set"] == s and r["closed"]]
    by_key = {(r["objekt_nr"], r["published"]): r for r in closed}
    rel = agg.relistings(closed, data_end, 30)
    for r in rel:
        src = by_key[r["objekt_nr"], r["published"]]
        r.update({f: src[f] for f in EXPLORE_FEATURES},
                 applicants=_band(src["final_applicants"]))  # fmt: skip
    for t in [*POPULATIONS, "Alla"]:
        part = [r for r in rel if t in ("Alla", r["type"])]
        for f in ("applicants", *EXPLORE_FEATURES):
            values = sorted({r[f] for r in part if r[f] is not None}, key=str)
            for v in values:
                xs = [r["relisted"] for r in part if r[f] == v]
                shown = len(xs) >= agg.MIN_CELL
                out["d_relisting"].append({"set": s, "type": t, "feature": f, "value": v,
                    "listings": len(xs), "relisted": sum(xs) if shown else None,
                    "share": _share(sum(xs), len(xs))})  # fmt: skip
    # distance: area residuals against type × month (within an area it barely varies)
    for pop in POPULATIONS:
        rows = [r for r in ex if r["type"] == pop]
        res = residuals(rows, ("type", "month"), "final_days")
        areas: dict = defaultdict(list)
        months: dict = defaultdict(set)  # privacy audit: the residual cells each area uses
        for r, x in zip(rows, res, strict=True):
            if x is not None:
                areas[r["area"]].append((r["campus_km"], x))
                months[r["area"]].add(r["month"])
        for a in sorted(areas):
            kms = [k for k, _ in areas[a] if k is not None]
            xs = [x for _, x in areas[a]]
            shown = len(xs) >= agg.MIN_CELL
            out["d_area_distance"].append({"set": s, "type": pop, "area": a,
                "campus_km": agg.num(agg.quantile(kms, 0.5), 1) if kms and shown else None,
                "n": len(xs),
                "median_resid": agg.num(_median(xs), 1) if shown else None})  # fmt: skip
            trace.mark(out["d_area_distance"][-1], [r for r in rows if r["month"] in months[a]
                                                    and r["final_days"] is not None],
                       cols=("median_resid",))  # fmt: skip
    return out


_CELLS = {
    "confirm": CELL,
    "archive": ("area", "type", "year"),
    "bf": ("kommun", "stadsdel", "type", "rooms", "let_year"),
}
_SET_NAMES = {"confirm": "confirm", "archive": "archive 2007–2025", "bf": "BF 2010–2025"}


def _near(rows: Iterable[Mapping]) -> list[Mapping]:
    return [r for r in rows if r["final_ts"] and 0 <= agg.hours_before(r["deadline"],
            r["final_ts"]) <= 1]  # fmt: skip


def confirm_tables(
    prepared: list[dict], archive: list[dict], bf: list[dict] | None
) -> dict[str, list[dict]]:
    """The single confirm step: every test in CONFIRM and every expected null, once."""
    conf = analysed(prepared, "confirm")
    data = {"confirm": conf, "archive": archive, "bf": bf or []}
    out: dict[str, list[dict]] = {name: [] for name in CONFIRM_TABLES}
    rows_out = []
    for h in CONFIRM:
        key = "population" if h["data"] == "bf" else "type"
        rows = [r for r in data[h["data"]] if r[key] == h["population"]]
        alt = "less" if h["direction"] == "fewer" else "greater"
        c = compare(rows, h["feature"], OUTCOMES[h["outcome"]], _CELLS[h["data"]], alt)
        if h["family"] == "S" and c["n_yes"] < CHECK_MIN:
            c = {**c, "p": None}
        rows_out.append({**{k: h[k] for k in ("family", "id", "population", "feature",
                         "outcome", "direction")}, "set": _SET_NAMES[h["data"]], **c})  # fmt: skip
        if h["data"] == "confirm":
            for w in win_share(rows, h["feature"], "final_days"):
                out["d_confirm_win_share"].append({"id": h["id"], "population": h["population"],
                                                   "feature": h["feature"], **w})  # fmt: skip
            near = [r for r in _near(rows)]
            out["d_confirm_sensitivity"].append({"id": h["id"], "population": h["population"],
                "feature": h["feature"],
                **compare(near, h["feature"], OUTCOMES[h["outcome"]], CELL, alt)})  # fmt: skip
    for fam in ("S", "N"):
        idx = [i for i, r in enumerate(rows_out) if r["family"] == fam]
        adj = holm([rows_out[i]["p"] for i in idx])
        for i, p in zip(idx, adj, strict=True):
            r = rows_out[i]
            r["p_holm"] = None if p is None else agg.num(p, 4)
            if p is None:
                r["verdict"] = "not testable"
            elif p < 0.05 and (r["effect"] < 0) == (r["direction"] == "fewer"):
                r["verdict"] = "confirmed"
            else:
                r["verdict"] = "not confirmed"
    for r in rows_out:
        if r["family"] == "seed":
            r.update(p_holm=None, verdict="seen before")
    out["d_confirm"] = rows_out
    for hid, pops, f in NULLS:
        for pop in pops:
            rows = [r for r in conf if r["type"] == pop]
            out["d_confirm_nulls"].append({"id": hid, "population": pop, "feature": f,
                                           **compare(rows, f, "final_days", CELL)})  # fmt: skip
    return out
