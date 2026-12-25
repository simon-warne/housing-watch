"""SSSB widget parser (M1).

Turns the JSONP responses of minasidor.sssb.se/widgets/ into `Listing` and `Detail`.
Strict by design: anything that doesn't have the expected shape raises `ParseError`,
so a layout change on SSSB's side is loud, never silent zeros.
"""

import html as htmllib
import json
import math
import re
import urllib.parse
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Any
from zoneinfo import ZoneInfo

from housing_watch.http import open_without_redirects

LISTINGS_KEY = "objektlistabilder@lagenheter"
NOTES_KEY = "objektpubliceringstexter"  # SSSB's notes on a detail page
TOTAL_KEY = "objektsummering-TOTAL@lagenheter"
STOCKHOLM = ZoneInfo("Europe/Stockholm")

# --- fetching (M4): GET only, SSSB's widget endpoint only, a clear user-agent ---
WIDGETS = "https://minasidor.sssb.se/widgets/"
USER_AGENT = "housing-watch/0.1 (+github.com/simon-warne/housing-watch)"
TIMEOUT_S = 30
_HOST = "minasidor.sssb.se"

_JSONP = re.compile(r"\s*[A-Za-z_$][\w$]*\((.*)\)\s*;?\s*", re.DOTALL)
_RENT = re.compile(r"[1-9]\d{0,2}(?:[ \xa0]\d{3})*")
_FLOOR = re.compile(r"[1-9]\d{0,2}")
_INTEREST = re.compile(r"(\d+) \((\d+)st\)")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_DEADLINE = re.compile(r"Kan bokas till (\d{4}-\d{2}-\d{2}) klockan (\d{2}:\d{2})")
_OBJEKT_NR = re.compile(r'<dd class="ObjektNummer">\s*([^<\s]+)\s*</dd>')
_STATUS = re.compile(
    r"bokats av (\d+) person(?:er)?, varav den med flest ködagar just nu har (\d+) ködagar"
)


class ParseError(Exception):
    """SSSB returned something the parser doesn't recognise."""

    def __init__(self, field: str, raw: Any, objekt_nr: str | None = None, why: str = ""):
        self.field, self.raw, self.objekt_nr = field, raw, objekt_nr
        where = f" in {objekt_nr}" if objekt_nr else ""
        super().__init__(f"{field}{where}: unexpected {raw!r}" + (f" ({why})" if why else ""))


@dataclass(frozen=True)
class Listing:
    id: str  # objektNr
    area: str
    area_code: str
    address: str
    type: str
    size_m2: float
    rent: int  # kr/month
    floor: int  # 0 = Bottenvåning, -1 = Sutterängvåning
    flags: tuple[str, ...]
    move_in: date
    published: date
    top_days: int | None  # None = nobody has booked yet
    applicants: int
    detail_url: str
    seen_at: datetime
    contract: Contract | None = None  # from the detail page via the history; None = not read


@dataclass(frozen=True)
class Detail:
    deadline: datetime  # Europe/Stockholm, tz-aware
    applicants: int
    top_days: int | None
    contract: Contract | None = None  # None = the notes couldn't be read


def load_jsonp(text: str) -> dict:
    """Strip the `cb(...);` wrapper and parse the JSON inside."""
    m = _JSONP.fullmatch(text or "")
    if not m:
        raise ParseError("jsonp", (text or "")[:80], why="not a JSONP response")
    try:
        payload = json.loads(m.group(1), parse_constant=_reject_constant)
    except (json.JSONDecodeError, ValueError) as e:
        raise ParseError("jsonp", m.group(1)[:80], why=str(e)) from None
    if not isinstance(payload, dict):
        raise ParseError("jsonp", type(payload).__name__, why="expected an object")
    return payload


def _reject_constant(name: str):
    raise ValueError(f"{name} is not a valid number")


def parse_rent(raw: Any) -> int:
    """'3 841' (normal or non-breaking space) → 3841."""
    if not isinstance(raw, str) or not _RENT.fullmatch(raw):
        raise ParseError("hyra", raw)
    return int(raw.replace(" ", "").replace("\xa0", ""))


def parse_floor(raw: Any) -> int:
    """'Bottenvåning' → 0, 'Sutterängvåning' (semi-basement) → -1, '6' → 6."""
    if raw == "Bottenvåning":
        return 0
    if raw == "Sutterängvåning":  # first seen 30 Nov 2026 (Simon: -1, ranked last)
        return -1
    if not isinstance(raw, str) or not _FLOOR.fullmatch(raw):
        raise ParseError("vaning", raw)
    return int(raw)


