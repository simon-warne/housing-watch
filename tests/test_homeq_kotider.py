"""HomeQ "Kötider" page: parse the quarterly averages, keep a copy when the quarter changes."""

import csv
import gzip
import pathlib

import pytest

from research.history import homeq

FIX = pathlib.Path(__file__).parent / "fixtures" / "history"
LIVE = (FIX / "homeq-2026-12-12-kotider.html").read_text(encoding="utf-8")  # Q2 2026
OLD = (FIX / "homeq-2025-05-kotider.html").read_text(encoding="utf-8")  # Q1 2025 (Wayback)


def row(rows, region, rooms, kind):
    [r] = [r for r in rows if (r["region"], r["rooms"], r["kind"]) == (region, rooms, kind)]
    return r


def test_live_page_period_and_dates():
    page = homeq.parse(LIVE)
    assert page["period_start"] == "2026-04-01"
    assert page["period_end"] == "2026-06-30"
    assert page["updated"] == "2026-07-16"


def test_old_page_has_period_but_no_updated_date():
    page = homeq.parse(OLD)
    assert (page["period_start"], page["period_end"]) == ("2025-01-01", "2025-03-31")
    assert page["updated"] == ""


def test_live_stockholm_rows():
    rows = homeq.parse(LIVE)["rows"]
    r = row(rows, "Stockholms storstadsområde", "1", "succession")
    assert (r["points"], r["years"], r["delta_pct"]) == (1806, 4.9, 127.0)
    r = row(rows, "Stockholms storstadsområde", "2", "succession")
    assert r["delta_pct"] == -7.0  # U+2212 minus
    r = row(rows, "Stockholms storstadsområde", "1", "nyproduktion")
    assert (r["points"], r["years"]) == (635, 1.7)


def test_region_average_row_from_the_sentence():
    rows = homeq.parse(LIVE)["rows"]
    r = row(rows, "Stockholms storstadsområde", "all", "all")
    assert (r["points"], r["years"], r["delta_pct"]) == (1175, 3.2, 37.4)  # "1 175 köpoäng"
    r = row(rows, "Linköping", "all", "all")
    assert r["delta_pct"] == -10.4  # "minskning med 10,4 %"


def test_every_region_is_read():
    regions = {r["region"] for r in homeq.parse(LIVE)["rows"]}
    assert len(regions) == 22  # Sverige + 21 cities
    assert {"Sverige", "Stockholms storstadsområde", "Örebro kommun"} <= regions


def test_missing_values_are_empty_not_zero():
    rows = homeq.parse(OLD)["rows"]
    r = row(rows, "Borås kommun", "4", "nyproduktion")
    assert (r["points"], r["years"], r["delta_pct"]) == (None, None, None)
    r = row(rows, "Borås kommun", "4", "succession")
    assert (r["points"], r["delta_pct"]) == (842, 149.0)


def test_table_without_new_build_columns_gives_only_succession():
    rows = homeq.parse(LIVE)["rows"]
    kinds = {
        r["kind"] for r in rows if r["region"] == "Malmös storstadsområde" and r["rooms"] != "all"
    }
    assert kinds == {"succession"}


def test_page_without_tables_raises():
    with pytest.raises(homeq.ParseError):
        homeq.parse("<html><body>Sidan finns inte</body></html>")


def test_snapshot_saves_a_new_quarter_once(tmp_path):
    out = tmp_path / "homeq"
    assert homeq.snapshot(lambda: LIVE, out) == "new 2026-04-01..2026-06-30"
    csv_path = out / "homeq_kotider.csv"
    raw = out / "raw" / "kotider_2026-06-30.html.gz"
    assert gzip.decompress(raw.read_bytes()).decode("utf-8") == LIVE
    first = csv_path.read_text(encoding="utf-8")
    rows = list(csv.DictReader(first.splitlines()))
    assert {r["period_end"] for r in rows} == {"2026-06-30"}
    assert row(rows, "Stockholms storstadsområde", "1", "succession")["points"] == "1806"
    assert row(rows, "Borås kommun", "1", "nyproduktion")["points"] == ""

    assert homeq.snapshot(lambda: LIVE, out) == "unchanged 2026-04-01..2026-06-30"
    assert csv_path.read_text(encoding="utf-8") == first


def test_snapshot_appends_the_next_quarter(tmp_path):
    out = tmp_path / "homeq"
    homeq.snapshot(lambda: OLD, out)
    homeq.snapshot(lambda: LIVE, out)
    rows = list(csv.DictReader(open(out / "homeq_kotider.csv", encoding="utf-8")))
    assert [r["period_end"] for r in rows][0] == "2025-03-31"
    assert {r["period_end"] for r in rows} == {"2025-03-31", "2026-06-30"}
    assert len(list((out / "raw").iterdir())) == 2


def test_snapshot_writes_nothing_when_the_page_does_not_parse(tmp_path):
    out = tmp_path / "homeq"
    with pytest.raises(homeq.ParseError):
        homeq.snapshot(lambda: "<html></html>", out)
    assert not out.exists()
