"""M9: Akademisk kvart sitemap and ad parser, fetch rules and fixture privacy. Offline only."""

import json
import re
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from housing_watch import ak
from housing_watch.ak import (
    AD_PREFIX,
    SITEMAP_URL,
    AkRef,
    ak_get,
    allowed,
    parse_ad,
    parse_sitemap,
)
from housing_watch.sssb import USER_AGENT, ParseError

FIX = Path(__file__).parent / "fixtures" / "ak"
NOW = datetime(2026, 12, 20, 12, 7, tzinfo=UTC)
SITEMAP = (FIX / "2026-12-20-sitemap.xml").read_text("utf-8")
SSSB_FLAT = "1c6423e4b464a2-96-6-47767cae427c5-725e679e94b16a9"
DISTRICT = "c7fe04d43a8c90-a7-81f0494f123d28b8c175-be84e-43b7"
ROOM = "6-490ed7ea7-96dd1756456ef9-28fb178271e676-fa8c795"
PART = "cc599-e45718831c161921410-9691787a02-8114643-851f"
LODGER = "f979672348261f-5a724de769-7a5ccd449c51911-853-053"
PAGES = {
    SSSB_FLAT: "2026-12-20-flat-1-room-sssb.html",
    DISTRICT: "2026-12-20-flat-1-room-district.html",
    ROOM: "2026-12-20-room-open-ended.html",
    PART: "2026-12-20-rental-part.html",
    LODGER: "2026-12-20-flat-2-rooms-lodger.html",
}


def page(ad_id: str) -> str:
    return (FIX / PAGES[ad_id]).read_text("utf-8")


def ref(ad_id: str) -> AkRef:
    return next(r for r in parse_sitemap(SITEMAP) if r.id == ad_id)


# --- sitemap ---
def test_sitemap_lists_every_ad_once_with_its_lastmod():
    refs = parse_sitemap(SITEMAP)
    assert len(refs) == 60
    assert len({r.id for r in refs}) == 60
    assert all(r.url == AD_PREFIX + r.id for r in refs)
    assert all(r.lastmod.tzinfo is not None for r in refs)
    newest = max(refs, key=lambda r: r.lastmod)
    assert newest.id == LODGER
    assert newest.lastmod == datetime(2026, 12, 20, 10, 47, 57, 819000, tzinfo=UTC)


def test_empty_sitemap_is_empty():
    xml = (
        '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"></urlset>'
    )
    assert parse_sitemap(xml) == []


@pytest.mark.parametrize(
    "bad",
    [
        "<html>not a sitemap</html>",
        SITEMAP.replace("urlset", "sitemapindex"),
        SITEMAP.replace("/sv/housing-ad/", "/sv/elsewhere/", 1),
        SITEMAP.replace("<lastmod>", "<lastmod>x", 1),
        SITEMAP.replace("<lastmod>2026-12-20T10:47:57.819Z", "<lastmod>2026-12-20T10:47:57", 1),
        SITEMAP.replace(
            "</urlset>",
            "<url><loc>" + AD_PREFIX + LODGER + "</loc>"
            "<lastmod>2026-12-20T10:47:57.819Z</lastmod></url></urlset>",
        ),
        SITEMAP.replace("<lastmod>2026-12-20T10:47:57.819Z</lastmod>", "", 1),
    ],
    ids=["html", "index", "other-path", "bad-date", "naive-date", "duplicate", "no-lastmod"],
)
def test_odd_sitemap_raises(bad):
    with pytest.raises(ParseError):
        parse_sitemap(bad)


# --- ad pages ---
def test_sssb_flat_one_room():
    a = parse_ad(page(SSSB_FLAT), ref(SSSB_FLAT), NOW)
    assert a.id == SSSB_FLAT
    assert a.lastmod == ref(SSSB_FLAT).lastmod
    assert (a.town, a.area) == ("Stockholm", "Stockholm")
    assert (a.housing, a.contract) == ("apartment", "second_hand")
    assert (a.rooms, a.size_m2, a.rent) == (1, 18, 5300)
    # Read in Stockholm time: the page's own text shows the UTC date ("30 apr. 2027").
    assert (a.move_in, a.move_out) == (date(2027, 2, 1), date(2027, 5, 1))
    assert a.union is True
    assert a.status == 0
    assert a.street == "Testgatan 1"  # the fixture's made-up address, for the push only
    assert a.url == AD_PREFIX + SSSB_FLAT
    assert a.seen_at == NOW


