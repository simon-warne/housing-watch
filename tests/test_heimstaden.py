"""M6: Heimstaden list parser (the page's embedded `hose_objects_data` JSON) and fetch guard.

Only the saved page in tests/fixtures/heimstaden/, never the live site."""

import gzip
import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from housing_watch.heimstaden import (
    BY_AGREEMENT,
    LIST_URL,
    HsListing,
    allowed,
    hs_get,
    parse_hs_page,
)
from housing_watch.sssb import USER_AGENT, ParseError

FIX = Path(__file__).parent / "fixtures" / "heimstaden"
LIST = FIX / "2026-11-26-sok-lagenhet.html.gz"
SEEN = datetime(2026, 11, 26, 21, 5, tzinfo=UTC)
DISTRICT = "Stor-Stockholm"
_MARK = "window.hose_objects_data = "


def page_text() -> str:
    return gzip.decompress(LIST.read_bytes()).decode("utf-8")


PAGE = page_text()


def data() -> dict:
    i = PAGE.index(_MARK) + len(_MARK)
    return json.JSONDecoder().raw_decode(PAGE[i:])[0]


def page_with(d: dict) -> str:
    """A minimal page carrying `d` the way the site does."""
    blob = json.dumps(d, ensure_ascii=False)
    return f"<html><script>\n    {_MARK}{blob};\n    window.hose_map_style = 1;</script></html>"


def edit(oid: str, **changes) -> str:
    d = data()
    (o,) = [o for o in d["objects"] if o["rental_object_id"] == oid]
    o.update(changes)
    return page_with(d)


@pytest.fixture(scope="module")
def listings() -> list[HsListing]:
    return parse_hs_page(PAGE, SEEN, DISTRICT)


@pytest.fixture(scope="module")
def by_id(listings) -> dict[str, HsListing]:
    return {x.id: x for x in listings}


# --- parse_hs_page on the real page ---


def test_only_the_district_is_kept(listings):
    assert len(listings) == 20
    assert len({x.id for x in listings}) == 20


def test_bandhagen(by_id):
    x = by_id["6937101-1210"]
    assert x == HsListing(
        id="6937101-1210",
        location="Stockholm - Bandhagen",
        address="Önskehemsgatan 43",
        rooms="1 rum och kök",
        rent=6114,
        size_m2=33,
        move_in=date(2027, 2, 1),
        restricted=False,
        labels=(),
        seen_at=SEEN,
    )


def test_taby_kyrkby_is_the_one_cheap_one_room(listings, by_id):
    x = by_id["6933111-1005"]
    assert (x.location, x.rooms, x.rent, x.move_in) == (
        "Täby - Täby Kyrkby",
        "1 rum och kokvrå",
        5080,
        date(2027, 2, 1),
    )
    cheap_one_room = [y for y in listings if y.rooms.startswith("1 rum") and y.rent <= 6000]
    assert [y.id for y in cheap_one_room] == ["6933111-1005"]


def test_mislabelled_area_kept_as_shown(by_id):
    # Österåker shows as "Stockholm - Åkersberga"; we keep the site's words.
    assert by_id["6854100-1501"].location == "Stockholm - Åkersberga"


def test_address_is_trimmed(by_id):
    assert by_id["1460130-1001"].address == "Sparres Väg 14"


def test_now_by_agreement_reads_as_none():
    page = edit(
        "6856130-1406",
        available_from_date="25 november, 2026",
        available_from_date_text=BY_AGREEMENT,
    )
    by = {x.id: x for x in parse_hs_page(page, SEEN, DISTRICT)}
    assert by["6856130-1406"].move_in is None


def test_other_districts_are_not_kept():
    assert {x.location.split(" - ")[0] for x in parse_hs_page(PAGE, SEEN, "Stor-Malmö")} >= {
        "Malmö",
        "Lund",
    }


def test_labels_and_restriction_are_kept():
    page = edit("6937101-1210", labels=["Nyproduktion", "Nyproduktion"], restriction="1")
    x = {x.id: x for x in parse_hs_page(page, SEEN, DISTRICT)}["6937101-1210"]
    assert x.labels == ("Nyproduktion",)
    assert x.restricted is True


