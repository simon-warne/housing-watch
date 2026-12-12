"""history-research: parsing archived Bostadsförmedlingen pages (Wayback Machine)."""

import pathlib

import pytest

from research.history import bf_archive as bf

FIX = pathlib.Path(__file__).parent / "fixtures" / "history"


def read(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8", errors="replace")


def test_2016_let_listing_has_winner_queue_month():
    d = bf.parse_detail(read("bf-2016-09-23-details.html"))
    assert (d["address"], d["area"], d["municipality"]) == ("Grycksbovägen 38", "Svedmyra", None)
    assert d["tags"] == "Nyproduktion|Ungdom"
    assert (d["rooms"], d["size_m2"], d["rent"], d["floor"]) == (1, 34, 6336, 3)
    assert (d["published"], d["deadline"], d["move_in"]) == (
        "2016-03-14",
        "2016-03-20",
        "2016-12-01",
    )
    assert d["status"] == "let"
    assert (d["winner_queue_start"], d["winner_queue_precision"]) == ("2008-04-01", "month")
    assert d["flat_nr"] == "41010039" and d["n_flats"] == 1


def test_2014_closed_listing_has_no_winner():
    d = bf.parse_detail(read("bf-2014-07-16-details-closed.html"))
    assert (d["address"], d["area"], d["tags"]) == ("Vartoftagatan 47", "Södermalm", "Student")
    assert (d["rooms"], d["size_m2"], d["rent"], d["floor"]) == (1, 23, 4606, 5)
    assert (d["published"], d["deadline"], d["move_in"]) == (
        "2014-06-30",
        "2014-07-02",
        "2014-09-01",
    )
    assert d["status"] == "closed"
    assert d["winner_queue_start"] is None


def test_2022_layout_with_full_queue_date():
    d = bf.parse_detail(read("bf-2022-02-25-details.html"))
    assert (d["municipality"], d["area"], d["address"]) == ("Stockholm", "Alvik", "Lyckovägen 9")
    assert d["tags"] == "Kollektivhus"
    assert (d["rooms"], d["size_m2"], d["rent"], d["floor"]) == (1, 34, 4480, 1)
    assert (d["published"], d["move_in"], d["deadline"]) == ("2015-10-30", "2016-02-01", None)
    assert d["status"] == "let"
    assert (d["winner_queue_start"], d["winner_queue_precision"]) == ("2006-08-27", "day")
    assert d["flat_nr"] == "74200162"


def test_2022_ranges_and_several_flats():
    d = bf.parse_detail(read("bf-2022-07-10-details-range.html"))
    assert (d["municipality"], d["area"]) == ("Sundbyberg", "Ursvik")
    assert (d["rent"], d["rent_max"], d["size_m2"], d["size_m2_max"]) == (10150, 10410, 69, 73)
    assert (d["floor"], d["n_flats"]) == (0, 4)
    assert d["tags"] == "Bostadssnabben|Nyproduktion"


def test_not_a_listing_gives_none():
    assert bf.parse_detail("<html><body>Sidan kunde inte hittas</body></html>") is None


@pytest.mark.parametrize(
    "raw, want",
    [
        ("apr 2008", ("2008-04-01", "month")),
        ("maj 2013 ", ("2013-05-01", "month")),
        ("2006-08-27", ("2006-08-27", "day")),
        ("", (None, None)),
        ("okänd", (None, None)),
    ],
)
def test_queue_start(raw, want):
    assert bf.queue_start(raw) == want


@pytest.mark.parametrize("raw, want", [("BV", 0), ("3 tr", 3), ("5", 5), ("", None)])
def test_floor(raw, want):
    assert bf.floor(raw) == want


def test_status_open_when_no_marker_and_closed_on_du_kan_inte():
    base = "<h1>Gatan 1</h1><p>Hyra: 4000 kr/mån</p>"
    assert bf.parse_detail(base)["status"] == "open"
    closed = base + "<p>Du kan inte anmäla intresse på detta objekt</p>"
    assert bf.parse_detail(closed)["status"] == "closed"


def test_2021_list_rows():
    rows = bf.parse_list(read("bf-2021-08-25-alla.json"))
    assert len(rows) == 2
    a, b = rows
    assert (a["annons_id"], a["municipality"], a["area"], a["address"]) == (
        189238, "Haninge", "Handen", "Midgårdsvägen 11"
    )  # fmt: skip
    assert (a["rooms"], a["size_m2"], a["rent"], a["floor"]) == (2, 53, 7794, 2.5)
    assert (a["published"], a["deadline"], a["queue"]) == ("2021-08-25", "2021-08-26", "Bostadskön")
    assert a["tags"] == "Vanlig" and a["similar_q1_years"] is None
    assert (b["similar_q1_years"], b["similar_q3_years"]) == (12, 14)
    assert b["flat_id"] is None


def test_2026_list_with_umlaut_keys_and_ranges():
    rows = bf.parse_list(read("bf-2026-01-03-alla.json"))
    a, r = rows
    assert (a["flat_id"], a["annons_id"], a["rent"], a["rent_max"]) == (
        202507422,
        278897,
        19406,
        None,
    )
    assert a["tags"] == "Nyproduktion|Vanlig"
    assert (a["similar_q1_years"], a["similar_q3_years"]) == (2, 3)
    assert (r["rent"], r["rent_max"], r["size_m2"], r["size_m2_max"]) == (19212, 19212, 91, 91)
    assert (r["rooms"], r["n_flats"], r["floor"]) == (4, 5, None)


def test_list_not_json_raises():
    with pytest.raises(ValueError):
        bf.parse_list("<html>Wayback error</html>")


def test_let_last_month_rows_and_total():
    total, rows = bf.parse_let(read("bf-2023-03-08-senaste-manaden.json"))
    assert total == 1243 and len(rows) == 10
    r = rows[0]
    assert (r["annons_id"], r["flat_id"]) == (212850, 202300289)
    assert (r["municipality"], r["area"]) == ("Österåker", "Hacksta")
    assert r["address"] == "Norrgårdshöjden 8"
    assert (r["rooms"], r["size_m2"], r["floor"], r["rent"]) == (2, 52, 1, 9941)
    assert (r["kind"], r["queue_start"], r["let_date"]) == ("Hyresrätt", "2022-03-19", "2023-02-23")
    assert r["queue_years"] == pytest.approx(0.934, abs=0.001)


def test_histogram():
    h = bf.parse_histogram(read("bf-2025-06-07-kotid-histogram.json"))
    assert h["caption"].startswith("Antal bostäder som har förmedlats per kötid")
    assert h["x"] == "Kötid (år)"
    assert h["bins"][0] == ("0-2", 1164) and h["bins"][-1][1] == 365
    assert len(h["bins"]) == 11


def test_active_queue_by_start_year():
    rows = bf.parse_active_queue(read("bf-2015-03-24-statistik.html"))
    assert rows[0] == (2015, 17938) and rows[1] == (2014, 63128)
    assert rows[-1] == (1980, 1) and len(rows) == 35  # 2015…1982, then 1980


def test_active_queue_absent_gives_empty():
    assert bf.parse_active_queue("<html><table><tr><td>x</td></tr></table></html>") == []


def test_headlines_from_2016_summary():
    lines = bf.headlines(read("bf-2017-01-30-summering-2016.html"))
    assert "Under 2016 fick 11 834 personer en ny bostad genom Bostadsförmedlingen" in lines
    assert "Den genomsnittliga kötiden under året var 9 år" in lines
    assert "Vid årsskiftet stod 555 925 personer i bostadskön" in lines
    assert len(lines) == len(set(lines))


def test_build_winner_queue_years():
    from research.history import build_bf

    assert build_bf._years("2008-04-01", "2016-03-14") == 7.95
    assert build_bf._years(None, "2016-03-14") is None
