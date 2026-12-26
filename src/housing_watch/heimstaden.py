"""Heimstaden (heimstaden.com/se) list parser and fetch guard (M6).

Digest only: Heimstaden shows no competition figure (Simon, 2026-11-26). One logged-out page
carries every Swedish listing, both as HTML cards and as the embedded JSON
`window.hose_objects_data = {"total_nr_of_objects": N, "objects": [...]}`; we read the JSON.
Strict like `sssb.py`: anything unexpected in a district listing raises `ParseError`; every id
must be unique. Only listings in the configured district (Stor-Stockholm, Simon 2026-11-27)
are returned.

Since 7 Dec 2026 the page is slimmer: no total, and no `district_name`, `publish_status`,
`restriction` or `available_from_date` per listing. Each is checked where the page still has
it; without `district_name`, classify the area prefix and city using known place names. A town
we don't know is outside only if its coordinates are far from Stockholm (Simon, 2026-12-26).
"""

import json
import math
import re
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from housing_watch.config import ConfigError
from housing_watch.sbs import _MONTHS
from housing_watch.sssb import TIMEOUT_S, USER_AGENT, ParseError

LIST_URL = (
    "https://heimstaden.com/se/sok-lagenhet/?text=&number_of_rooms_min=1&number_of_rooms_max=10"
    "&rent_min=0&rent_max=26000&size_min=0&size_max=300&object_type=apartments"
)
BY_AGREEMENT = "Nu / enligt överenskommelse"  # shown once the date has passed
_MARK = "window.hose_objects_data = "
_RENT = re.compile(r"[1-9]\d{0,2}(?:\xa0\d{3})*")
_DATE = re.compile(r"(\d{1,2}) ([a-zåäö]+), (\d{4})")
MAX_BYTES = 30_000_000  # the page is ~3.8 MB (~1.9 MB since 7 Dec 2026)
# Municipalities by district, for pages without `district_name`. Stockholm County's 26
# (Simon, 2026-12-10); Heimstaden files some under "Stockholm" (Salem, Åkersberga).
MUNICIPALITIES = {
    "Stor-Stockholm": frozenset(
        {
            "Botkyrka", "Danderyd", "Ekerö", "Haninge", "Huddinge", "Järfälla", "Lidingö",
            "Nacka", "Norrtälje", "Nykvarn", "Nynäshamn", "Salem", "Sigtuna", "Sollentuna",
            "Solna", "Stockholm", "Sundbyberg", "Södertälje", "Tyresö", "Täby",
            "Upplands Väsby", "Upplands-Bro", "Vallentuna", "Vaxholm", "Värmdö", "Österåker",
        }
    )
}  # fmt: skip


# Place names used in the saved pages, plus Märsta (Sigtuna) and Tumba (Botkyrka).
_STOCKHOLM_PLACES = MUNICIPALITIES["Stor-Stockholm"] | {
    "Bandhagen",
    "Bro",
    "Märsta",
    "Rönninge",
    "Skogås",
    "Skärholmen",
    "Spånga",
    "Tumba",
    "Vällingby",
    "Västerhaninge",
    "Åkersberga",
}
# Outside area prefixes and cities seen on the November and December pages. New
# names alone cannot prove that a listing is outside the watched district.
_OUTSIDE_PLACES = {
    "Arlöv",
    "Burlöv",
    "Ekenässjön",
    "Eskilstuna",
    "Falköping",
    "Forsheda",
    "Gävle",
    "Göteborg",
    "Helsingborg",
    "Hovås",
    "Jönköping",
    "Karlskrona",
    "Katrineholm",
    "Korsberga",
    "Landskrona",
    "Linköping",
    "Ljungsbro",
    "Ljungby",
    "Luleå",
    "Lund",
    "Malmö",
    "Myresjö",
    "Mölndal",
    "Norrköping",
    "Partille",
    "Sandviken",
    "Skede",
    "Skellefteå",
    "Strängnäs",
    "Trelleborg",
    "Umeå",
    "Uppsala",
    "Vetlanda",
    "Värnamo",
    "Växjö",
    "Ystad",
    "Örebro",
}

