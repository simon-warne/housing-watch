"""Akademisk kvart (akademiskkvart.se) sitemap and ad parser, and its fetch rule (M9).

The student unions' free sublet board. No queue: an alert means "new and fits" (Simon,
2026-12-20). Each run reads the public ad sitemap (every ad's URL and last change), then at
most `ak.detail_cap` ad pages, logged out.

An ad page's facts are in its embedded Next.js data (the `{"ad":{…}}` object in the
`self.__next_f.push` chunks), read strictly: anything unexpected raises `ParseError`. The
visible rent must match. Dates are read in Stockholm time: the page's own text prints the UTC
date, a day early for a date at midnight (seen 20 Dec 2026). The union marker ("Kårmedlemskap
krävs") is read from the visible page.

The same object also carries the landlord's personal data, the street address and the
description. Only the street is kept, in `AkAd.street`, for the private push; nothing else of
those is read, and `history.py` never stores the street.
"""

import html as htmllib
import json
import re
import urllib.request
from dataclasses import dataclass
from datetime import UTC, date, datetime

from housing_watch.http import open_without_redirects
from housing_watch.sssb import STOCKHOLM, TIMEOUT_S, USER_AGENT, ParseError

BASE = "https://www.akademiskkvart.se"
SITEMAP_URL = BASE + "/sv/housing-ad/sitemap.xml"
AD_PREFIX = BASE + "/sv/housing-ad/"
_ID = re.compile(r"[0-9a-f-]{20,80}")  # 49 characters so far, may start with "-"
_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
_URL = re.compile(r"<url>(.*?)</url>", re.S)
_TAG = re.compile(r"<(loc|lastmod|changefreq|priority)>([^<]*)</\1>")
_LASTMOD = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z")
_PUSH = re.compile(r"<script>self\.__next_f\.push\((\[.*?\])\)</script>", re.S)
_AD_OPEN = '{"ad":{'
_RENT = re.compile(r'<p class="housingDetailedView_rentText__\w+">([^<]*)</p>')
_KR = re.compile(r"(\d{1,3}(?:[ \xa0]?\d{3})*) kr/mån")
UNION = "Kårmedlemskap krävs"
_UNION = re.compile(r'<p class="housingDetailedView_unionRequiredText__\w+">([^<]*)</p>')
_KIND = re.compile(r"[a-z][a-z_-]{0,39}")

# AK's codes, shown in Swedish as on the site; an unknown code is shown as it is.
HOUSING = {"apartment": "Lägenhet", "room": "Rum", "rental-part": "Uthyrningsdel"}
CONTRACT = {"second_hand": "Andrahand", "inherent": "Inneboende", "first_hand": "Förstahand"}


@dataclass(frozen=True)
class AkRef:
    id: str
    url: str
    lastmod: datetime  # the sitemap's last change (UTC); equals the ad's updatedAt


@dataclass(frozen=True)
class AkAd:
    id: str
    lastmod: datetime  # from the sitemap: a change means "read again" and may ping again
    street: str  # for the private push only; "" when read back from history
    town: str  # postal town ("postalArea"), e.g. Johanneshov
    area: str  # AK's area: a municipality, or a Stockholm district (Skarpnäck), may be ""
    housing: str  # apartment | room | rental-part | …
    contract: str  # second_hand | inherent | first_hand | …
    rooms: float
    size_m2: int
    rent: int  # kr/month
    move_in: date
    move_out: date | None  # None: no move-out date (open-ended)
    union: bool  # "Kårmedlemskap krävs"
    status: int  # 0 on every live ad seen so far
    seen_at: datetime
    # "Eget" or "Delat"; for the push only, like the street: "" when read back from history.
    toilet: str = ""
    kitchen: str = ""

    @property
    def url(self) -> str:
        return AD_PREFIX + self.id


def ad_url(ad_id: str) -> str:
    if not _ID.fullmatch(ad_id):
        raise ValueError("not an Akademisk kvart ad id")
    return AD_PREFIX + ad_id


def _utc(raw: str, field: str, nr: str | None = None) -> datetime:
    if not _LASTMOD.fullmatch(raw):
        raise ParseError(field, raw, nr)
    return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(UTC)


def parse_sitemap(xml: str) -> list[AkRef]:
    """Every ad in the ad sitemap, in its order. An empty urlset is []: the caller decides."""
    if not isinstance(xml, str):
        raise ParseError("sitemap", type(xml).__name__)
    head = xml.split("<url>", 1)[0]
    if f'<urlset xmlns="{_NS}">' not in head or "</urlset>" not in xml:
        raise ParseError("sitemap", head[:80], why="not an ad urlset")
    blocks = _URL.findall(xml)
    if len(blocks) != xml.count("<url>"):
        raise ParseError("sitemap", len(blocks), why="a <url> the parser can't read")
    out: list[AkRef] = []
    for b in blocks:
        tags = _TAG.findall(b)
        if re.sub(r"\s+", "", _TAG.sub("", b)):
            raise ParseError("sitemap", b[:80], why="unknown content in <url>")
        d = dict(tags)
        if len(d) != len(tags) or "loc" not in d or "lastmod" not in d:
            raise ParseError("sitemap", sorted(d), why="expected one loc and one lastmod")
        loc = htmllib.unescape(d["loc"].strip())
        ad_id = loc.removeprefix(AD_PREFIX)
        if not loc.startswith(AD_PREFIX) or not _ID.fullmatch(ad_id):
            raise ParseError("loc", loc, why="not an ad URL")
        out.append(AkRef(id=ad_id, url=loc, lastmod=_utc(d["lastmod"].strip(), "lastmod", ad_id)))
    if len({r.id for r in out}) != len(out):
        raise ParseError("sitemap", len(out), why="duplicate ads")
    return out


