"""history-analysis session A: the pure aggregation functions (made-up values only)."""

from datetime import date

import pytest

from research.analysis import agg


def obs(listing_id, seen_at, top_days, applicants, published="2026-12-01", **extra):
    return {
        "listing_id": listing_id, "seen_at": seen_at, "top_days": top_days,
        "applicants": applicants, "published": published, "area": "Testberget",
        "type": "Rum i korridor", **extra,
    }  # fmt: skip


def period(listing_id, first_seen, removed_at):
    return {"listing_id": listing_id, "first_seen": first_seen, "removed_at": removed_at}


# --- quantiles and small cells -------------------------------------------------------------


def test_quantile_interpolates_linearly():
    assert agg.quantile([10, 20, 30, 40], 0.5) == 25
    assert agg.quantile([10, 20, 30, 40], 0.25) == 17.5
    assert agg.quantile([40, 10, 30, 20], 0.75) == 32.5
    assert agg.quantile([7], 0.25) == 7


def test_quantile_of_nothing_is_an_error():
    with pytest.raises(ValueError):
        agg.quantile([], 0.5)


def test_summarise_gives_median_quartiles_and_n_per_group():
    rows = [{"type": "A", "days": d} for d in (100, 200, 300, 400, 500)]
    rows += [{"type": "B", "days": d} for d in (10, 20, 30, 40, 50, 60)]
    assert agg.summarise(rows, ["type"], "days") == [
        {"type": "A", "n": 5, "median": 300, "p25": 200, "p75": 400},
        {"type": "B", "n": 6, "median": 35, "p25": 22.5, "p75": 47.5},
    ]


def test_summarise_keeps_only_n_for_a_cell_under_five():
    rows = [{"type": "A", "days": d} for d in (100, 200, 300, 400)]
    assert agg.summarise(rows, ["type"], "days") == [
        {"type": "A", "n": 4, "median": None, "p25": None, "p75": None}
    ]


def test_summarise_skips_rows_without_a_value():
    rows = [{"type": "A", "days": d} for d in (1, 2, 3, 4, 5, None)]
    assert agg.summarise(rows, ["type"], "days")[0]["n"] == 5


def test_summarise_with_no_keys_is_one_row_for_everything():
    rows = [{"days": d} for d in (1, 2, 3, 4, 5)]
    assert agg.summarise(rows, [], "days") == [{"n": 5, "median": 3, "p25": 2, "p75": 4}]


# --- winning days: the last observation of each listing period -----------------------------


def test_winning_days_are_the_last_observation_before_the_removal():
    periods = [period("A", "2026-12-01T10:07:00+00:00", "2026-12-04T09:07:00+00:00")]
    observations = [
        obs("A", "2026-12-01T10:07:00+00:00", None, 0),
        obs("A", "2026-12-02T08:07:00+00:00", 120, 1),
        obs("A", "2026-12-04T08:37:00+00:00", 431, 6),
    ]
    (p,) = agg.listing_periods(periods, observations)
    assert p["final_days"] == 431
    assert p["final_applicants"] == 6
    assert p["final_seen_at"] == "2026-12-04T08:37:00+00:00"
    assert p["first_days"] == 120
    assert p["ended_at"] == "2026-12-04T09:07:00+00:00"
    assert p["ended_before"] == "2026-12-04T09:07:00+00:00"
    assert p["closed"] is True
    assert p["area"] == "Testberget"


def test_winning_days_are_the_last_value_even_when_the_leader_left():
    periods = [period("A", "2026-12-01T10:07:00+00:00", "2026-12-04T09:07:00+00:00")]
    observations = [
        obs("A", "2026-12-01T10:07:00+00:00", 1500, 3),
        obs("A", "2026-12-04T08:37:00+00:00", 212, 2),  # the leader withdrew
    ]
    (p,) = agg.listing_periods(periods, observations)
    assert (p["final_days"], p["first_days"]) == (212, 1500)
    assert agg.growth(p["first_days"], p["final_days"]) == -1288


