"""history-research: parsing archived SSSB widget captures (Wayback Machine)."""

import pathlib

import pytest

from research.history import sssb_archive as sa

FIX = pathlib.Path(__file__).parent / "fixtures"


def read(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


def test_2015_feed_gives_every_listing_with_queue_days():
    feed = sa.parse_feed(read("history/sssb-2015-06-07-list.jsonp"))
    assert feed.total == 17
    assert len(feed.rows) == 17
    r = next(x for x in feed.rows if x["objekt_nr"] == "4210-0106-003")
    assert r["area"] == "Flemingsberg"
    assert r["type"] == "Ett rum med pentry"
    assert r["size_m2"] == 24
    assert r["rent"] == 2810
    assert r["floor"] == 3
    assert r["move_in"] == "2015-06-16"
    assert (r["top_days"], r["applicants"]) == (438, 31)
    assert r["published"] is None  # the 2015 feed has no publish date


def test_2026_feed_parses_too():
    feed = sa.parse_feed(read("2026-11-26-list.jsonp"))
    assert feed.rows and feed.total == len(feed.rows)
    assert all(r["objekt_nr"] and r["area"] for r in feed.rows)
    assert all(isinstance(r["rent"], int) for r in feed.rows)
    assert any(r["published"] for r in feed.rows)


def test_empty_interest_is_none_not_zero():
    assert sa.interest("") == (None, 0)
    assert sa.interest(None) == (None, 0)
    assert sa.interest("0 (0st)") == (None, 0)
    assert sa.interest("0 (1st)") == (0, 1)
    assert sa.interest("1 234 (5st)") == (1234, 5)


@pytest.mark.parametrize(
    "raw, want",
    [("3 ", 3), ("Bottenvåning", 0), ("Sutterängvåning", -1), ("0.5", 0), ("", None), (None, None)],
)
def test_floor(raw, want):
    assert sa.floor(raw) == want


def test_rent_handles_spaces_and_nbsp():
    assert sa.rent("2810") == 2810
    assert sa.rent("3\xa0841") == 3841
    assert sa.rent("4 102 kr") == 4102
    assert sa.rent("") is None


def test_not_a_feed_gives_no_rows():
    feed = sa.parse_feed(read("history/sssb-2016-11-24-kotid-jerum.jsonp"))
    assert feed.rows == [] and feed.total is None


def test_area_queue_times():
    rows = sa.parse_kotid(read("history/sssb-2016-11-24-kotid-jerum.jsonp"))
    assert len(rows) == 4
    corridor = next(r for r in rows if r["type"].startswith("Enkelrum"))
    assert corridor == {
        "type": "Enkelrum, (rum i korridor)",
        "avg_days": 393,
        "min_days": 134,
        "max_days": 1613,
        "period_from": "2015-11-24",
        "period_to": "2016-11-24",
    }


def test_area_code_from_url():
    url = "https://www.sssb.se/widgets/?widgets%5B%5D=omrade.kotid&omrade.kotid.omr=Jerum&x=1"
    assert sa.area_code(url) == "Jerum"
    assert sa.area_code("https://www.sssb.se/widgets/?widgets%5B%5D=alert") is None


def test_detail_2026():
    d = sa.parse_detail(read("2026-11-26-detail-5102-3203-028.jsonp"))
    assert d["objekt_nr"] == "5102-3203-028"
    assert d["deadline"].startswith("2026-")
    assert d["applicants"] >= 0


def test_jsonp_garbage_raises():
    with pytest.raises(sa.NotJsonp):
        sa.load("<html>Wayback error</html>")


def test_objektlista_widget_is_a_feed_too():
    feed = sa.parse_feed(read("history/sssb-2015-12-25-objektlista.jsonp"))
    assert feed.total == 49 and len(feed.rows) == 49
    r = next(x for x in feed.rows if x["objekt_nr"] == "8303-010060664")
    assert (r["area"], r["rent"], r["size_m2"]) == ("Marieberg", 2323, 18)
    assert (r["top_days"], r["applicants"]) == (863, 18)


def test_2016_detail_has_status_and_listing_but_no_deadline():
    d = sa.parse_detail(read("history/sssb-2016-05-22-detail.jsonp"))
    assert d["objekt_nr"] == "6202-2601-004"
    assert d["deadline"] is None
    assert (d["applicants"], d["top_days"]) == (34, 1049)
    assert d["listing"]["area"] == "Kungshamra"
    assert d["listing"]["rent"] == 5723
    assert d["listing"]["floor"] == 0  # "BV"


def test_summary_only_capture_gives_a_count():
    html = '{"objektsummering@lagenheter": "<strong>58</strong> st lediga"}'
    text = 'cb({"html": ' + html + ', "data": {}})'
    assert sa.vacancy_count(text) == 58
    assert sa.vacancy_count('cb({"html": {"alert": ""}, "data": {}})') is None