def _ad_object(page: str, nr: str) -> dict:
    found: list[dict] = []
    for raw in _PUSH.findall(page):
        try:
            chunk = json.loads(raw)
        except ValueError:
            raise ParseError("ad", nr, why="a data chunk that isn't JSON") from None
        if not (isinstance(chunk, list) and len(chunk) > 1 and isinstance(chunk[1], str)):
            continue
        text = chunk[1]
        at = text.find(_AD_OPEN)
        while at >= 0:
            try:
                obj, _ = json.JSONDecoder().raw_decode(text[at + len('{"ad":') :])
            except ValueError:
                raise ParseError("ad", nr, why="ad object isn't JSON") from None
            found.append(obj)
            at = text.find(_AD_OPEN, at + 1)
    if len(found) != 1 or not isinstance(found[0], dict):
        raise ParseError("ad", len(found), nr, why="expected one ad object")
    return found[0]


def _get(obj: dict, key: str, kind: type | tuple, nr: str):
    v = obj.get(key)
    if key not in obj or isinstance(v, bool) and kind is not bool or not isinstance(v, kind):
        raise ParseError(key, v, nr)
    return v


def _local_date(obj: dict, key: str, nr: str, *, optional: bool = False) -> date | None:
    raw = _get(obj, key, str, nr)
    if optional and raw == "":
        return None
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        raise ParseError(key, raw, nr) from None
    if dt.tzinfo is None or "T" not in raw:
        raise ParseError(key, raw, nr, why="expected a time with an offset")
    return dt.astimezone(STOCKHOLM).date()


def _name(obj: dict, key: str, nr: str, *, empty_ok: bool = False) -> str:
    v = " ".join(_get(obj, key, str, nr).split())
    if (not v and not empty_ok) or any(c in v for c in '<>"{}'):
        raise ParseError(key, v, nr)
    return v


def _facility(obj: dict, key: str) -> str:
    """Own or shared, as AK writes it. Only shown, so anything odd reads as not stated."""
    v = obj.get(key)
    return v if isinstance(v, str) and re.fullmatch(r"[^\W\d_]{1,20}", v) else ""


def parse_ad(page: str, ref: AkRef, seen_at: datetime) -> AkAd:
    """One ad page, checked against its sitemap entry."""
    nr = ref.id
    if seen_at.tzinfo is None:
        raise ParseError("seen_at", seen_at, why="must be tz-aware")
    if not isinstance(page, str):
        raise ParseError("page", type(page).__name__, nr)
    obj = _ad_object(page, nr)
    if _get(obj, "id", str, nr) != nr:
        raise ParseError("id", obj.get("id"), nr, why="not the requested ad")
    housing, contract = (_get(obj, k, str, nr) for k in ("housingType", "contractType"))
    for k, v in (("housingType", housing), ("contractType", contract)):
        if not _KIND.fullmatch(v):
            raise ParseError(k, v, nr)
    rent = _get(obj, "rent", int, nr)
    rooms = _get(obj, "rooms", (int, float), nr)
    size = round(_get(obj, "size", (int, float), nr))  # 27.5 m² is plausible
    status = _get(obj, "status", int, nr)
    if rent <= 0 or not 0 < rooms <= 20 or size < 0:
        raise ParseError("rent/rooms/size", (rent, rooms, size), nr)
    shown = [_KR.fullmatch(" ".join(htmllib.unescape(r).split())) for r in _RENT.findall(page)]
    if len(shown) != 1 or not shown[0] or int(re.sub(r"\D", "", shown[0].group(1))) != rent:
        raise ParseError("rent", rent, nr, why="not the rent the page shows")
    move_in = _local_date(obj, "moveInDate", nr)
    move_out = _local_date(obj, "moveOutDate", nr, optional=True)
    if move_out is not None and move_out < move_in:
        raise ParseError("moveOutDate", move_out, nr, why="before move-in")
    union = _UNION.findall(page)
    if len(union) > 1 or (union and " ".join(htmllib.unescape(union[0]).split()) != UNION):
        raise ParseError("union", union, nr)
    street = _name(obj, "address", nr)
    return AkAd(
        id=nr,
        lastmod=ref.lastmod,
        street=street[:1].upper() + street[1:],
        town=_name(obj, "postalArea", nr),
        area=_name(obj, "area", nr, empty_ok=True),
        housing=housing,
        contract=contract,
        rooms=rooms,
        size_m2=size,
        rent=rent,
        move_in=move_in,
        move_out=move_out,
        union=bool(union),
        status=status,
        seen_at=seen_at,
        toilet=_facility(obj, "toiletDetails"),
        kitchen=_facility(obj, "kitchenDetails"),
    )


def allowed(url: str) -> bool:
    return url == SITEMAP_URL or (
        url.startswith(AD_PREFIX) and bool(_ID.fullmatch(url.removeprefix(AD_PREFIX)))
    )


def ak_get(url: str, *, opener=None) -> str:
    """A plain GET of the ad sitemap or one ad page (never anything else, no redirects)."""
    if not allowed(url):
        raise ValueError("ak_get only fetches Akademisk kvart's ad sitemap and ad pages")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
    with (opener or open_without_redirects)(req, timeout=TIMEOUT_S) as resp:
        return resp.read().decode(resp.headers.get_content_charset() or "utf-8")