def test_a_relisting_is_two_periods_each_with_its_own_final_value():
    periods = [
        period("A", "2026-12-01T10:07:00+00:00", "2026-12-04T09:07:00+00:00"),
        period("A", "2026-12-08T10:07:00+00:00", "2026-12-11T09:07:00+00:00"),
    ]
    observations = [
        obs("A", "2026-12-01T10:07:00+00:00", 900, 3),
        obs("A", "2026-12-08T10:07:00+00:00", 80, 1, published="2026-12-08"),
        obs("A", "2026-12-10T10:07:00+00:00", 210, 4, published="2026-12-08"),
    ]
    first, second = agg.listing_periods(periods, observations)
    assert (first["final_days"], first["published"]) == (900, "2026-12-01")
    assert (second["final_days"], second["published"]) == (210, "2026-12-08")


def test_a_new_publication_date_inside_one_period_splits_it():
    # relisted at once: the feed never showed the listing as gone
    periods = [period("A", "2026-12-01T10:07:00+00:00", "2026-12-11T09:07:00+00:00")]
    observations = [
        obs("A", "2026-12-01T10:07:00+00:00", 500, 2),
        obs("A", "2026-12-04T08:37:00+00:00", 640, 5),
        obs("A", "2026-12-04T09:07:00+00:00", None, 0, published="2026-12-04"),
        obs("A", "2026-12-10T22:07:00+00:00", 95, 2, published="2026-12-04"),
    ]
    first, second = agg.listing_periods(periods, observations)
    assert first["final_days"] == 640
    assert first["ended_at"] is None  # no removal was recorded: when it closed is unknown
    assert first["ended_before"] == "2026-12-04T09:07:00+00:00"  # the relisting's first sighting
    assert first["closed"] is True
    assert second["final_days"] == 95
    assert second["first_seen"] == "2026-12-04T09:07:00+00:00"
    assert second["ended_at"] == "2026-12-11T09:07:00+00:00"


def test_an_open_period_is_not_closed_and_nobody_applying_gives_no_days():
    periods = [period("A", "2026-12-01T10:07:00+00:00", None)]
    observations = [obs("A", "2026-12-01T10:07:00+00:00", None, 0)]
    (p,) = agg.listing_periods(periods, observations)
    assert p["closed"] is False
    assert p["final_days"] is None
    assert p["first_days"] is None


def test_zero_queue_days_is_a_real_leader():
    periods = [period("A", "2026-12-01T10:07:00+00:00", "2026-12-04T09:07:00+00:00")]
    observations = [obs("A", "2026-12-01T10:07:00+00:00", 0, 1)]
    (p,) = agg.listing_periods(periods, observations)
    assert (p["final_days"], p["first_days"]) == (0, 0)


def test_growth_from_first_to_final():
    assert agg.growth(120, 431) == 311
    assert agg.growth(0, 0) == 0
    assert agg.growth(None, 431) is None
    assert agg.growth(120, None) is None


# --- time ------------------------------------------------------------------------------------


def test_hours_before_reads_the_deadline_as_stockholm_time():
    # 16:00 CET = 15:00 UTC
    assert agg.hours_before("2026-12-07T16:00", "2026-12-07T14:37:00+00:00") == pytest.approx(
        23 / 60
    )
    # 10:00 CEST = 08:00 UTC; a sample after the deadline is negative
    assert agg.hours_before("2026-06-15T10:00", "2026-06-15T09:00:00+00:00") == -1.0
    assert agg.hours_before("2026-06-15T10:00", "2026-06-15T09:30:00+02:00") == 0.5


def test_hours_before_counts_the_extra_hour_when_summer_time_ends():
    # 22:00 CEST on 24 Oct to 10:00 CET on 25 Oct 2026 is 13 hours, not 12
    assert agg.hours_before("2026-10-25T10:00", "2026-10-24T22:00") == 13.0


def test_month_is_counted_in_stockholm_time():
    assert agg.stockholm_month("2026-11-30T22:59:59+00:00") == "2026-11"
    assert agg.stockholm_month("2026-11-30T23:00:00+00:00") == "2026-12"  # midnight CET
    assert agg.stockholm_month("2026-06-30T22:00:00+00:00") == "2026-07"  # midnight CEST
    assert agg.stockholm_month("2026-07-01T00:30") == "2026-07"  # naive = Stockholm time


