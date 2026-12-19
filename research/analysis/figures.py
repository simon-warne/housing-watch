"""history-analysis: the report's figures, drawn from the tables `build_report` has just made.

SVG with text kept as text and a fixed hash salt, so the same tables give the same bytes.
Every figure states its n; a point under five observations is never drawn (the tables hold
no value for it).
"""

import pathlib
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence

import matplotlib

matplotlib.use("svg")
import matplotlib.pyplot as plt  # noqa: E402

BLUE, ORANGE, GREEN, PURPLE, GREY = "#2b6cb0", "#c05621", "#2f855a", "#6b46c1", "#4a5568"
PALETTE = (BLUE, ORANGE, GREEN, PURPLE, GREY, "#b83280")
RC = {
    "svg.fonttype": "none",
    "svg.hashsalt": "housing-watch",
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Helvetica", "Arial", "sans-serif"],
    "font.size": 9,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#a0aec0",
    "axes.grid": True,
    "grid.color": "#e2e8f0",
    "grid.linewidth": 0.6,
    "axes.axisbelow": True,
    "axes.titlesize": 10,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "xtick.color": GREY,
    "ytick.color": GREY,
    "legend.frameon": False,
}
MAIN_TYPES = ("Rum i korridor", "1 rum & pentry", "1 rum & kök")
TREND_TYPES = ("Rum i korridor", "1 rum & pentry", "2 rum & kök")
BF_TYPES = ("Hyresrätt", "Korttid", "Ungdom korttid", "Studentlägenhet", "Studentkorridor")
MEASURES = {
    "leader_before": "last sample before the deadline",
    "leader_before_1h": "last sample, at most 1 h before",
    "status_after": "SSSB's status line after the deadline",
}
Tables = Mapping[str, Sequence[Mapping]]
DAYS_PER_YEAR = 365.2425  # as agg: BF's own queue-years figures use this


def _n(n: int) -> str:
    return f"{n:,}".replace(",", "\u202f")


def _head(fig, title: str, note: str) -> None:
    fig.suptitle(title, x=0.01, y=0.995, ha="left", va="top", fontsize=11, fontweight="bold")
    fig.text(0.01, 0.955, note, ha="left", va="top", fontsize=8.5, color=GREY)


def _ranges(ax, rows: Sequence[Mapping], label: str, color: str, offset: float = 0.0) -> None:
    """A row per item: the middle half as a bar, the median as a dot, n written after it."""
    for y, r in enumerate(rows):
        if r.get("median") is None:
            continue
        ax.plot([r["p25"], r["p75"]], [y + offset] * 2, color=color, lw=5, alpha=0.35,
                solid_capstyle="butt")  # fmt: skip
        ax.plot([r["median"]], [y + offset], "o", color=color, ms=5)
        ax.annotate(f"n = {_n(r['n'])}", (r["p75"], y + offset), xytext=(5, 0),
                    textcoords="offset points", va="center", fontsize=7.5, color=color)  # fmt: skip
    ax.set_yticks(range(len(rows)), [r[label] for r in rows])
    ax.set_ylim(len(rows) - 0.4, -0.6)
    ax.grid(axis="y", visible=False)
    top = max((r["p75"] for r in rows if r.get("median") is not None), default=1)
    ax.set_xlim(0, max(ax.get_xlim()[1] if ax.get_xlim()[0] == 0 else 0, top * 1.22))


def _shown(rows: Sequence[Mapping], **want) -> list[Mapping]:
    return [
        r for r in rows if all(r[k] == v for k, v in want.items()) and r.get("median") is not None
    ]


def sssb_level_type(tables: Tables, meta: Mapping):
    rows = tables.get("sssb_level_type", [])
    series = [
        (source, color, _shown(rows, source=source, measure="leader_before"))
        for source, color in (("sssb-stats", BLUE), ("own", ORANGE))
    ]
    series = [s for s in series if s[2]]
    if not series:
        return None
    order = [r["type"] for r in sorted(series[0][2], key=lambda r: r["median"])]
    order += sorted({r["type"] for _, _, rs in series[1:] for r in rs} - set(order))
    fig, ax = plt.subplots(figsize=(8, 0.5 * len(order) + 1.6))
    for i, (source, color, rs) in enumerate(series):
        by_type = {r["type"]: r for r in rs}
        offset = (i - (len(series) - 1) / 2) * 0.32
        _ranges(ax, [by_type.get(t, {"type": t}) for t in order], "type", color, offset)
        ax.plot([], [], "o", color=color, label=f"{source}, {meta.get(source, '')}".strip(", "))
    ax.set_xlabel("leader's queue days")
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncols=2, fontsize=8, borderaxespad=0.2)
    _head(fig, "SSSB: the leading applicant's queue days in the last sample before the deadline",
          "By type, all months pooled. Dot = median, bar = middle half of the listings. Types "
          "with fewer than 5 listings are left out.")  # fmt: skip
    fig.subplots_adjust(left=0.24, right=0.97, top=1 - 1.05 / fig.get_figheight(), bottom=0.12)
    return fig


