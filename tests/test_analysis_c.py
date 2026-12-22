"""history-analysis session C: the referee's checks (docs/reports/history-analysis-review.md)."""

import pytest

from research.analysis import agg, build_report
from tests.test_analysis_b import add_snapshots
from tests.test_analysis_build import pick, table, world  # noqa: F401  (world is a fixture)

# --- pure functions ----------------------------------------------------------------------------


def test_nights_ahead_counts_every_night_a_day_could_still_be_added():
    # SSSB adds the day between about 00:00 and 03:00: a sample at 01:00 may still see that night's
    deadline = "2026-12-04T10:00"
    assert agg.nights_ahead("2026-12-03T01:00:00+01:00", deadline) == 2
    assert agg.calendar_days("2026-12-03T01:00:00+01:00", deadline) == 1  # the old count
    assert agg.nights_ahead("2026-12-03T09:00:00+01:00", deadline) == 1
    assert agg.nights_ahead("2026-12-04T09:00:00+01:00", deadline) == 0
    # 23:30 UTC on 1 Dec is 00:30 on 2 Dec in Stockholm: the nights of 2, 3 and 4 Dec are ahead
    assert agg.nights_ahead("2026-12-01T23:30:00+00:00", deadline) == 3
    # a deadline inside the night window may still get that night's day
    assert agg.nights_ahead("2026-12-03T09:00:00+01:00", "2026-12-04T01:00") == 1
    # summer time: 01:00 CEST on 3 Jul is still before that night's increment
    assert agg.nights_ahead("2026-07-02T23:00:00+00:00", "2026-07-04T10:00") == 2


def test_overtaken_is_a_lower_bound_also_for_samples_taken_after_midnight():
    listing = {
        "type": "Rum i korridor",
        "deadline": "2026-12-04T10:00",
        "final_days": 102,
        "samples": [("2026-12-03T01:00:00+01:00", 100, 3)],  # before that night's increment
    }
    (row,) = agg.leader_gaps([listing], hours=(24,))
    assert (row["gap"], row["outcome"], row["applicants"]) == (2, "same leader", 3)
    (row,) = agg.leader_gaps([{**listing, "final_days": 103}], hours=(24,))
    assert row["outcome"] == "overtaken"


def test_median_ci_is_reproducible_and_brackets_the_median():
    xs = list(range(1, 102))
    low, high = agg.median_ci(xs)
    assert (low, high) == agg.median_ci(xs)  # a fixed seed: the same bytes on every build
    assert low < 51 < high
    assert high - low < 30
    assert agg.median_ci([7] * 20) == (7, 7)


def test_summarise_adds_intervals_only_when_asked_and_only_for_shown_cells():
    rows = [{"t": "a", "v": v} for v in range(10)] + [{"t": "b", "v": 1}]
    plain = agg.summarise(rows, ["t"], "v")
    assert "ci_low" not in plain[0]
    a, b = agg.summarise(rows, ["t"], "v", ci=True)
    assert a["ci_low"] <= a["median"] <= a["ci_high"]
    assert (b["n"], b["ci_low"], b["ci_high"]) == (1, None, None)


def test_win_shares_count_listings_won_at_or_under_each_threshold():
    shares = agg.win_shares([50, 90, 90, 100, 200, 400, 800], (90, 180, 365))
    assert shares == {
        "n": 7,
        "exactly_90": 0.2857,
        "le_90": 0.4286,
        "le_180": 0.5714,
        "le_365": 0.7143,
    }
    small = agg.win_shares([90, 100], (90,))
    assert small == {"n": 2, "exactly_90": None, "le_90": None}


# --- the build -------------------------------------------------------------------------------


@pytest.fixture
def built(world, tmp_path):  # noqa: F811
    add_snapshots(world["sssb_stats"])
    build_report.build(out=tmp_path / "out", figures=False, **world)
    return tmp_path / "out"


def test_level_tables_carry_bootstrap_intervals(built):
    row = pick(
        table(built, "sssb_level_type"),
        source="sssb-stats", measure="leader_before", type="Rum i korridor",
    )  # fmt: skip
    assert float(row["ci_low"]) <= float(row["median"]) <= float(row["ci_high"])
    month = pick(
        table(built, "sssb_level_month_type"),
        source="sssb-stats", measure="leader_before", month="2026-07",
    )  # fmt: skip
    assert float(month["ci_low"]) <= 320 <= float(month["ci_high"])


