"""history-analysis session B: season, within-listing growth, relisting and routes."""

import csv
import pathlib

import pytest

from research.analysis import agg, build_report
from research.history import bf_perflat
from tests.test_analysis_build import pick, table, world  # noqa: F401  (world is a fixture)

# --- pure functions ----------------------------------------------------------------------------


def test_bf_area_group():
    assert agg.bf_area_group("Stockholm", "Vasastaden") == "Stockholm innerstad"
    assert agg.bf_area_group("Stockholm", "Södra Hammarbyhamnen") == "Stockholm innerstad"
    assert agg.bf_area_group("Stockholm", "Rinkeby") == "Stockholm ytterstad"
    assert agg.bf_area_group("Solna", "Råsunda") == "Övriga kommuner"


def test_calendar_days_count_stockholm_dates():
    # 23:30 UTC on 1 Dec is already 2 Dec in Stockholm
    assert agg.calendar_days("2026-12-01T23:30:00+00:00", "2026-12-04T10:00") == 2
    assert agg.calendar_days("2026-12-04T09:00:00+01:00", "2026-12-04T10:00") == 0


def test_leader_gaps_take_the_last_sample_before_each_cutoff():
    listing = {
        "type": "Rum i korridor",
        "deadline": "2026-12-04T10:00",
        "final_days": 150,
        "samples": [
            ("2026-12-01T11:00:00+01:00", 0, 0),
            ("2026-12-01T12:00:00+01:00", 80, 2),
            ("2026-12-03T09:00:00+01:00", 82, 3),
            ("2026-12-04T09:59:00+01:00", 150, 4),
        ],
    }
    aged = {**listing, "final_days": 84, "samples": [("2026-12-01T12:00:00+01:00", 81, 1)]}
    gaps = agg.leader_gaps([listing, aged], hours=(72, 70.5, 24, 1))
    at = {(g["listing"], g["hours_before"]): g for g in gaps}
    assert (0, 72) not in at  # not listed yet 72 h before
    assert at[(0, 70.5)]["leader"] is False  # 11:30 on 1 Dec: listed, nobody had applied by then
    assert (at[(0, 24)]["gap"], at[(0, 24)]["outcome"]) == (68, "overtaken")
    assert at[(0, 1)]["gap"] == 68  # the 09:59 sample is after the 1 h cutoff
    # the same leader three nights older: 81 → 84 is ageing, not a new leader
    assert (at[(1, 24)]["gap"], at[(1, 24)]["outcome"]) == (3, "same leader")
    firsts = agg.leader_gaps([listing], hours=(), first=True)
    assert [(g["hours_before"], g["gap"]) for g in firsts] == [("first", 70)]  # 80 → 150
    fell = agg.leader_gaps([{**aged, "final_days": 70}], hours=(24,))
    assert fell[0]["outcome"] == "fell"


def test_relistings_within_a_window_and_only_when_it_can_be_seen():
    rows = [
        {"objekt_nr": "X", "published": "2026-07-01", "deadline": "2026-07-05T10:00",
         "type": "Rum i korridor", "final_days": 300},
        {"objekt_nr": "X", "published": "2026-07-20", "deadline": "2026-07-24T10:00",
         "type": "Rum i korridor", "final_days": 100},
        {"objekt_nr": "Y", "published": "2026-07-01", "deadline": "2026-07-05T10:00",
         "type": "Rum i korridor", "final_days": 200},
        {"objekt_nr": "Y", "published": "2026-09-30", "deadline": "2026-10-04T10:00",
         "type": "Rum i korridor", "final_days": 250},
    ]  # fmt: skip
    out = agg.relistings(rows, data_end="2026-08-10", window_days=30)
    assert [(r["objekt_nr"], r["published"]) for r in out] == [
        ("X", "2026-07-01"),
        ("Y", "2026-07-01"),
    ]  # the other two closed too late to see a relisting within 30 days
    x, y = out
    assert (x["relisted"], x["days_to_relist"], x["final_days"], x["relist_final_days"]) == (
        True, 15, 300, 100,
    )  # fmt: skip
    assert (y["relisted"], y["days_to_relist"], y["relist_final_days"]) == (False, None, None)