def sssb_level_area(tables: Tables, meta: Mapping):
    rows = tables.get("sssb_level_area_type", [])
    source = "sssb-stats" if _shown(rows, source="sssb-stats") else "own"
    panels = [
        (t, sorted(_shown(rows, source=source, measure="leader_before", type=t),
                   key=lambda r: r["median"]))
        for t in MAIN_TYPES
    ]  # fmt: skip
    panels = [(t, rs) for t, rs in panels if rs]
    if not panels:
        return None
    height = 0.3 * max(len(rs) for _, rs in panels) + 1.9
    fig, axes = plt.subplots(1, len(panels), figsize=(4 * len(panels), height), squeeze=False)
    for ax, (type_, rs) in zip(axes[0], panels, strict=True):
        _ranges(ax, rs, "area", BLUE)
        ax.set_title(type_)
        ax.set_xlabel("queue days")
    _head(fig, "SSSB: the leading applicant's queue days in the last sample before the deadline, "
          "by area",
          f"{source}, {meta.get(source, '')}, all months pooled. Dot = median, bar = middle "
          "half. Area × type cells with fewer than 5 listings are left out.")  # fmt: skip
    fig.subplots_adjust(left=0.1, right=0.98, top=1 - 0.95 / height, bottom=0.6 / height,
                        wspace=0.55)  # fmt: skip
    return fig


def _colors(names) -> dict[str, str]:
    return {name: PALETTE[i % len(PALETTE)] for i, name in enumerate(sorted(names))}


def _lines(
    ax,
    series: Mapping[str, Sequence[tuple[float, float]]],
    colors: Mapping[str, str] | None = None,
    room: float = 0.01,
) -> None:
    """One line per name, labelled after the last year instead of in a legend; `room` is the
    share of the x range to leave per label character."""
    colors = colors or _colors(series)
    ends = []
    for name, points in sorted(series.items()):
        color = colors[name]
        xs, ys = zip(*sorted(points), strict=True)
        ax.plot(xs, ys, "-o", color=color, lw=1.4, ms=3)
        ends.append([ys[-1], xs[-1], name, color])
    ax.set_ylim(bottom=0)
    gap = ax.get_ylim()[1] * 0.055  # keep the end labels from sitting on each other
    ends.sort()
    for below, end in zip(ends, ends[1:], strict=False):
        end[0] = max(end[0], below[0] + gap)
    x_first = min(x for points in series.values() for x, _ in points)
    x_last = max(e[1] for e in ends)
    for y, _x, name, color in ends:
        ax.annotate(name, (x_last, y), xytext=(6, 0), textcoords="offset points", va="center",
                    fontsize=7.5, color=color)  # fmt: skip
    longest = max(len(name) for name in series)
    span = max(x_last - x_first, 1)
    ax.set_xlim(x_first - 0.04 * span, x_last + span * (0.04 + room * longest))
    ax.xaxis.get_major_locator().set_params(integer=True)