def test_district_with_no_listings_is_empty():
    assert parse_hs_page(PAGE, SEEN, "Stor-Uppsala") == []


# --- strict: anything unexpected raises ---


def _broken(**changes):
    return edit("6937101-1210", **changes)


@pytest.mark.parametrize(
    "page",
    [
        pytest.param("<html></html>", id="no data"),
        pytest.param(PAGE.replace(_MARK, "window.other = "), id="renamed"),
        pytest.param(page_with(data()) + page_with(data()), id="twice"),
        pytest.param(page_with({**data(), "total_nr_of_objects": 424}), id="total mismatch"),
        pytest.param(page_with({**data(), "total_nr_of_objects": 0, "objects": []}), id="empty"),
        pytest.param(PAGE[: PAGE.index(_MARK) + 5000], id="truncated"),
        pytest.param(_broken(rental_object_id="6933111-1005"), id="duplicate id"),
        pytest.param(_broken(publish_status="draft"), id="unpublished"),
        pytest.param(_broken(rental_cost=""), id="no rent"),
        pytest.param(_broken(rental_cost="6 114 kr"), id="rent text"),
        pytest.param(_broken(rental_cost="0"), id="zero rent"),
        pytest.param(_broken(size_main="33"), id="size as text"),
        pytest.param(_broken(rooms=""), id="no rooms"),
        pytest.param(_broken(street_address=" "), id="no address"),
        pytest.param(_broken(location=""), id="no location"),
        pytest.param(_broken(district_name=""), id="no district"),
        pytest.param(
            _broken(available_from_date="1 febr, 2027", available_from_date_text="1 febr, 2027"),
            id="unknown month",
        ),
        pytest.param(
            _broken(
                available_from_date="31 februari, 2027",
                available_from_date_text="31 februari, 2027",
            ),
            id="impossible date",
        ),
        pytest.param(_broken(available_from_date_text="1 mars, 2027"), id="text ≠ date"),
        pytest.param(_broken(available_from_date_text="Snart"), id="odd text"),
        pytest.param(_broken(labels="Nyproduktion"), id="labels not a list"),
        pytest.param(_broken(labels=[""]), id="empty label"),
        pytest.param(_broken(restriction=None), id="no restriction"),
    ],
)
def test_strict(page):
    with pytest.raises(ParseError):
        parse_hs_page(page, SEEN, DISTRICT)


def _malmo(**changes) -> str:
    d = data()
    (o,) = [o for o in d["objects"] if o["district_name"] == "Stor-Malmö"][:1]
    o.update(changes)
    return page_with(d)


@pytest.mark.parametrize(
    "changes",
    [
        {"rental_object_id": "SE/123A"},
        {"rental_cost": ""},
        {"labels": [{"name": "Nyproduktion"}]},
        {"publish_status": "draft"},
        {"available_from_date": "Snart"},
        {"size_main": None},
    ],
)
def test_an_odd_listing_outside_the_district_is_ignored(changes):
    # Review M6 HS: one odd listing elsewhere in Sweden must not stop the source.
    assert len(parse_hs_page(_malmo(**changes), SEEN, DISTRICT)) == 20


@pytest.mark.parametrize(
    "changes",
    [
        {"rental_object_id": " "},
        {"rental_object_id": None},
        {"rental_object_id": "6937101-1210"},
        {"district_name": ""},
    ],
)
def test_outside_the_district_id_and_district_must_still_be_there(changes):
    with pytest.raises(ParseError):
        parse_hs_page(_malmo(**changes), SEEN, DISTRICT)


@pytest.mark.parametrize("oid", ["240111081101", "690-11110809", "1-2-3"])
def test_an_id_may_have_no_dash_or_several(oid):
    # 3 Dec 2026: one Ystad listing with the id 240111081101 failed every run.
    assert len(parse_hs_page(_malmo(rental_object_id=oid), SEEN, DISTRICT)) == 20
    page = edit("6937101-1210", rental_object_id=oid)
    assert oid in {x.id for x in parse_hs_page(page, SEEN, DISTRICT)}