# An unknown town this far from central Stockholm is outside. The county's far end (north
# Norrtälje) is about 100 km away, so the margin also covers a slightly wrong map pin.
_FAR_KM = 150
_STOCKHOLM = (59.33, 18.07)


def _far_from_stockholm(o: dict) -> bool:
    """True only for usable coordinates in Sweden, more than `_FAR_KM` away."""
    lat, lon = o.get("latitude"), o.get("longitude")
    if any(isinstance(v, bool) or not isinstance(v, str | int | float) for v in (lat, lon)):
        return False
    try:
        lat, lon = float(lat), float(lon)
    except ValueError:
        return False
    if not (55 <= lat <= 69.5 and 10.5 <= lon <= 24.5):  # also false for nan
        return False
    lat0, lon0 = _STOCKHOLM
    (p, q, p0, q0) = map(math.radians, (lat, lon, lat0, lon0))
    h = math.sin((p - p0) / 2) ** 2 + math.cos(p) * math.cos(p0) * math.sin((q - q0) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h)) > _FAR_KM


def _in_district(o: dict, nr: str, district: str) -> bool:
    if "district_name" in o:
        return _text(o, "district_name", nr) == district
    if district != "Stor-Stockholm":
        raise ConfigError(f"heimstaden.district: {district!r} can't be read from today's page")
    area, city = o.get("area_name"), o.get("city")
    places = set()
    if isinstance(area, str):
        # Split only at a spaced dash to preserve municipality names like Upplands-Bro.
        prefix = re.split(r"\s+[-–—]\s+", area, maxsplit=1)[0]
        places.add(" ".join(prefix.split()))
    if isinstance(city, str):
        places.add(" ".join(city.split()))
    inside = bool(places & _STOCKHOLM_PLACES)
    outside = bool(places & _OUTSIDE_PLACES)
    if not inside and not outside and _far_from_stockholm(o):
        return False
    if inside == outside:
        reason = "conflicting area and city" if inside else "unrecognised area and city"
        raise ParseError("area_name", (area, city), nr, why=reason)
    return inside


@dataclass(frozen=True)
class HsListing:
    id: str  # rental_object_id, e.g. 6937101-1210 or 240111081101
    location: str  # "Ort - område" as the site shows it, e.g. "Stockholm - Bandhagen"
    address: str
    rooms: str  # e.g. "1 rum och kök", "1 rum och kokvrå"
    rent: int  # kr/month
    size_m2: int
    move_in: date | None  # None = "Nu / enligt överenskommelse"
    restricted: bool  # restriction ≠ "0" (all are "0" so far; shown as a tag)
    labels: tuple[str, ...]  # each once, site order
    seen_at: datetime


def _text(o: dict, key: str, nr: str) -> str:
    v = o.get(key)
    if not isinstance(v, str) or not v.strip():
        raise ParseError(key, v, nr)
    return " ".join(v.split())


def _date(raw: str, nr: str) -> date:
    m = _DATE.fullmatch(raw)
    if not m or m.group(2) not in _MONTHS:
        raise ParseError("available_from_date", raw, nr)
    try:
        return date(int(m.group(3)), _MONTHS[m.group(2)], int(m.group(1)))
    except ValueError:
        raise ParseError("available_from_date", raw, nr) from None


def _id_in(o: Any, district: str) -> tuple[str, bool]:
    """Checked for every listing in Sweden; the rest only inside the district (M6 review)."""
    if not isinstance(o, dict):
        raise ParseError("object", type(o).__name__)
    nr = o.get("rental_object_id")
    if not isinstance(nr, str) or not nr.strip():
        raise ParseError("rental_object_id", nr)
    inside = _in_district(o, nr, district)
    if inside and not re.fullmatch(r"[0-9]+(?:-[0-9]+)*", nr):
        raise ParseError("rental_object_id", nr)
    return nr, inside