def test_status_line_against_the_leader():
    assert agg.status_vs_leader(150, 150, 4) == "same"
    assert agg.status_vs_leader(150, 151, 4) == "higher"
    assert agg.status_vs_leader(150, 120, 4) == "lower by 1–30"
    assert agg.status_vs_leader(150, 119, 4) == "lower by more than 30"
    assert agg.status_vs_leader(150, None, 0) == "nobody booked"
    assert agg.status_vs_leader(None, None, 0) is None  # nobody applied: nothing to compare
    assert agg.status_vs_leader(150, None, None) is None  # the line was never read


# --- BF monthly aggregate (outside git → committed cells) --------------------------------------


def test_bf_month_aggregate_has_no_address_and_hides_small_cells(tmp_path):
    src = tmp_path / "perflat.csv"
    rows = [
        f"2025,0,1,{i},Stockholm,Vasastaden,Hemliga gatan {i},1,25,2,5000,Hyresrätt,"
        f"2015-01-01,{10 + i},2025-07-{i + 1:02d}"
        for i in range(10)
    ]
    rows += [  # six flats: with n < 10 the quartiles would be single flats' values
        f"2025,0,1,9{i},Solna,Råsunda,Hemliga gatan 9,1,25,2,5000,Hyresrätt,2015-01-01,"
        f"9.8765{i},2025-07-03"
        for i in range(6)
    ]
    src.write_text(",".join(bf_perflat.FIELDS) + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    out = tmp_path / "month.csv"
    assert bf_perflat.aggregate_month(src, out) == 2
    text = out.read_text(encoding="utf-8")
    assert "Hemliga" not in text and "9.87654" not in text
    with open(out, encoding="utf-8", newline="") as f:
        cells = list(csv.DictReader(f))
    inner = pick(cells, area_group="Stockholm innerstad")
    assert (inner["let_year"], inner["let_month"], inner["n"], inner["median_years"]) == (
        "2025", "7", "10", "14.5",
    )  # fmt: skip
    other = pick(cells, area_group="Övriga kommuner")
    assert (other["n"], other["median_years"]) == ("6", "")


# --- the build -------------------------------------------------------------------------------


def add_snapshots(root: pathlib.Path) -> None:
    """Hourly samples for five of the made-up sssb-stats listings (see make_stats)."""
    d = root / "data" / "snapshots"
    d.mkdir(parents=True)
    rows = ["ts,listing_key,kodagar,antal_sokande"]
    finals = {2: 120, 3: 130, 4: 140, 5: 150}
    for i, final in finals.items():
        key = f"1000-0000-{i:03d}__2026-12-01"
        early, late = (final - 3, final - 1) if i < 4 else (50, 51)  # 4 and 5: a new leader
        rows += [
            f"2026-12-01T11:00:00+01:00,{key},0,0",
            f"2026-12-01T12:00:00+01:00,{key},{early},2",
            f"2026-12-03T09:00:00+01:00,{key},{late},3",
            f"2026-12-04T09:58:00+01:00,{key},{final},4",
        ]
    rows += [
        "2026-07-05T09:00:00+02:00,1000-0000-000__2026-07-01,299,2",
        "2026-07-03T09:00:00+02:00,1000-0000-001__2026-07-01,0,0",
    ]
    (d / "2026-12.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")


@pytest.fixture
def built(world, tmp_path):  # noqa: F811
    add_snapshots(world["sssb_stats"])
    build_report.build(out=tmp_path / "out", figures=False, **world)
    return tmp_path / "out"


def test_bf_season_holds_year_and_area_constant(built):
    rows = table(built, "bf_season_month")
    rent = [r for r in rows if r["type"] == "Hyresrätt"]
    assert [r["month"] for r in rent] == [str(m) for m in range(1, 13)]
    jan, jul = rent[0], rent[6]
    # 2024 and 2025 only: 2009 is before 2010 and 2026 is the year still running
    assert (jan["index"], jul["index"], jan["cells"]) == ("7", "8", "4")
    assert (jan["n"], jul["n"]) == ("40", "80")
    assert (jan["share"], jul["share"]) == ("0.0667", "0.1333")
    assert not [r for r in rows if r["type"] == "Kollektivbostad"]


def test_sssb_vacancies_by_month_against_the_years_own_level(built):
    rows = table(built, "sssb_season_vacancies")
    jul = pick(rows, month="7")
    assert (jul["years"], jul["median_ratio"], jul["median_vacant"]) == ("1", "2", "20")
    assert pick(rows, month="1")["median_ratio"] == "1"
    assert pick(rows, month="1")["captures"] == "2"  # 2010 counts as a capture, not as a year


def test_sssb_within_listing_gaps(built):
    rows = table(built, "sssb_within_listing")
    day = pick(rows, set="all", type="Rum i korridor", hours_before="24")
    assert (day["listings"], day["n"], day["median_gap"]) == ("9", "5", "1")
    assert (day["overtaken"], day["same_leader"], day["fell"]) == ("2", "3", "0")
    week = pick(rows, set="all", type="Rum i korridor", hours_before="72")
    assert (week["n"], week["no_leader"], week["median_gap"]) == ("0", "1", "")
    assert week["overtaken"] == ""  # under five with a leader: no outcome counts
    assert pick(rows, set="all", type="Alla", hours_before="24")["n"] == "5"
    first = pick(rows, set="all", type="Rum i korridor", hours_before="first")
    # 117, 127, 50, 50 and 299 first seen; 120 … 150 and 300 at the end
    assert (first["n"], first["median_gap"], first["overtaken"]) == ("5", "3", "2")


def test_own_growth_from_first_leader_to_final(built):
    rows = table(built, "sssb_growth_own")
    room = pick(rows, type="Rum i korridor")
    assert (room["n"], room["median"], room["overtaken"]) == ("6", "60", "6")
    pentry = pick(rows, type="1 rum & pentry")
    assert (pentry["n"], pentry["overtaken"]) == ("2", "")  # under five: n only


def test_relisting_and_status_tables(built):
    relist = table(built, "sssb_relisting")
    assert {r["type"] for r in relist} >= {"Alla"}
    status = pick(table(built, "sssb_status_vs_leader"), type="Alla")
    assert (status["n"], status["same"], status["lower by more than 30"]) == ("11", "11", "0")


def test_routes_in_years(built):
    rows = table(built, "routes")
    room = pick(rows, provider="SSSB", route="Rum i korridor")
    assert (room["n"], room["median_years"]) == ("11", "0.41")  # 150 days
    student = pick(rows, provider="Bostadsförmedlingen", route="Studentlägenhet")
    assert (student["period"], student["n"], student["median_years"]) == ("2025", "6", "4")
    fv = pick(rows, provider="Förvaltaren", route="Alla storlekar")
    # 5 × 5,000 and 4 × 9,000 points, at one point a day
    assert (fv["n"], fv["median_years"]) == ("9", "18.56")
    assert fv["measure"] == "mean points ÷ 365.2425 (1 point a day)"


def test_sssb_open_days(built):
    rows = table(built, "sssb_open_days")
    # deadline date − publication date over the 14 made-up closed listings
    assert {r["days_open"]: r["n"] for r in rows} == {"3": "8", "4": "1", "5": "5"}


def test_session_b_figures_state_n(world, tmp_path):  # noqa: F811
    pytest.importorskip("matplotlib")
    add_snapshots(world["sssb_stats"])
    done = build_report.build(out=tmp_path / "out", **world)
    assert {"season", "within_listing", "routes"} <= set(done["figures"])
    for name in ("season", "within_listing", "routes"):
        assert "n = " in (tmp_path / "out" / "figures" / f"{name}.svg").read_text(encoding="utf-8")