@pytest.mark.parametrize("oid", ["", "12-", "-12", "12--34", "12 34", "ab-12", "١٢", 12])
def test_an_odd_id_still_raises(oid):
    with pytest.raises(ParseError):
        parse_hs_page(edit("6937101-1210", rental_object_id=oid), SEEN, DISTRICT)


def test_old_page_without_a_total_still_parses():
    # The total is checked only where the page still carries it (7 Dec 2026 page has none).
    assert len(parse_hs_page(page_with({"objects": data()["objects"]}), SEEN, DISTRICT)) == 20


def test_old_page_without_district_names_keeps_the_same_listings(listings):
    # Stockholm County by area_name picks exactly what Heimstaden's "Stor-Stockholm" did.
    d = data()
    for o in d["objects"]:
        del o["district_name"]
    assert {x.id for x in parse_hs_page(page_with(d), SEEN, DISTRICT)} == {x.id for x in listings}


# --- the slimmed page of 7 Dec 2026 onwards (no total, district, publish_status, restriction,
# available_from_date) ---

NEW = FIX / "2026-12-10-sok-lagenhet.html.gz"
NEW_PAGE = gzip.decompress(NEW.read_bytes()).decode("utf-8")
NEW_SEEN = datetime(2026, 12, 10, 13, 10, tzinfo=UTC)


def new_data() -> dict:
    i = NEW_PAGE.index(_MARK) + len(_MARK)
    return json.JSONDecoder().raw_decode(NEW_PAGE[i:])[0]


def new_edit(oid: str, **changes) -> str:
    d = new_data()
    (o,) = [o for o in d["objects"] if o["rental_object_id"] == oid]
    o.update(changes)
    return page_with(d)


def test_new_page_has_lost_the_fields_we_used():
    d = new_data()
    assert set(d) == {"objects"} and len(d["objects"]) == 422
    gone = {"district_name", "publish_status", "restriction", "available_from_date"}
    assert not gone & set().union(*d["objects"])


def test_new_page_keeps_stockholm_county_by_municipality():
    got = parse_hs_page(NEW_PAGE, NEW_SEEN, DISTRICT)
    assert len(got) == len({x.id for x in got}) == 22
    from collections import Counter

    assert Counter(x.location.split(" - ")[0] for x in got) == {
        "Stockholm": 11,  # Heimstaden files Salem and Åkersberga under Stockholm
        "Täby": 6,
        "Huddinge": 2,
        "Haninge": 2,
        "Vaxholm": 1,
    }


def test_new_page_listing():
    by = {x.id: x for x in parse_hs_page(NEW_PAGE, NEW_SEEN, DISTRICT)}
    assert by["6938117-0902"] == HsListing(
        id="6938117-0902",
        location="Stockholm - Skärholmen",
        address="Ålgrytevägen 27 B",
        rooms="1 rum och kök",
        rent=6493,
        size_m2=36,
        move_in=date(2027, 3, 1),
        restricted=False,
        labels=(),
        seen_at=NEW_SEEN,
    )


def test_new_page_by_agreement_reads_as_none():
    page = new_edit("6938117-0902", available_from_date_text=BY_AGREEMENT)
    by = {x.id: x for x in parse_hs_page(page, NEW_SEEN, DISTRICT)}
    assert by["6938117-0902"].move_in is None