def test_win_share_by_type_and_month(built):
    rows = table(built, "sssb_win_share")
    # 99, 109, 120, 130, 140, 150 (December) and 300 … 340 (July)
    room = pick(rows, period="Jul–Dec", type="Rum i korridor")  # the fixture has no June
    assert (room["n"], room["le_90"], room["le_120"], room["le_180"], room["le_365"]) == (
        "11", "0", "0.2727", "0.5455", "1",
    )  # fmt: skip
    july = pick(rows, period="2026-07", type="Rum i korridor")
    assert (july["n"], july["le_365"]) == ("5", "1")
    assert pick(rows, period="Jul–Dec", type="1 rum & pentry")["le_365"] == ""  # n = 2


def test_month_level_with_the_area_mix_held_constant(built):
    rows = table(built, "sssb_level_month_fixed_area")
    room = {r["month"]: r for r in rows if r["type"] == "Rum i korridor"}
    assert (room["2026-07"]["index"], room["2026-12"]["index"]) == ("320", "125")
    assert (room["2026-12"]["cells"], room["2026-12"]["n"]) == ("1", "6")


def test_status_line_against_the_leader_by_month(built):
    rows = table(built, "sssb_status_vs_leader_month")
    dec = pick(rows, measure="leader_before", month="2026-12")
    # six corridor rooms (one status 31 against 99, one 110 against 109) and one studio
    assert (dec["n"], dec["same"], dec["higher"], dec["lower by more than 30"]) == (
        "7", "5", "1", "1",
    )  # fmt: skip
    assert pick(rows, measure="leader_before_1h", month="2026-12")["same"] == "5"


def test_within_listing_balanced_panel_and_applicants(built):
    rows = table(built, "sssb_within_listing")
    full = pick(rows, set="all", type="Rum i korridor", hours_before="24")
    assert (full["n"], full["median_gap"], full["overtaken"]) == ("5", "1", "2")  # as before
    assert (full["median_applicants"], full["median_final_applicants"]) == ("3", "4")
    # only listings with a leader at 48, 24, 6 and 1 h: the four December ones
    panel = pick(rows, set="balanced", type="Rum i korridor", hours_before="24")
    assert (panel["listings"], panel["n"], panel["median_gap"]) == ("4", "4", "")
    assert not [r for r in rows if r["set"] == "balanced" and r["hours_before"] == "72"]


def test_archive_index_also_without_2026(built):
    rows = table(built, "sssb_trend_capture_fixed_mix")
    last = {r["variant"]: r for r in rows if r["period"].startswith("2023")}
    assert last["2007–2026"]["period"] == "2023–2026"
    assert (last["2007–2025"]["period"], last["2007–2025"]["index"]) == ("2023–2025", "102.5")


def test_fv_index_with_the_area_mix_held_constant(built):
    rows = table(built, "fv_trend_fixed_mix")
    # 2024 is incomplete and left out; Provby's two-room cell has 4 contracts, under five
    assert [(r["rooms"], r["year"], r["index"], r["cells"]) for r in rows] == [
        ("1", "2025", "5000", "1"),
    ]


def test_late_competition_ties_ageing_and_churn():
    listing = dict(
        deadline="2026-07-02T10:00",
        final_ts="2026-07-02T09:55",
        final_days=121,
        final_applicants=4,
        type="room",
        samples=[("2026-07-01T10:00", 90, 2), ("2026-07-01T10:01", 100, 1)],
    )
    (row,) = agg.late_competition([listing], [24])
    assert row["excess"] == 30
    assert row["net_share"] == 0.5
    assert row["decline"]
    assert row["hours"] == 24
    assert agg.late_competition([listing], [48]) == []
    assert agg.late_competition([{**listing, "final_days": None}], [24]) == []
    assert agg.late_competition([{**listing, "samples": [("2026-07-01T08:59", 90, 2)]}], [24]) == []
    assert agg.late_competition([{**listing, "final_ts": "2026-07-02T08:59"}], [24]) == []


def test_late_competition_keeps_a_falling_leader_and_zero_net_growth():
    listing = dict(
        deadline="2026-07-02T10:00",
        final_ts="2026-07-02T09:55",
        final_days=80,
        final_applicants=1,
        type="room",
        samples=[("2026-07-02T08:55", 90, 2)],
    )
    (row,) = agg.late_competition([listing], [1])
    assert row["excess"] == -10
    assert row["decline"] and row["net_share"] == 0


def test_margin_summary_separates_ties_and_resamples_whole_days():
    rows = [dict(day=i, excess=e, net_share=0.25) for i in range(5) for e in [29, 30, 31, 32]]
    assert agg.margin_summary(rows[:4], 30) == {"n": 4}
    summary = agg.margin_summary(rows, 30)
    assert summary["lost"] == 0.5 and summary["tied"] == 0.25
    summary = agg.margin_summary(rows, 0)
    assert summary["benchmark"] == 0.25
    assert summary["difference_ci"] == (0.75, 0.75)  # all exceed zero, every day