def sssb_trend_area_avg(tables: Tables, meta: Mapping):
    rows = tables.get("sssb_trend_area_avg", [])
    panels, captures = [], 0
    for type_ in TREND_TYPES:
        series, counts = defaultdict(list), defaultdict(int)
        for r in rows:
            if r["type"] == type_:
                series[r["area"]].append((int(r["year"]), r["avg_days"]))
                counts[r["area"]] += r["captures"]
        series = {a: pts for a, pts in series.items() if len(pts) >= 4}
        if series:
            panels.append((type_, series))
            captures += sum(counts[a] for a in series)
    if not panels:
        return None
    colors = _colors({area for _, series in panels for area in series})
    fig, axes = plt.subplots(1, len(panels), figsize=(4.2 * len(panels), 3.8), squeeze=False)
    for ax, (type_, series) in zip(axes[0], panels, strict=True):
        _lines(ax, series, colors, room=0.022)
        ax.set_title(type_)
        ax.set_xlabel("year the 12-month period ends")
    axes[0][0].set_ylabel("SSSB's average winning queue days")
    _head(fig, "SSSB's own 12-month average of winning queue days, by area",
          f"From archived area pages (n = {_n(captures)} captures behind the points shown; "
          "SSSB gives no count of lettings). Areas with at least 4 years.")  # fmt: skip
    fig.subplots_adjust(left=0.08, right=0.97, top=0.78, bottom=0.14, wspace=0.3)
    return fig


def _with_counts(title: str, note: str, ylabel: str, series, counts, xlabel: str):
    """Lines on top and the n behind every point as bars underneath."""
    fig, (ax, low) = plt.subplots(2, 1, figsize=(8, 5), sharex=True, height_ratios=(3, 1))
    _lines(ax, series)
    ax.set_ylabel(ylabel)
    width = 0.8 / len(counts)
    for i, ((_name, points), color) in enumerate(
        zip(sorted(counts.items()), PALETTE, strict=False)
    ):
        xs, ns = zip(*sorted(points), strict=True)
        low.bar([x + (i - (len(counts) - 1) / 2) * width for x in xs], ns, width, color=color)
    low.set_ylabel("n")
    low.set_xlabel(xlabel)
    _head(fig, title, note)
    fig.subplots_adjust(left=0.09, right=0.97, top=0.86, bottom=0.1, hspace=0.12)
    return fig


def sssb_trend_capture(tables: Tables, meta: Mapping):
    rows = [r for r in tables.get("sssb_trend_capture", []) if r["type"] in MAIN_TYPES[:2]]
    series, counts = defaultdict(list), defaultdict(list)
    for r in rows:
        counts[r["type"]].append((int(r["year"]), r["n"]))
        if r["median"] is not None:
            series[r["type"]].append((int(r["year"]), r["median"]))
    if not series:
        return None
    return _with_counts(
        "SSSB 2007–2026: leader's queue days in the last archived capture of each listing",
        "Captured at an unknown time before the deadline, so usually below the final value. "
        "Not adjusted for area or season:\nnot a trend estimate on its own. Years with fewer "
        "than 5 listings have no point; n = archived listings with a leader.",
        "queue days (median)", series, counts, "year first archived",
    )  # fmt: skip


def bf_trend(tables: Tables, meta: Mapping):
    series, total = defaultdict(list), 0
    for r in tables.get("bf_trend_year_type", []):
        if r["type"] in BF_TYPES and r["median"] is not None and r["let_year"] >= 1997:
            series[r["type"]].append((r["let_year"], r["median"]))
            total += r["n"]
    mix = [
        (r["year"], r["index"], r["cells"], r["n"])
        for r in tables.get("bf_trend_fixed_mix", [])
        if (r["type"], r["rooms"]) == ("Hyresrätt", "all")
    ]
    if not series and not mix:
        return None
    fig, ax = plt.subplots(figsize=(8, 4.4))
    if series:
        _lines(ax, series, room=0.0135)
    note = f"Median queue years of the flats let each year (n = {_n(total)} lettings)."
    if not series:
        note = "No per-flat rows were given: only the fixed-mix index is drawn."
    if mix:
        xs = [m[0] for m in mix]
        ax.plot(xs, [m[1] for m in mix], "--", color=BLUE, lw=1.4)
        ax.annotate("Hyresrätt, fixed mix", (xs[-1], mix[-1][1]), xytext=(4, 0), color=BLUE,
                    textcoords="offset points", va="center", fontsize=7.5)  # fmt: skip
        note += (
            f"\nDashed: the {mix[0][2]} area × rooms cells let every year since {xs[0]}, at "
            f"fixed weights (n = {_n(sum(m[3] for m in mix))})."
        )
    ax.set_ylabel("queue years")
    ax.set_xlabel("year let")
    ax.set_ylim(bottom=0)
    if not series:
        ax.margins(x=0.3)
    _head(fig, "Bostadsförmedlingen: queue time of the flats let, by type", note)
    fig.subplots_adjust(left=0.08, right=0.97, top=0.82, bottom=0.12)
    return fig