def test_district_area_and_postal_town_differ():
    a = parse_ad(page(DISTRICT), ref(DISTRICT), NOW)
    assert (a.town, a.area) == ("Johanneshov", "Skarpnäck")
    assert (a.rent, a.rooms) == (11000, 1)
    assert (a.move_in, a.move_out) == (date(2026, 12, 19), date(2027, 6, 30))
    assert a.union is False


def test_room_with_no_move_out():
    a = parse_ad(page(ROOM), ref(ROOM), NOW)
    assert (a.housing, a.contract) == ("room", "inherent")
    assert (a.town, a.area) == ("Älta", "Nacka")
    assert a.move_out is None
    assert a.move_in == date(2027, 1, 17)


def test_rental_part_and_lodger_flat():
    p = parse_ad(page(PART), ref(PART), NOW)
    assert (p.housing, p.contract, p.rooms) == ("rental-part", "first_hand", 3)
    lodger = parse_ad(page(LODGER), ref(LODGER), NOW)
    assert (lodger.housing, lodger.contract, lodger.rooms) == ("apartment", "inherent", 2)


def _ad_json(html: str) -> dict:
    push = re.search(r"self\.__next_f\.push\((\[1,.*?\])\)</script>", html, re.S)
    chunk = json.loads(push.group(1))[1]
    at = chunk.index('{"ad":') + len('{"ad":')
    return json.JSONDecoder().raw_decode(chunk[at:])[0]


def _with(html: str, **changes) -> str:
    """The page with fields of its ad object changed (None removes a key)."""
    obj = _ad_json(html)
    new = {k: v for k, v in {**obj, **changes}.items() if v is not None or k not in changes}
    old_s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    new_s = json.dumps(new, ensure_ascii=False, separators=(",", ":"))
    enc = lambda s: json.dumps(s, ensure_ascii=False)[1:-1]  # noqa: E731 - inside the push string
    assert enc(old_s) in html
    return html.replace(enc(old_s), enc(new_s))


def test_helper_round_trips():
    assert parse_ad(_with(page(SSSB_FLAT)), ref(SSSB_FLAT), NOW).rent == 5300
    assert (
        parse_ad(
            _with(page(SSSB_FLAT), rent=5400).replace("5300 kr", "5400 kr"), ref(SSSB_FLAT), NOW
        ).rent
        == 5400
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"id": DISTRICT},
        {"rent": 5400},  # the visible rent still says 5300
        {"rent": "5300"},
        {"rent": 0},
        {"rooms": None},
        {"rooms": 0},
        {"size": -1},
        {"moveInDate": ""},
        {"moveInDate": "1 feb"},
        {"moveOutDate": None},
        {"moveOutDate": "2027-05-01"},  # no time zone
        {"housingType": ""},
        {"housingType": "Lägenhet <b>"},
        {"contractType": 3},
        {"postalArea": ""},
        {"area": None},
        {"status": "0"},
        {"address": ""},
    ],
    ids=lambda c: ",".join(f"{k}={v!r}" for k, v in c.items()),
)
def test_odd_ad_raises(changes):
    with pytest.raises(ParseError):
        parse_ad(_with(page(SSSB_FLAT), **changes), ref(SSSB_FLAT), NOW)


def test_move_out_before_move_in_raises():
    bad = _with(page(SSSB_FLAT), moveOutDate="2027-01-01T00:00:00+01:00")
    with pytest.raises(ParseError):
        parse_ad(bad, ref(SSSB_FLAT), NOW)


def test_page_without_the_ad_object_raises():
    html = page(SSSB_FLAT)
    gone = re.sub(r"<script>self\.__next_f\.push\(\[1,.*?\]\)</script>", "", html, flags=re.S)
    with pytest.raises(ParseError):
        parse_ad(gone, ref(SSSB_FLAT), NOW)
    twice = html.replace(
        "</body>", re.search(r"<script>self.*?\[1,.*?</script>", html, re.S).group(0) + "</body>"
    )
    with pytest.raises(ParseError):
        parse_ad(twice, ref(SSSB_FLAT), NOW)