def test_day_is_counted_in_stockholm_time():
    assert agg.stockholm_date("2026-11-30T23:00:00+00:00") == "2026-12-01"
    assert agg.stockholm_date("2026-12-04T10:00") == "2026-12-04"
    assert agg.stockholm_date("2026-06-01") == "2026-06-01"


def test_bf_queue_years_between_queue_start_and_a_later_date():
    assert agg.queue_years(date(2020, 1, 1), date(2021, 1, 1)) == pytest.approx(366 / 365.2425)
    assert agg.queue_years("2016-06-15", "2026-06-15") == pytest.approx(3652 / 365.2425)
    assert agg.queue_years("2026-06-15", "2026-06-15") == 0


# --- names -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Rum i korridor", "Rum i korridor"),
        ("Enkelrum, (rum i korridor)", "Rum i korridor"),
        ("Room in corridor", "Rum i korridor"),
        ("Single room, (room in corridor)", "Rum i korridor"),
        ("Ett rum med pentry", "1 rum & pentry"),
        ("Lägenhet 1 rum & pentry", "1 rum & pentry"),
        ("1 room w. kitchenette", "1 rum & pentry"),
        ("1 room with kitchenette", "1 rum & pentry"),
        ("Lägenhet 1 rum & kök", "1 rum & kök"),
        ("1 room & kitchen", "1 rum & kök"),
        ("Lägenhet 2 rum & pentry", "2 rum & pentry"),
        ("2 rooms & kitchenett", "2 rum & pentry"),
        ("Apartment 2 rooms & kitchenette", "2 rum & pentry"),
        ("Apartment, 2 room & kitchen", "2 rum & kök"),
        ("Lägenhet 3 rum & kök", "3 rum & kök"),
        ("4 rooms & kitchen", "4 rum & kök"),
        ("Rum i kollektivlägenhet(12 mån)", "Rum i kollektiv"),
        ("Room in collective housing", "Rum i kollektiv"),
        ("Rum i dubblett, dubblettlght", "1 rum i dubblettlägenhet"),
        ("Room in twin apartment", "1 rum i dubblettlägenhet"),
        ("Ett rum utan pentry", "1 rum utan pentry"),
        ("1 room no kitchenette", "1 rum utan pentry"),
    ],
)
def test_sssb_type_names_from_twenty_years_map_to_todays(name, expected):
    assert agg.sssb_type(name) == expected


def test_an_unknown_sssb_type_is_an_error_not_a_silent_other():
    with pytest.raises(ValueError):
        agg.sssb_type("Slott med vallgrav")


def test_sssb_area_codes_map_to_area_names():
    assert agg.sssb_area("Kungsh") == "Kungshamra"
    assert agg.sssb_area("Lappis") == "Lappkärrsberget"
    assert agg.sssb_area("Nypone") == "Nyponet"
    assert agg.sssb_area("FORUM") == "Forum"
    assert agg.sssb_area("Pax") == "Pax"


# --- holding the mix constant ------------------------------------------------------------------


def test_fixed_mix_uses_only_cells_present_every_year_with_fixed_weights():
    cells = [
        {"year": 2024, "area": "X", "n": 10, "median": 4.0},
        {"year": 2025, "area": "X", "n": 30, "median": 5.0},
        {"year": 2024, "area": "Y", "n": 20, "median": 10.0},
        {"year": 2025, "area": "Y", "n": 20, "median": 12.0},
        {"year": 2025, "area": "Z", "n": 500, "median": 1.0},  # a new, easy area: left out
        {"year": 2024, "area": "W", "n": 3, "median": None},  # suppressed: left out
        {"year": 2025, "area": "W", "n": 9, "median": 2.0},
    ]
    out = agg.fixed_mix(cells, ["area"], "year", "median", "n")
    # weights: X 40, Y 40 over both years
    assert out == [
        {"year": 2024, "index": 7.0, "cells": 2, "n": 30, "n_all": 33},
        {"year": 2025, "index": 8.5, "cells": 2, "n": 50, "n_all": 559},
    ]