@pytest.mark.parametrize(
    ("area", "city", "kept"),
    [
        ("Nacka - Sickla", "Nacka", True),
        ("Upplands Väsby - Centrum", "Upplands Väsby", True),
        ("Upplands-Bro - Kungsängen", "Upplands-Bro", True),
        ("Österåker - Åkersberga", "Österåker", True),
        ("Uppsala - Luthagen", "Uppsala", False),
        ("Stockholmsvägen - X", "Malmö", False),
        ("Märsta – Centrum", "Märsta", True),
        ("Tumba", None, True),
        ("Upplands  Väsby - Centrum", None, True),
        ("Centrum", "Märsta", True),
        (" - Limhamn", "Malmö", False),
        (None, "Malmö", False),
        ("Upplands-Bro – Centrum", None, True),
    ],
)
def test_new_page_scope_from_area_and_city(area, city, kept):
    page = new_edit("6853140-1504", area_name=area, city=city)  # a Malmö listing
    ids = {x.id for x in parse_hs_page(page, NEW_SEEN, DISTRICT)}
    assert ("6853140-1504" in ids) is kept


@pytest.mark.parametrize(
    "page",
    [
        pytest.param(page_with({"objects": []}), id="no listings"),
        pytest.param(new_edit("6853140-1504", area_name="Nacka - X"), id="conflicting city"),
        pytest.param(
            new_edit("6853140-1504", area_name="X - Y", city="X", latitude=None, longitude=None),
            id="unknown place, no coordinates",
        ),
        pytest.param(new_edit("6938117-0902", available_from_date_text="Snart"), id="odd move-in"),
        pytest.param(new_edit("6938117-0902", rental_cost=""), id="no rent"),
        pytest.param(new_edit("6938117-0902", publish_status="draft"), id="unpublished if shown"),
        pytest.param(new_edit("6938117-0902", restriction=None), id="odd restriction if shown"),
    ],
)
def test_new_page_strict(page):
    with pytest.raises(ParseError):
        parse_hs_page(page, NEW_SEEN, DISTRICT)


def test_new_page_with_an_unknown_district_is_a_config_error():
    from housing_watch.config import ConfigError

    with pytest.raises(ConfigError):
        parse_hs_page(NEW_PAGE, NEW_SEEN, "Stor-Malmö")


def test_seen_at_must_be_tz_aware():
    with pytest.raises(ParseError):
        parse_hs_page(PAGE, datetime(2026, 11, 26, 21, 5), DISTRICT)


# --- hs_get: one plain GET of one URL, gzip, no redirects ---


class Resp:
    def __init__(self, body: bytes, encoding: str | None = None):
        self.body, self.encoding = body, encoding
        self.headers = self

    def get(self, name, default=None):
        return self.encoding if name.lower() == "content-encoding" else default

    def get_content_charset(self):
        return "utf-8"

    def read(self, *a):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_hs_get_is_a_plain_get_with_our_user_agent_and_gzip():
    seen = {}

    def opener(req, timeout):
        seen.update(
            url=req.full_url,
            method=req.get_method(),
            ua=req.get_header("User-agent"),
            enc=req.get_header("Accept-encoding"),
            timeout=timeout,
        )
        return Resp(gzip.compress("<html>Önskehemsgatan</html>".encode()), "gzip")

    assert hs_get(LIST_URL, opener=opener) == "<html>Önskehemsgatan</html>"
    assert seen == {
        "url": LIST_URL,
        "method": "GET",
        "ua": USER_AGENT,
        "enc": "gzip",
        "timeout": 30,
    }


def test_hs_get_reads_a_plain_body_too():
    assert hs_get(LIST_URL, opener=lambda r, timeout: Resp(b"<html></html>")) == "<html></html>"


def test_hs_get_refuses_other_encodings():
    with pytest.raises(ValueError):
        hs_get(LIST_URL, opener=lambda r, timeout: Resp(b"x", "br"))


@pytest.mark.parametrize(
    "url",
    [
        "https://heimstaden.com/se/sok-lagenhet/",
        "https://heimstaden.com/se/sok-lagenhet/Bandhagen-33m²-6937101-1210/",
        LIST_URL.replace("https://", "http://"),
        LIST_URL + "&x=1",
        LIST_URL.replace("heimstaden.com", "heimstaden.com.evil.example"),
        "https://mitt.heimstaden.com/",
    ],
)
def test_hs_get_only_fetches_the_list(url):
    assert not allowed(url)
    with pytest.raises(ValueError):
        hs_get(url, opener=lambda *a, **k: pytest.fail("must not fetch"))


