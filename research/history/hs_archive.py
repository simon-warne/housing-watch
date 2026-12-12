"""Parse archived Heimstaden search results (`admin-ajax.php?action=hose_search`, 2022–23).

Each capture is JSON (some gzipped as stored by the Archive): `total_nr_of_objects` for the
whole query and `objects`, one page of `limit` results, or all of them in `display_mode=map`.
`area_name` is "Region - område" (the region is a municipality or "Stockholm" for the whole
county). `main_type` 100 is a flat, 200 commercial (skipped). `first_import`/`latest_import`
are Heimstaden's import counters: a low `first_import` means a long-listed flat.
`available_from_date_text` is "Nu" once the date has passed.
"""

import gzip
import html as htmllib
import json
import re
import urllib.parse

MONTHS = {
    "januari": 1, "februari": 2, "mars": 3, "april": 4, "maj": 5, "juni": 6,
    "juli": 7, "augusti": 8, "september": 9, "oktober": 10, "november": 11, "december": 12,
}  # fmt: skip


def load(raw: bytes) -> dict:
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return json.loads(raw)


def rent(s: str) -> int:
    v = re.sub(r"\s", "", htmllib.unescape(s))
    if not v.isdigit():
        raise ValueError(f"rent: {s!r}")
    return int(v)


def swedish_date(s: str) -> str:
    """'15 januari, 2020' -> '2020-01-15'."""
    m = re.fullmatch(r"(\d{1,2}) ([a-zåäö]+),? (\d{4})", s.strip().lower())
    if not m or m.group(2) not in MONTHS:
        raise ValueError(f"date: {s!r}")
    return f"{m.group(3)}-{MONTHS[m.group(2)]:02d}-{int(m.group(1)):02d}"


def _year(s) -> int | None:
    y = int(s or 0)
    return y or None


def _object(o: dict) -> dict:
    region, _, area = o["area_name"].partition(" - ")
    return {
        "hs_id": o["rental_object_id"],
        "region": region.strip(),
        "area": area.strip(),
        "city": o["city"].strip(),
        "address": o["street_address"].strip(),
        "postal_code": re.sub(r"\s", "", o.get("postal_code") or ""),
        "rooms": int(o["rooms"]),
        "size_m2": int(o["size_main"]),
        "floor": int(o["floor"]),
        "rent": rent(o["rental_cost"]),
        "available_from": swedish_date(o["available_from_date"]),
        "available_now": o["available_from_date_text"].strip() == "Nu",
        "student": "student" in (o.get("labels") or []),
        "restriction": str(o.get("restriction", "")),
        "built_year": _year(o.get("building_built_year")),
        "first_import": int(o["first_import"]),
        "latest_import": int(o["latest_import"]),
        "latitude": o.get("latitude"),
        "longitude": o.get("longitude"),
        "permalink": o.get("permalink"),
    }


def parse_search(d: dict) -> tuple[int, list[dict]]:
    """(total for the query, flats in this response)."""
    rows = [_object(o) for o in d["objects"] if str(o.get("main_type")) == "100"]
    return int(d["total_nr_of_objects"]), rows


def query(url: str) -> dict:
    """The search filters of a capture URL."""
    outer = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    q = urllib.parse.parse_qs((outer.get("query_string") or [""])[0])

    def one(k: str) -> str:
        return (q.get(k) or [""])[0]

    return {
        "text": one("text"),
        "rooms": one("range[number_of_rooms]"),
        "rent": one("range[rent]"),
        "not_student": "not_student" in q.get("properties_true_false[]", []),
        "display_mode": one("display_mode"),
        "offset": int(one("offset") or 0),
        "object_type": one("object_type"),
    }