def bf_level(tables: Tables, meta: Mapping):
    rows = sorted(_shown(tables.get("bf_level", []), rooms="1"), key=lambda r: r["median"])
    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(8, 0.36 * len(rows) + 1.7))
    _ranges(ax, rows, "type", BLUE)
    ax.set_xlabel("queue years of the applicant who got the flat")
    _head(fig, "Bostadsförmedlingen: queue time for a one-room flat, by type",
          f"Flats let {meta.get('bf_level', '')}. Dot = median, bar = middle half. Types with "
          "fewer than 5 flats are left out.")  # fmt: skip
    fig.subplots_adjust(left=0.2, right=0.97, top=1 - 0.9 / fig.get_figheight(), bottom=0.2)
    return fig


def fv_trend(tables: Tables, meta: Mapping):
    rows = [r for r in tables.get("fv_trend", []) if r["rooms"] in ("1", "2", "3", "4")]
    series, contracts = defaultdict(list), defaultdict(int)
    for r in rows:
        contracts[int(r["year"])] += r["contracts"]
        if r["avg_points"] is not None:
            series[f"{r['rooms']} rum"].append((int(r["year"]), r["avg_points"]))
    if not series:
        return None
    fig, ax = plt.subplots(figsize=(8, 4.2))
    _lines(ax, series)
    years = sorted(contracts)
    ax.set_xticks(years, [f"{y}\nn = {_n(contracts[y])}" for y in years])
    ax.set_ylabel("average points")
    _head(fig, "Förvaltaren: average points of those who got a contract, by number of rooms",
          "Förvaltaren's own yearly statistics, weighted by contracts over its areas "
          "(1 point = 1 day; n = contracts, 1–4 rooms).")  # fmt: skip
    fig.subplots_adjust(left=0.1, right=0.95, top=0.84, bottom=0.14)
    return fig


def validity_diff(tables: Tables, meta: Mapping):
    rows = tables.get("validity_diff_hist", [])
    rows = [r for r in rows if r["n"] is not None]  # a histogram the privacy audit blanked
    others = list(dict.fromkeys(r["other"] for r in rows))
    others = [o for o in others if sum(r["n"] for r in rows if r["other"] == o) >= 5]
    if not others:
        return None
    fig, axes = plt.subplots(1, len(others), figsize=(4 * len(others), 3.6), squeeze=False,
                             sharey=True)  # fmt: skip
    for ax, other in zip(axes[0], others, strict=True):
        part = [r for r in rows if r["other"] == other]
        total = sum(r["n"] for r in part)
        same = sum(r["n"] for r in part if r["bin"] == "0")
        ax.bar(range(len(part)), [r["n"] for r in part],
               color=[BLUE if r["bin"] == "0" else "#a0aec0" for r in part])  # fmt: skip
        ax.set_xticks(range(len(part)), [r["bin"] for r in part], rotation=60, ha="right")
        ax.set_title(f"{other}\nn = {_n(total)}, identical {_n(same)}", fontsize=9)
        ax.grid(axis="x", visible=False)
        ax.set_xlabel("our days − theirs")
    axes[0][0].set_ylabel("listings")
    _head(fig, "Validity: our final leader days against two other collectors, per listing",
          f"SSSB listings with a deadline {meta.get('validity', '')} that both saw with a "
          "leader.")  # fmt: skip
    fig.subplots_adjust(left=0.08, right=0.98, top=0.74, bottom=0.3, wspace=0.12)
    return fig


MONTHS = ("J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D")