def test_union_marker_comes_from_the_visible_page():
    html = page(DISTRICT).replace(
        "</body>",
        '<p class="housingDetailedView_unionRequiredText__x">Kårmedlemskap krävs</p></body>',
    )
    assert parse_ad(html, ref(DISTRICT), NOW).union is True


def test_naive_seen_at_raises():
    with pytest.raises(ParseError):
        parse_ad(page(SSSB_FLAT), ref(SSSB_FLAT), datetime(2026, 12, 20, 12, 7))


def test_unknown_kinds_are_kept_not_rejected():
    """A new housing or contract kind is not a layout change: it is shown as "other"."""
    a = parse_ad(
        _with(page(SSSB_FLAT), housingType="corridor", contractType="exchange"), ref(SSSB_FLAT), NOW
    )
    assert (a.housing, a.contract) == ("corridor", "exchange")


# --- fetching ---
def test_allowed_urls():
    assert allowed(SITEMAP_URL)
    assert allowed(AD_PREFIX + LODGER)
    for url in (
        "https://www.akademiskkvart.se/sv/housing",
        "https://www.akademiskkvart.se/sv/conversations/x",
        "http://www.akademiskkvart.se/sv/housing-ad/sitemap.xml",
        AD_PREFIX + LODGER + "?x=1",
        AD_PREFIX + "../profile",
        "https://example.com/sv/housing-ad/" + LODGER,
    ):
        assert not allowed(url), url


def test_ak_get_sends_a_plain_get_with_our_user_agent():
    seen = []

    class Resp:
        headers = type("H", (), {"get_content_charset": staticmethod(lambda: "utf-8")})()

        def read(self):
            return b"<urlset/>"

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req, timeout):
        seen.append((req.full_url, req.get_method(), req.get_header("User-agent"), timeout))
        return Resp()

    assert ak_get(SITEMAP_URL, opener=opener) == "<urlset/>"
    assert seen == [(SITEMAP_URL, "GET", USER_AGENT, ak.TIMEOUT_S)]
    with pytest.raises(ValueError):
        ak_get("https://www.akademiskkvart.se/sv/profile/", opener=opener)


# --- fixture privacy (the repo is public) ---
@pytest.mark.parametrize("name", sorted(PAGES.values()))
def test_fixtures_hold_only_made_up_personal_data(name):
    html = (FIX / name).read_text("utf-8")
    obj = _ad_json(html)
    assert obj["contactPerson"] == "Test Testsson"
    assert obj["contactEmail"] == "test@example.com"
    assert obj["contactPhone"] == "0700000000"
    assert obj["landlord"] == "00000000-0000-0000-0000-000000000000"
    assert obj["address"] == obj["adressSearchString"] == "testgatan 1"
    for k in ("description", "descriptionEn", "descriptionSv", "descriptionSearchString"):
        assert "(test" in obj[k].casefold()
    assert obj["images"] == obj["imagesURLs"] == []
    assert set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", html)) == {"test@example.com"}
    assert set(re.findall(r"\b0[1-9]\d{7,9}\b", html)) <= {"0700000000"}
    assert "<img" not in html and "maps" not in html


def test_a_decimal_size_is_rounded():
    a = parse_ad(_with(page(SSSB_FLAT), size=18.4), ref(SSSB_FLAT), NOW)
    assert a.size_m2 == 18


def test_toilet_and_kitchen_are_read_but_never_required():
    raw = page(SSSB_FLAT)
    ad = parse_ad(raw, ref(SSSB_FLAT), NOW)
    assert (ad.toilet, ad.kitchen) == ("Eget", "Eget")
    gone = raw.replace('\\"toiletDetails\\":\\"Eget\\"', '\\"toiletDetails\\":null')
    assert gone != raw
    assert parse_ad(gone, ref(SSSB_FLAT), NOW).toilet == ""