def parse_interest(raw: Any) -> tuple[int | None, int]:
    """'132 (5st)' → (132, 5): top queue days, applicants. Nobody booked → (None, 0).

    '0 (1st)' → (0, 1): an applicant with 0 queue days (seen 3 Dec 2026; Simon).
    """
    if raw is None or raw == "" or raw == "0 (0st)":
        return None, 0
    m = _INTEREST.fullmatch(raw) if isinstance(raw, str) else None
    if not m or int(m.group(2)) == 0:
        raise ParseError("antalIntresse", raw)
    return int(m.group(1)), int(m.group(2))


def parse_deadline(html: Any) -> datetime:
    """'Kan bokas till 2026-11-30 klockan 16:00' → tz-aware Stockholm datetime."""
    m = _DEADLINE.search(html) if isinstance(html, str) else None
    if not m:
        raise ParseError("objektintresse", html)
    try:
        naive = datetime.fromisoformat(f"{m.group(1)}T{m.group(2)}")
    except ValueError:
        raise ParseError("objektintresse", m.group(0), why="invalid date") from None
    return naive.replace(tzinfo=STOCKHOLM)


def _str(item: dict, key: str, nr: str | None) -> str:
    v = item.get(key)
    if not isinstance(v, str) or not v.strip():
        raise ParseError(key, v, nr)
    return v.strip()


def _date(item: dict, key: str, nr: str) -> date:
    v = item.get(key)
    if not isinstance(v, str) or not _ISO_DATE.fullmatch(v):
        raise ParseError(key, v, nr)
    try:
        return date.fromisoformat(v)
    except ValueError:
        raise ParseError(key, v, nr) from None