def season(tables: Tables, meta: Mapping):
    bf = [r for r in tables.get("bf_season_month", []) if r["index"] is not None]
    vac = [r for r in tables.get("sssb_season_vacancies", []) if r["median_ratio"] is not None]
    sssb = [r for r in tables.get("sssb_level_month_type", [])
            if (r["source"], r["measure"]) == ("sssb-stats", "leader_before")
            and r["type"] in MAIN_TYPES and r["median"] is not None]  # fmt: skip
    if not (bf or vac or sssb):
        return None
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.9))
    ax = axes[0]
    for type_, color in zip(MAIN_TYPES, PALETTE, strict=False):
        pts = sorted((int(r["month"][5:]), r["median"], r["n"]) for r in sssb if r["type"] == type_)
        if pts:
            xs, ys, ns = zip(*pts, strict=True)
            ax.plot(xs, ys, "-o", color=color, lw=1.4, ms=3,
                    label=f"{type_} (n = {_n(sum(ns))})")  # fmt: skip
    ax.set_xticks(range(6, 13), MONTHS[5:])
    ax.set_ylim(bottom=0)
    ax.set_ylabel("leader's queue days (median)")
    ax.set_title("SSSB 2026, by deadline month")
    ax.legend(fontsize=7, loc="upper left")
    ax = axes[1]
    if vac:
        ax.bar([r["month"] for r in vac], [r["median_ratio"] for r in vac], color=BLUE, alpha=0.8)
        ax.axhline(1, color=GREY, lw=0.8)
    ax.set_xticks(range(1, 13), MONTHS)
    ax.set_ylabel("vacant ÷ the year's typical month")
    years = max((r["years"] for r in vac), default=0)
    ax.set_title(f"SSSB vacancies 2007–2026\n(n = {_n(sum(r['captures'] for r in vac))} "
                 f"captures, up to {years} years a month)", fontsize=9)  # fmt: skip
    ax.grid(axis="x", visible=False)
    ax = axes[2]
    span = ""
    for type_, color in zip(BF_TYPES, PALETTE, strict=False):
        rows = sorted((r for r in bf if r["type"] == type_), key=lambda r: r["month"])
        if rows:
            span = rows[0]["years"]
            n = _n(sum(r["n"] for r in rows))
            ax.plot([r["month"] for r in rows], [r["index"] for r in rows], "-o", color=color,
                    lw=1.4, ms=3, label=f"{type_} (n = {n})")  # fmt: skip
    ax.set_xticks(range(1, 13), MONTHS)
    ax.set_ylim(bottom=0)
    ax.set_ylabel("tenant's queue years (median)")
    ax.set_title(f"Bostadsförmedlingen {span}\n(let year and area group held constant)",
                 fontsize=9)  # fmt: skip
    ax.legend(fontsize=7, loc="lower left")
    _head(fig, "Season: does the month matter?",
          "Left: one year of data, so month and trend are mixed. Middle: SSSB's own count of "
          "vacant flats and rooms (supply, not queue days). Right: month medians at fixed "
          "weights of let year × area group.")  # fmt: skip
    fig.subplots_adjust(left=0.06, right=0.98, top=0.78, bottom=0.1, wspace=0.28)
    return fig


def within_listing(tables: Tables, meta: Mapping):
    rows = [r for r in tables.get("sssb_within_listing", []) if r.get("set", "all") == "all"]
    order = ["first", 72, 48, 24, 6, 1]
    types = [t for t in (*MAIN_TYPES, "Alla") if any(r["type"] == t and r["n"] for r in rows)]
    if not types:
        return None
    fig, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9))
    labels = ["first\nleader", "72 h", "48 h", "24 h", "6 h", "1 h"]
    for type_, color in zip(types, (*PALETTE[:3], GREY), strict=False):
        part = {r["hours_before"]: r for r in rows if r["type"] == type_}
        shown = [h for h in order if h in part and part[h]["median_gap"] is not None]
        pts = [(order.index(h), part[h]) for h in shown if part[h]["n"] >= 5]
        if not pts:
            continue
        xs = [i for i, _ in pts]
        n = part[1]["listings"] if 1 in part else 0
        left.plot(xs, [r["median_gap"] for _, r in pts], "-o", color=color, lw=1.4, ms=3,
                  label=f"{type_} (n = {_n(n)})")  # fmt: skip
        right.plot(xs, [100 * r["overtaken"] / r["n"] for _, r in pts], "-o", color=color, lw=1.4,
                   ms=3)  # fmt: skip
    for ax in (left, right):
        ax.set_xticks(range(len(order)), labels)
        ax.set_ylim(bottom=0)
        ax.set_xlabel("when the leader was looked at (before the deadline)")
    left.set_ylabel("final − then (days, median)")
    left.set_title("How far the final leader lies above the one seen then")
    left.legend(fontsize=7)
    right.set_ylabel("% of listings")
    right.set_title("Share where someone with more days surely applied later (at least)")
    _head(fig, "SSSB 2026: the leader you see is not the final one until the last hours",
          "sssb-stats' hourly samples, listings with a final sample within 1 h of the "
          "deadline (n = listings). A gap larger than the nights left means a new "
          "leader.")  # fmt: skip
    fig.subplots_adjust(left=0.07, right=0.98, top=0.78, bottom=0.17, wspace=0.25)
    return fig