def test_hs_get_follows_no_redirect():
    import urllib.error

    from housing_watch.heimstaden import _NoRedirects

    h = _NoRedirects()
    with pytest.raises(urllib.error.HTTPError):
        h.redirect_request(None, None, 301, "Moved", {}, LIST_URL)


def test_hs_get_caps_a_gzip_bomb():
    import housing_watch.heimstaden as hs

    bomb = gzip.compress(b"\0" * (hs.MAX_BYTES + 10))
    with pytest.raises(ValueError):
        hs_get(LIST_URL, opener=lambda r, timeout: Resp(bomb, "gzip"))


# --- 26 Dec 2026: an unknown town far from Stockholm must not stop the source ---

DEC26 = FIX / "2026-12-26-sok-lagenhet.html.gz"
DEC26_PAGE = gzip.decompress(DEC26.read_bytes()).decode("utf-8")
DEC26_SEEN = datetime(2026, 12, 26, 11, 7, tzinfo=UTC)


def unknown_at(lat, lon, **changes) -> str:
    """The Malmö listing, moved to a town in neither place list."""
    where = {"area_name": "X - Y", "city": "X", "latitude": lat, "longitude": lon}
    return new_edit("6853140-1504", **(where | changes))


def test_page_with_a_korsberga_listing_parses():
    got = parse_hs_page(DEC26_PAGE, DEC26_SEEN, DISTRICT)
    assert len(got) == 17
    assert "8330100-1202" not in {x.id for x in got}  # Korsberga, Vetlanda


def test_korsberga_is_known_without_coordinates():
    where = {"area_name": "Korsberga - Korsberga", "city": "Korsberga"}
    page = unknown_at(None, None, **where)
    assert len(parse_hs_page(page, NEW_SEEN, DISTRICT)) == 22


@pytest.mark.parametrize(
    ("lat", "lon"),
    [
        pytest.param("57.300846", "15.124871", id="Småland"),
        pytest.param(65.58, 22.15, id="Luleå, as numbers"),
        pytest.param("57.70", "11.97", id="Göteborg"),
        pytest.param("60.6749", "17.1413", id="Gävle, about 158 km"),
    ],
)
def test_unknown_town_far_from_stockholm_is_outside(lat, lon):
    got = parse_hs_page(unknown_at(lat, lon), NEW_SEEN, DISTRICT)
    assert len(got) == 22
    assert "6853140-1504" not in {x.id for x in got}


@pytest.mark.parametrize(
    ("lat", "lon"),
    [
        pytest.param("59.33", "18.07", id="central Stockholm"),
        pytest.param("60.10", "18.80", id="north Norrtälje"),
        pytest.param("59.37", "16.51", id="Eskilstuna, too near to rule out"),
        pytest.param("0", "0", id="zeros"),
        pytest.param("18.07", "59.33", id="swapped"),
        pytest.param("40.7", "-74.0", id="not in Sweden"),
        pytest.param("", "", id="empty"),
        pytest.param("nan", "15.1", id="nan"),
        pytest.param("inf", "15.1", id="infinite"),
        pytest.param("57,3", "15,1", id="decimal commas"),
        pytest.param(True, 15.1, id="bool"),
        pytest.param(None, "15.1", id="one missing"),
    ],
)
def test_unknown_town_near_or_without_usable_coordinates_raises(lat, lon):
    with pytest.raises(ParseError, match="area_name"):
        parse_hs_page(unknown_at(lat, lon), NEW_SEEN, DISTRICT)


def test_coordinates_never_overrule_a_known_or_conflicting_place():
    far = {"latitude": "57.3", "longitude": "15.1"}
    page = new_edit("6938117-0902", **far)  # Skärholmen
    assert len(parse_hs_page(page, NEW_SEEN, DISTRICT)) == 22
    with pytest.raises(ParseError, match="conflicting"):
        parse_hs_page(new_edit("6853140-1504", area_name="Nacka - X", **far), NEW_SEEN, DISTRICT)
