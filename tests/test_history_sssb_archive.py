"""history-research: parsing archived SSSB widget captures (Wayback Machine)."""

import json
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


def test_old_2007_page_rows_and_total():
    page = sa.parse_old_page(read("history/sssb-2007-03-07-sok_ledigt.html"))
    assert page.total == 33 and len(page.rows) == 10
    r = page.rows[0]
    assert r["objekt_nr"] == "6601-0010-0421"
    assert (r["area"], r["address"]) == ("Flemingsberg", "Röntgenvägen 1 / 0421")
    assert r["type"] == "Lägenhet 2 rum & pentry"
    assert (r["size_m2"], r["rent"], r["move_in"]) == (38, 3715, "2007-04-16")
    assert (r["top_days"], r["applicants"]) == (150, 3)
    assert r["flags"] == "El ingår"


def test_old_2012_page_has_other_column_order():
    page = sa.parse_old_page(read("history/sssb-2012-11-17-sok_ledigt.html"))
    assert page.total == 25 and len(page.rows) == 10
    r = page.rows[0]
    assert (r["objekt_nr"], r["area"]) == ("1106-2304-019", "Jerum")
    assert (r["size_m2"], r["rent"], r["move_in"]) == (17, 3111, "2013-01-01")
    assert (r["top_days"], r["applicants"]) == (286, 12)
    assert r["flags"] == "Möblerad|10-månadershyra|El ingår"


def test_old_page_without_table_gives_nothing():
    page = sa.parse_old_page("<html><body>Sidan finns inte</body></html>")
    assert page.rows == [] and page.total is None


def test_2019_html_cards_are_a_feed():
    feed = sa.parse_feed(read("history/sssb-2019-07-14-cards.jsonp"))
    assert feed.total == 64 and len(feed.rows) == 4
    r = feed.rows[0]
    assert r["objekt_nr"] == "7505-1402-030"
    assert (r["area"], r["area_code"]) == ("Lappkärrsberget", "Lappis")
    assert (r["address"], r["type"]) == ("Amanuensvägen 5 / 1011", "Enkelrum, (rum i korridor)")
    assert (r["size_m2"], r["rent"], r["floor"]) == (18, 3828, None)  # no floor shown in 2019
    assert r["move_in"] == "2019-08-01" and r["published"] is None
    assert (r["top_days"], r["applicants"]) == (351, 12)
    assert r["flags"] == "Möblerad|10 månaders hyra|Elström ingår"
    assert r["detail_url"].startswith("https://www.sssb.se/") and "refid=" in r["detail_url"]
    assert feed.rows[2]["type"] == "Lägenhet 2 rum & kök"
    assert feed.rows[2]["flags"] == ""


def test_2025_html_cards_have_floor():
    feed = sa.parse_feed(read("history/sssb-2025-01-07-cards.jsonp"))
    assert feed.total == 48 and len(feed.rows) == 3
    r = feed.rows[1]
    assert (r["objekt_nr"], r["type"], r["area_code"]) == (
        "4210-0106-016",
        "2 rum & pentry",
        "Medici",
    )
    assert (r["size_m2"], r["rent"], r["floor"]) == (37, 5389, 3)
    assert (r["move_in"], r["top_days"], r["applicants"]) == ("2025-02-16", 208, 2)


def test_cards_without_listings_give_no_rows():
    html = json.dumps({"objektlistabilder@lagenheter": '<div class="NoResult"><p>x</p></div>'})
    assert sa.parse_feed('cb({"html": ' + html + ', "data": {}})').rows == []


def test_area_queue_times_late_2022_markup():
    rows = sa.parse_kotid(read("history/sssb-2022-10-22-kotid.jsonp"))  # "Min\n: 98  dagar\n"
    assert len(rows) == 2
    assert rows[1] == {
        "type": "Enkelrum, (rum i korridor)",
        "avg_days": 316,
        "min_days": 98,
        "max_days": 1733,
        "period_from": "2021-10-22",
        "period_to": "2022-10-22",
    }


def test_area_queue_times_english_page():
    rows = sa.parse_kotid(read("history/sssb-2022-01-25-kotid-en.jsonp"))
    assert rows[0] == {
        "type": "Apartment, 2 room & kitchen",
        "avg_days": 1207,
        "min_days": 888,
        "max_days": 2395,
        "period_from": "2021-01-25",
        "period_to": "2022-01-25",
    }


def test_old_english_page_rent_queue_days_and_total():
    page = sa.parse_old_page(read("history/sssb-2012-06-18-sok_ledigt-en.html"))
    assert page.total == 40 and len(page.rows) == 10  # "Right now: 40 vacant"
    r = page.rows[0]
    assert (r["objekt_nr"], r["area"], r["type"]) == ("2118-0403-035", "Forum", "Room in corridor")
    assert (r["size_m2"], r["rent"], r["move_in"]) == (17, 3336, "2012-08-01")  # "3 336 SEK/month"
    assert (r["top_days"], r["applicants"]) == (665, 11)  # "665 (11)", no "st"
    assert all(x["rent"] and x["top_days"] for x in page.rows)


def test_interest_without_st():
    assert sa.interest("410 (19)") == (410, 19)
    assert sa.interest("0 (0)") == (None, 0)


def test_old_page_total_from_just_nu_when_no_av_totalt():
    text = (
        '<p>Just nu: </div><div class="x"> 7 lediga</p>'
        '<table><tbody id="dtLediga:tbody_element"></tbody>'
    )
    assert sa.parse_old_page(text).total == 7


def test_detail_without_status_line_has_unknown_applicants_not_zero():
    text = read("2026-11-26-detail-5102-3203-028.jsonp").replace("bokats av", "XX")
    d = sa.parse_detail(text)
    assert (d["applicants"], d["top_days"]) == (None, None)