def routes(tables: Tables, meta: Mapping):
    rows = [r for r in tables.get("routes", []) if r["median_years"] is not None]
    if not rows:
        return None
    rows = sorted(rows, key=lambda r: r["median_years"])
    fig, ax = plt.subplots(figsize=(8, 0.32 * len(rows) + 1.6))
    colors = {"SSSB": BLUE, "Bostadsförmedlingen": ORANGE, "Förvaltaren": GREEN}
    for y, r in enumerate(rows):
        color = colors.get(r["provider"], GREY)
        if r["p25_years"] is not None:
            ax.plot([r["p25_years"], r["p75_years"]], [y, y], color=color, lw=5, alpha=0.35,
                    solid_capstyle="butt")  # fmt: skip
        ax.plot([r["median_years"]], [y], "o" if r["p25_years"] is not None else "D",
                color=color, ms=5)  # fmt: skip
        end = r["p75_years"] if r["p75_years"] is not None else r["median_years"]
        ax.annotate(f"n = {_n(r['n'])}", (end, y), xytext=(5, 0), textcoords="offset points",
                    va="center", fontsize=7.5, color=color)  # fmt: skip
    short = {"Bostadsförmedlingen": "BF", "Förvaltaren": "FV"}
    ax.set_yticks(range(len(rows)), [f"{short.get(r['provider'], r['provider'])} · {r['route']}"
                                     for r in rows])  # fmt: skip
    ax.set_ylim(len(rows) - 0.4, -0.6)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("years of queueing")
    _head(fig, "Routes compared: queue time of those who got a home, in years",
          "SSSB: leader's days, Jun–Dec 2026. BF: tenants let in the last full year.\nFV: mean "
          "points of 2025's contracts (◆, no spread), 1 point a day. Dot = median, bar = middle "
          "half; n = lettings.")  # fmt: skip
    fig.subplots_adjust(left=0.24, right=0.96, top=1 - 1.0 / (0.32 * len(rows) + 1.6),
                        bottom=0.6 / (0.32 * len(rows) + 1.6))  # fmt: skip
    return fig


# --- session D: what makes a listing cheaper ---------------------------------------------------


def _forest(ax, rows: Sequence[Mapping], unit: str) -> None:
    """A row per test: the effect as a dot, its 95 % interval as a line, n written after it."""
    for y, r in enumerate(rows):
        color = r.get("color", BLUE)
        ax.plot([r["lo"], r["hi"]], [y, y], color=color, lw=2, solid_capstyle="butt")
        ax.plot([r["effect"]], [y], "o", color=color, ms=5)
        ax.annotate(f"n = {_n(r['n_yes'])} with, {_n(r['n_no'])} without", (r["hi"], y),
                    xytext=(5, 0), textcoords="offset points", va="center", fontsize=7.5,
                    color=color)  # fmt: skip
    ax.axvline(0, color=GREY, lw=0.8)
    ax.set_yticks(range(len(rows)), [r["label"] for r in rows])
    ax.set_ylim(len(rows) - 0.4, -0.6)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel(unit)
    lo, hi = min(r["lo"] for r in rows), max(r["hi"] for r in rows)
    pad = (hi - lo) * 0.08 or 1
    ax.set_xlim(min(lo, 0) - pad, max(hi, 0) + (hi - lo) * 0.55 + pad)


def _effect(r: Mapping, label: str, scale: float = 1.0, color: str = BLUE) -> dict | None:
    if r.get("effect") is None:
        return None
    return {"label": label, "effect": r["effect"] * scale, "lo": r["ci_low"] * scale,
            "hi": r["ci_high"] * scale, "n_yes": r["n_yes"], "n_no": r["n_no"],
            "color": color}  # fmt: skip