def _listing(o: dict, nr: str, seen_at: datetime) -> HsListing:
    if "publish_status" in o and o["publish_status"] != "published":
        raise ParseError("publish_status", o.get("publish_status"), nr)
    rent_raw = o.get("rental_cost")
    if not isinstance(rent_raw, str) or not _RENT.fullmatch(rent_raw):
        raise ParseError("rental_cost", rent_raw, nr)
    size = o.get("size_main")
    if type(size) is not int or size <= 0:
        raise ParseError("size_main", size, nr)
    shown = _text(o, "available_from_date_text", nr)
    if "available_from_date" in o:
        move_in = _date(_text(o, "available_from_date", nr), nr)
        if shown != BY_AGREEMENT and shown != o["available_from_date"].strip():
            raise ParseError("available_from_date_text", shown, nr, why="≠ available_from_date")
    move_in = None if shown == BY_AGREEMENT else _date(shown, nr)
    restriction = o.get("restriction", "0")  # gone since 7 Dec 2026: "0" on every listing before
    if not isinstance(restriction, str) or not restriction.isdigit():
        raise ParseError("restriction", restriction, nr)
    labels = o.get("labels")
    if not isinstance(labels, list) or not all(isinstance(x, str) and x.strip() for x in labels):
        raise ParseError("labels", labels, nr)
    return HsListing(
        id=nr,
        location=_text(o, "location", nr),
        address=_text(o, "street_address", nr),
        rooms=_text(o, "rooms", nr),
        rent=int(rent_raw.replace("\xa0", "")),
        size_m2=size,
        move_in=move_in,
        restricted=restriction != "0",
        labels=tuple(dict.fromkeys(" ".join(x.split()) for x in labels)),
        seen_at=seen_at,
    )


def parse_hs_page(page: str, seen_at: datetime, district: str) -> list[HsListing]:
    """The listings in `district`. Every listing in Sweden counts toward the total and needs
    an id and a district; only those in `district` are parsed strictly."""
    if seen_at.tzinfo is None:
        raise ParseError("seen_at", seen_at, why="must be tz-aware")
    if not isinstance(page, str) or page.count(_MARK) != 1:
        raise ParseError("hose_objects_data", page.count(_MARK) if isinstance(page, str) else 0)
    try:
        d, _ = json.JSONDecoder().raw_decode(page, page.index(_MARK) + len(_MARK))
    except json.JSONDecodeError as e:
        raise ParseError("hose_objects_data", str(e), why="not JSON") from None
    if not isinstance(d, dict) or not isinstance(d.get("objects"), list):
        raise ParseError("hose_objects_data", type(d).__name__)
    objs = d["objects"]
    if "total_nr_of_objects" in d:
        total = d["total_nr_of_objects"]
        if type(total) is not int or total <= 0 or len(objs) != total:
            raise ParseError("total_nr_of_objects", (total, len(objs)), why="count ≠ total")
    elif not objs:
        raise ParseError("objects", 0, why="no listings in Sweden")
    keys = [(o, *_id_in(o, district)) for o in objs]
    if len({nr for _, nr, _ in keys}) != len(keys):
        raise ParseError("rental_object_id", len(keys), why="duplicate ids")
    # An odd listing elsewhere in Sweden must not stop the source (M6 review, Claude).
    return [_listing(o, nr, seen_at) for o, nr, inside in keys if inside]


def allowed(url: str) -> bool:
    return url == LIST_URL


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """Any redirect is an error: we only ever fetch the one list URL."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(newurl, code, f"Heimstaden redirected ({msg})", headers, fp)


_OPENER = urllib.request.build_opener(_NoRedirects())


def hs_get(url: str, *, opener=None) -> str:
    """A plain GET of Heimstaden's list page (never anything else), gzip accepted."""
    if not allowed(url):
        raise ValueError("hs_get only fetches Heimstaden's list page")
    req = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}, method="GET"
    )
    with (opener or _OPENER.open)(req, timeout=TIMEOUT_S) as resp:
        body = resp.read(MAX_BYTES + 1)
        enc = (resp.headers.get("Content-Encoding") or "").strip().lower()
        charset = resp.headers.get_content_charset() or "utf-8"
    if enc == "gzip":
        d = zlib.decompressobj(16 + zlib.MAX_WBITS)  # capped: no gzip bomb
        body = d.decompress(body, MAX_BYTES + 1)
    elif enc not in ("", "identity"):
        raise ValueError(f"Heimstaden sent an unexpected encoding: {enc}")
    if len(body) > MAX_BYTES:
        raise ValueError("Heimstaden page larger than expected")
    return body.decode(charset)