def _flags(raw: Any, nr: str) -> tuple[str, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ParseError("egenskaper", raw, nr)
    out = []
    for e in raw:
        d = e.get("beskrivning") if isinstance(e, dict) else None
        if not isinstance(d, str) or not d.strip():
            raise ParseError("egenskaper", e, nr)
        out.append(d.strip())
    return tuple(out)


def _listing(item: Any, seen_at: datetime) -> Listing:
    if not isinstance(item, dict):
        raise ParseError(LISTINGS_KEY, type(item).__name__, why="listing is not an object")
    nr = _str(item, "objektNr", None)
    size = item.get("yta")
    if (
        isinstance(size, bool)
        or not isinstance(size, int | float)
        or not math.isfinite(size)
        or size <= 0
    ):
        raise ParseError("yta", size, nr)
    if item.get("hyraEnhet") != "kr":
        raise ParseError("hyraEnhet", item.get("hyraEnhet"), nr, why="expected kr")
    if not str(item.get("hyraLabel") or "").startswith("Månadshyra"):
        raise ParseError("hyraLabel", item.get("hyraLabel"), nr, why="expected monthly rent")
    url = _str(item, "detaljUrl", nr)
    if "refid=" not in url:
        raise ParseError("detaljUrl", url, nr, why="no refid")
    top_days, applicants = _wrap(parse_interest, item, "antalIntresse", nr)
    return Listing(
        id=nr,
        area=_str(item, "omrade", nr),
        area_code=_str(item, "omradeKod", nr),
        address=_str(item, "adress", nr),
        type=_str(item, "typ", nr),
        size_m2=float(size),
        rent=_wrap(parse_rent, item, "hyra", nr),
        floor=_wrap(parse_floor, item, "vaning", nr),
        flags=_flags(item.get("egenskaper"), nr),
        move_in=_date(item, "inflyttningDatum", nr),
        published=_date(item, "publiceratDatum", nr),
        top_days=top_days,
        applicants=applicants,
        detail_url=url,
        seen_at=seen_at,
    )


def _wrap(fn, item: dict, field: str, nr: str):
    """Run a helper on item[field] and attach the objektNr to its error."""
    raw = item.get(field)
    try:
        return fn(raw)
    except ParseError as e:
        raise ParseError(field, raw, nr) from e


def parse_list(payload: dict, seen_at: datetime, *, check_total: bool = True) -> list[Listing]:
    """All listings from the `objektlistabilder@lagenheter` widget response.

    `check_total` compares the count with SSSB's TOTAL (which ignores filters, so keep it on
    for the unfiltered fetch we always make).
    """
    if seen_at.tzinfo is None:
        raise ParseError("seen_at", seen_at, why="must be tz-aware")
    data = payload.get("data") if isinstance(payload, dict) else None
    items = data.get(LISTINGS_KEY) if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ParseError(LISTINGS_KEY, type(items).__name__, why="listings key missing")
    listings = [_listing(item, seen_at) for item in items]
    if len({x.id for x in listings}) != len(listings):
        raise ParseError("objektNr", [x.id for x in listings], why="duplicate ids")
    if check_total:
        html = payload.get("html")
        total = html.get(TOTAL_KEY) if isinstance(html, dict) else None
        if not isinstance(total, str) or not re.fullmatch(r"[0-9]+", total):
            raise ParseError(TOTAL_KEY, total)
        if int(total) != len(listings):
            raise ParseError(TOTAL_KEY, total, why=f"parsed {len(listings)} listings")
    return listings


# --- contract terms, from SSSB's notes on the detail page (M10, in the alerts since v8) ---
# A note starts at a heading, or at a new block without one.
_NOTE = re.compile(r"<h[1-6][^>]*>(.*?)</h[1-6]>|<div[^>]*>", re.DOTALL)
# Notes that say nothing about the contract: every other kind seen June-December 2026, by heading,
# or by how they start if they have none. A note that isn't on this list makes the contract
# unknown, so a new wording is never missed.
_HARMLESS = re.compile(
    r"bredband ingår|individuell (mätning|elmätning|varmvattenmätning)|hiss(ar)?$"
    r"|nyrenoverad bostad|viktig information gällande angiven hyra|q-märkt fastighet"
    r"|sanering av pcb-fogar|kommande fasadrenovering|bostad i mark(plan|nivå)"
    r"|tidigare avtalsstart är möjlig|förråd saknas|rum med kakelugn|kollektivt boende"
    r"|rum i dubblett|bilderna är endast i illustrativt syfte|med reservation för avvikelser"
    r"|underhåll av fasaden|för bilder, se|vänligen notera att (bostaden ligger|fastigheten är)",
    re.IGNORECASE,
)
# Words about the contract, which count even under a harmless heading.
_ABOUT_CONTRACT = re.compile(
    r"besittningsskydd|security of tenure|tidsbest|tidsbegr|evakuering|upphör|flytta|signera ett"
    r"|(max|högst|längst) (\d+|ett|två|tre|fyra) (år|mån)|längst till|avtalet (gäller|löper)"
    r"|waive|right to stay|move out|fixed.term|(contract|lease) (ends|expires|is valid)",
    re.IGNORECASE,
)
_WAIVER = re.compile(r"avstående från besittningsskydd", re.IGNORECASE)
_LEAVE = re.compile(r"\bflytta|\blämna|renover|stambyt|evakuer", re.IGNORECASE)
_KNOWN_FLAGS = re.compile(r"10 mån hyra|elström ingår", re.IGNORECASE)


class Contract(StrEnum):
    STANDARD = "standard"
    NO_RIGHT = "no right to stay"  # avstående från besittningsskydd
    LEAVE_EARLY = "may have to leave early"  # the same, and SSSB already plans for it
    FIXED = "fixed term"
    UNKNOWN = "unknown"


# A clause SSSB states wins over a note that isn't recognised; facts() still flags that note.
_WORST_FIRST = (Contract.FIXED, Contract.LEAVE_EARLY, Contract.NO_RIGHT, Contract.UNKNOWN)


def note_text(fragment: str) -> str:
    plain = htmllib.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"</?a\b[^>]*>", "", fragment)))
    return re.sub(r"\s+", " ", plain).strip()


def parse_notes(raw: Any) -> list[tuple[str, str]] | None:
    """SSSB's notes as (heading, text), with no text left out; None when they can't be read."""
    if not isinstance(raw, str):
        return None
    parts = ["", *_NOTE.split(raw)]  # heading (None for a block), text, heading, text...
    notes = [
        (note_text(h or ""), note_text(b)) for h, b in zip(parts[::2], parts[1::2], strict=True)
    ]
    return [n for n in notes if any(n)]


def note_kind(heading: str, text: str) -> Contract | None:
    """What one note says about the contract; None if nothing, UNKNOWN if it isn't recognised."""
    both = f"{heading} {text}"
    if _HARMLESS.match(heading or text) and not _ABOUT_CONTRACT.search(both):
        return None
    if re.search(r"tidsbest|tidsbegr", both, re.IGNORECASE):
        return Contract.FIXED
    if not _WAIVER.search(text):
        return Contract.UNKNOWN
    return Contract.LEAVE_EARLY if _LEAVE.search(both) else Contract.NO_RIGHT