def d_ground_floor(tables: Tables, meta: Mapping):
    confirm = {r["id"]: r for r in tables.get("d_confirm", [])}
    if not confirm:
        return None
    explore = [r for r in tables.get("d_explore", []) if r["population"] == "1 rum & pentry"
               and r["feature"] == "ground" and r["outcome"] == "days"]  # fmt: skip
    rows = [
        _effect(explore[0], "sssb-stats 2026, explore set\n(where the lead was found)", color=GREY)
        if explore else None,
        _effect(confirm.get("H1", {}), "sssb-stats 2026, confirm set\n(seen before)", color=GREY),
        _effect(confirm.get("S1", {}), "SSSB archive 2007–2025\n1 rum & pentry"),
        _effect(confirm.get("S2", {}), "BF 2010–2025, student flat,\n1 room (years × 365)",
                DAYS_PER_YEAR, ORANGE),
        _effect(confirm.get("S3", {}), "BF 2010–2025, ordinary rental,\n1 room (years × 365)",
                DAYS_PER_YEAR, ORANGE),
    ]  # fmt: skip
    rows = [r for r in rows if r]
    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(8, 0.62 * len(rows) + 1.7))
    _forest(ax, rows, "queue time with a ground-floor flat − without, same cell (days)")
    _head(fig, "Ground-floor student studios are won with less queue time",
          "Median within cells (area × type × month; archive: × year; BF: district × type × "
          "rooms × year), 95 % bootstrap interval.\nGrey: the sets the lead came from; blue and "
          "orange: independent data, pre-registered (d-hypotheses.md).")  # fmt: skip
    fig.subplots_adjust(left=0.3, right=0.97, top=1 - 0.75 / fig.get_figheight(),
                        bottom=0.55 / fig.get_figheight())  # fmt: skip
    return fig


def d_confirm(tables: Tables, meta: Mapping):
    rows = [r for r in tables.get("d_confirm", []) if r["set"] == "confirm"]
    if not rows:
        return None
    label = {"ground": "ground floor", "short_move_in": "move-in ≤ 14 days",
             "open_1": "open one day", "same_day_high": "busy closing day",
             "semester_start": "semester-start move-in"}  # fmt: skip
    panels = []
    for outcome, unit in (("days", "effect on the leader's days"),
                          ("applicants", "effect on applicants")):  # fmt: skip
        drawn = [
            _effect(r, f"{r['id']} · {r['population']}\n{label.get(r['feature'], r['feature'])}"
                    f" ({r['verdict']})", color=GREY if r["family"] == "seed" else BLUE)
            for r in rows if r["outcome"] == outcome
        ]  # fmt: skip
        drawn = [d for d in drawn if d]
        if drawn:
            panels.append((drawn, unit))
    if not panels:
        return None
    height = 0.62 * sum(len(d) for d, _ in panels) + 1.2 * len(panels) + 1.2
    fig, axes = plt.subplots(len(panels), 1, figsize=(8, height),
                             height_ratios=[len(d) for d, _ in panels])  # fmt: skip
    for ax, (drawn, unit) in zip(axes if len(panels) > 1 else [axes], panels, strict=True):
        _forest(ax, drawn, unit)
    untestable = [r["id"] for r in rows if r["effect"] is None]
    _head(fig, "SSSB, confirm set (40 % of units, read once): every pre-registered test",
          "Median within cells (area × type × deadline month), 95 % bootstrap interval.\nGrey: "
          "seeds found on all the data before the split. Not testable (too few listings): "
          f"{', '.join(untestable) or 'none'}.")  # fmt: skip
    fig.subplots_adjust(left=0.37, right=0.97, top=1 - 0.75 / height, bottom=0.55 / height,
                        hspace=0.55)  # fmt: skip
    return fig


FIGURES: dict[str, Callable] = {
    "sssb_level_type": sssb_level_type,
    "sssb_level_area": sssb_level_area,
    "sssb_trend_area_avg": sssb_trend_area_avg,
    "sssb_trend_capture": sssb_trend_capture,
    "bf_trend": bf_trend,
    "bf_level": bf_level,
    "fv_trend": fv_trend,
    "validity_diff": validity_diff,
    "season": season,
    "within_listing": within_listing,
    "routes": routes,
    "d_ground_floor": d_ground_floor,
    "d_confirm": d_confirm,
}


def draw_all(tables: Tables, out: pathlib.Path, meta: Mapping | None = None) -> list[str]:
    """Draw every figure whose table has data; returns the names written."""
    out.mkdir(parents=True, exist_ok=True)
    drawn = []
    with plt.rc_context(RC):
        for name, draw in FIGURES.items():
            fig = draw(tables, meta or {})
            if fig is None:
                continue
            fig.savefig(out / f"{name}.svg", format="svg", metadata={"Date": None})
            plt.close(fig)
            drawn.append(name)
    return drawn