def test_fixed_mix_needs_every_named_year_not_only_the_years_that_happen_to_be_there():
    cells = [
        {"year": 2024, "area": "X", "n": 10, "median": 4.0},
        {"year": 2026, "area": "X", "n": 10, "median": 6.0},
    ]
    assert agg.fixed_mix(cells, ["area"], "year", "median", "n", years=[2024, 2025, 2026]) == []
    assert len(agg.fixed_mix(cells, ["area"], "year", "median", "n", years=[2024, 2026])) == 2
    only = agg.fixed_mix(cells, ["area"], "year", "median", "n", years=[2026])
    assert only == [{"year": 2026, "index": 6, "cells": 1, "n": 10, "n_all": 10}]


def test_summarise_rounds_once():
    # 4.215008 must not become 4.215 and then 4.21
    rows = [{"v": v} for v in (4.215008, 4.215008, 4.215008, 4.215008, 4.215008)]
    assert agg.summarise(rows, [], "v", digits=2)[0]["median"] == 4.22


def test_fixed_mix_with_no_common_cell_is_empty():
    cells = [
        {"year": 2024, "area": "X", "n": 10, "median": 4.0},
        {"year": 2025, "area": "Y", "n": 20, "median": 12.0},
    ]
    assert agg.fixed_mix(cells, ["area"], "year", "median", "n") == []


# --- validity: pairing our final values with another collector's -----------------------------


def test_pairs_share_a_key_and_fall_inside_our_window():
    ours = [
        {"key": "A", "after": "2026-12-04T08:37:00+00:00", "before": "2026-12-04T09:07:00+00:00",
         "days": 431},
        {"key": "A", "after": "2026-12-10T22:07:00+00:00", "before": "2026-12-11T09:07:00+00:00",
         "days": 210},
        {"key": "B", "after": "2026-12-04T08:37:00+00:00", "before": "2026-12-04T09:07:00+00:00",
         "days": 50},
    ]  # fmt: skip
    theirs = [
        {"key": "A", "at": "2026-12-11T09:19:00+00:00", "days": 209},
        {"key": "A", "at": "2026-12-04T09:19:00+00:00", "days": 431},  # 12 min after our removal
        {"key": "B", "at": "2026-11-20T09:19:00+00:00", "days": 77},  # another listing period
        {"key": "C", "at": "2026-12-04T09:19:00+00:00", "days": 1},
    ]
    pairs = agg.pair_window(ours, theirs, slack_hours=12)
    assert [(a["days"], b["days"]) for a, b in pairs] == [(431, 431), (210, 209)]
    assert agg.pair_window(ours, theirs, slack_hours=0.1) == []


def test_one_of_theirs_is_never_paired_twice():
    ours = [
        {"key": "A", "after": "2026-12-04T08:00:00+00:00", "before": "2026-12-04T09:07:00+00:00"},
        {"key": "A", "after": "2026-12-04T08:30:00+00:00", "before": "2026-12-04T10:07:00+00:00"},
    ]
    theirs = [{"key": "A", "at": "2026-12-04T09:19:00+00:00"}]
    assert len(agg.pair_window(ours, theirs, slack_hours=12)) == 1


def test_agreement_counts_identical_values_and_summarises_the_differences():
    diffs = [0, 0, 0, 1, 1, -2, 40, 0, 0, 0]
    assert agg.agreement(diffs) == {
        "n": 10, "identical": 6, "within_1": 8, "within_7": 9,
        "median_diff": 0, "p10_diff": -0.2, "p90_diff": 4.9,
    }  # fmt: skip


def test_agreement_under_five_pairs_gives_only_n():
    assert agg.agreement([0, 3]) == {
        "n": 2, "identical": None, "within_1": None, "within_7": None,
        "median_diff": None, "p10_diff": None, "p90_diff": None,
    }  # fmt: skip