def contract(notes: Sequence[tuple[str, str]] | None, flags: Sequence[str]) -> Contract:
    """The contract type, from SSSB's own wording. Anything unrecognised is never "standard"."""
    if notes is None:
        return Contract.UNKNOWN
    kinds = {note_kind(heading, text) for heading, text in notes}
    if found := next((k for k in _WORST_FIRST if k in kinds), None):
        return found
    return Contract.STANDARD if all(map(_KNOWN_FLAGS.fullmatch, flags)) else Contract.UNKNOWN


def parse_detail(payload: dict, expected_id: str, flags: Sequence[str] = ()) -> Detail:
    """Deadline and live booking status from the detail widgets.

    `expected_id` is the objektNr of the listing whose detaljUrl was fetched; the response must
    be about that object (refids are opaque). An empty or missing status means nobody has
    booked yet (same assumption as the list's antalIntresse, plan M1). Notes that are missing or
    unreadable give no contract, never an error: they must not cost the deadline.
    """
    html = payload.get("html") if isinstance(payload, dict) else None
    if not isinstance(html, dict):
        raise ParseError("html", type(html).__name__, expected_id, why="detail html missing")
    info = html.get("objektinformation@lagenheter")
    m = _OBJEKT_NR.search(info) if isinstance(info, str) else None
    if not m or m.group(1) != expected_id:
        got = m.group(1) if m else None
        raise ParseError("objektinformation@lagenheter", got, expected_id, why="wrong object")
    try:
        deadline = parse_deadline(html.get("objektintresse"))
    except ParseError as e:
        raise ParseError("objektintresse", e.raw, expected_id) from e
    notes = parse_notes(html.get(NOTES_KEY))
    kind = None if notes is None else contract(notes, flags)
    status = html.get("objektintressestatus")
    if status is None or (isinstance(status, str) and not status.strip()):
        return Detail(deadline=deadline, applicants=0, top_days=None, contract=kind)
    m = _STATUS.search(status) if isinstance(status, str) else None
    if not m or int(m.group(1)) == 0:  # 0 ködagar is real (3 Dec 2026), 0 people is not
        raise ParseError("objektintressestatus", status, expected_id)
    return Detail(
        deadline=deadline,
        applicants=int(m.group(1)),
        top_days=int(m.group(2)),
        contract=kind,
    )


def _widgets_url(params: list[tuple[str, str]]) -> str:
    return WIDGETS + "?" + urllib.parse.urlencode(params)


def list_url() -> str:
    """All listings plus the TOTAL count, in one request (M0)."""
    return _widgets_url(
        [
            ("callback", "cb"),
            ("widgets[]", "objektsummering@lagenheter"),
            ("widgets[]", LISTINGS_KEY),
        ]
    )


def refid_of(url: str) -> str:
    """The refid in one of SSSB's own listing links; ValueError for any other link."""
    u = urllib.parse.urlsplit(url)
    refids = urllib.parse.parse_qs(u.query).get("refid", [])
    if u.hostname != _HOST or len(refids) != 1 or not re.fullmatch(r"[0-9A-Za-z]+", refids[0]):
        raise ValueError("not an SSSB listing link with one refid")
    return refids[0]


def detail_widgets_url(refid: str, extra: tuple[str, ...] = ()) -> str:
    """The detail widgets for a refid; `extra` adds more of them to the same request (M10)."""
    widgets = ("objektinformation@lagenheter", "objektintresse", "objektintressestatus", *extra)
    return _widgets_url(
        [("refid", refid), ("callback", "cb"), *(("widgets[]", w) for w in widgets)]
    )


def detail_url(listing: Listing) -> str:
    """The detail widgets (deadline, status, notes) for a listing, by its detaljUrl's refid."""
    try:
        return detail_widgets_url(refid_of(listing.detail_url), (NOTES_KEY,))
    except ValueError:
        raise ValueError(f"unexpected detaljUrl for {listing.id}") from None


def http_get(url: str, *, opener=open_without_redirects) -> str:
    """A plain GET to SSSB's widget endpoint (never anything else), decoded as text."""
    if not url.startswith(WIDGETS + "?"):
        raise ValueError("http_get only fetches SSSB's widget endpoint")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
    with opener(req, timeout=TIMEOUT_S) as resp:
        return resp.read().decode(resp.headers.get_content_charset() or "utf-8")
