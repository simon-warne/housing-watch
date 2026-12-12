"""Parse archived SSSB `/widgets/` captures (Wayback Machine, 2015 onwards).

Tolerant on purpose, unlike `housing_watch.sssb`: old captures differ in shape and a
missing field becomes None instead of an error. Three kinds of capture:
- listing feed (`objektlistabilder@lagenheter`): one row per listing in the capture;
- area queue times (`omrade.kotid`): SSSB's own average/min/max winning queue days per
  room type over a period (usually the last 12 months);
- detail (`objektinformation@lagenheter` + `objektintresse`): deadline and live status.
"""

import html as htmllib
import json
import re
import urllib.parse
from dataclasses import dataclass, field

FEED_KEYS = ("objektlistabilder@lagenheter", "objektlista@lagenheter")
_JSONP = re.compile(r"^\s*[\w$.]*\s*\((.*)\)\s*;?\s*$", re.S)
_INTEREST = re.compile(r"([\d \xa0]+?)\s*\((\d+)\s*st\)")
_TOTAL = re.compile(r"<strong>\s*(\d+)\s*</strong>")
_KOTID_PERIOD = re.compile(r"perioden\s+(\d{4}-\d{2}-\d{2})\s+till\s+(\d{4}-\d{2}-\d{2})")
_KOTID_ITEM = re.compile(
    r'PartA">(.*?)</div>\s*<div class="Part PartB">\s*([\d \xa0]*)\s*dagar\s*</div>'
    r'\s*<div class="Part PartC">\s*Min:\s*([\d \xa0]*)\s*dagar\s*</div>'
    r'\s*<div class="Part PartD">\s*Max:\s*([\d \xa0]*)\s*dagar',
    re.S,
)
_NR = re.compile(r'class="ObjektNummer[^"]*">\s*([0-9][0-9A-Za-z-]+)\s*<')
_DEADLINE = re.compile(
    r"(?:bokas|anmäla intresse)[^0-9]{0,40}(\d{4}-\d{2}-\d{2})(?:\s+klockan\s+(\d{2}:\d{2}))?"
)
_STATUS = re.compile(
    r"bokats av (\d+) person(?:er)?, varav den (?:med flest ködagar just nu|som just nu har"
    r" flest ködagar) har (\d+) ködagar"
)


class NotJsonp(ValueError):
    """The capture is not a widget response (an archive error page, HTML, empty)."""


@dataclass
class Feed:
    total: int | None
    rows: list[dict] = field(default_factory=list)


def load(text: str) -> dict:
    m = _JSONP.match(text)
    try:
        d = json.loads(m.group(1) if m else text)
    except (json.JSONDecodeError, TypeError) as e:
        raise NotJsonp(text[:80]) from e
    if not isinstance(d, dict):
        raise NotJsonp(text[:80])
    return d


def _num(raw) -> int | None:
    s = re.sub(r"[ \xa0]", "", str(raw or ""))
    m = re.match(r"\d+", s)
    return int(m.group()) if m else None


def interest(raw) -> tuple[int | None, int]:
    """'438 (31st)' -> (438, 31). Nobody booked ('', None, '0 (0st)') -> (None, 0)."""
    m = _INTEREST.search(str(raw or ""))
    if not m:
        return None, 0
    days, n = _num(m.group(1)), int(m.group(2))
    return (days, n) if n else (None, 0)


def floor(raw) -> int | None:
    s = str(raw or "").strip()
    if not s:
        return None
    if s.startswith("Botten") or s.upper() == "BV":
        return 0
    if s.startswith("Sutter"):
        return -1
    try:
        return int(float(s.replace(",", ".")))
    except ValueError:
        return _num(s)


def rent(raw) -> int | None:
    return _num(raw)


def _row(o: dict) -> dict:
    days, n = interest(o.get("antalIntresse"))
    flags = [
        e.get("beskrivning")
        for e in o.get("egenskaper") or []
        if isinstance(e, dict) and e.get("beskrivning")
    ]
    if any(f.startswith("[") for f in flags):  # old feeds: untranslated keys, use the HTML
        flags = re.findall(r'data-title="([^"]+)"', o.get("egenskaperHtml") or "")
    size = o.get("yta")
    return {
        "objekt_nr": o.get("objektNr"),
        "area": o.get("omrade"),
        "area_code": o.get("omradeKod"),
        "address": o.get("adress"),
        "type": o.get("typ"),
        "type_group": o.get("typOvergripande"),
        "size_m2": size if isinstance(size, int | float) else _num(size),
        "rent": rent(o.get("hyra")),
        "floor": floor(o.get("vaning")),
        "move_in": o.get("inflyttningDatum") or None,
        "published": o.get("publiceratDatum") or None,
        "top_days": days,
        "applicants": n,
        "flags": "|".join(htmllib.unescape(f) for f in flags),
        "detail_url": o.get("detaljUrl"),
    }


def parse_feed(text: str) -> Feed:
    d = load(text)
    data = d.get("data") if isinstance(d.get("data"), dict) else {}
    items = next((data[k] for k in FEED_KEYS if k in data), None)
    if isinstance(items, dict):  # 2015-era: {"config": ..., "objekt": [...]}
        items = items.get("objekt")
    if not isinstance(items, list):
        return Feed(total=None)
    return Feed(total=_count(d), rows=[_row(o) for o in items if isinstance(o, dict)])


def _count(d: dict) -> int | None:
    h = d.get("html") if isinstance(d.get("html"), dict) else {}
    for k in ("TOTAL@lagenheter", "objektsummering@lagenheter", "objektsummering"):
        v = h.get(k)
        if isinstance(v, str):
            m = _TOTAL.search(v) or re.fullmatch(r"\s*(\d+)\s*", v)
            if m:
                return int(m.group(1))
    return None


def vacancy_count(text: str) -> int | None:
    """Number of vacant SSSB flats/rooms a capture shows (any widget set with a summary)."""
    return _count(load(text))


def area_code(url: str) -> str | None:
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    for k in ("omrade.kotid.omr", "bostadsfakta.omrade.omr", "omr"):
        if q.get(k):
            return q[k][0]
    return None


def parse_kotid(text: str) -> list[dict]:
    h = load(text).get("html") or {}
    v = h.get("omrade.kotid") if isinstance(h, dict) else None
    if not isinstance(v, str):
        return []
    p = _KOTID_PERIOD.search(v)
    return [
        {
            "type": htmllib.unescape(re.sub(r"\s+", " ", t).strip()),
            "avg_days": _num(a),
            "min_days": _num(lo),
            "max_days": _num(hi),
            "period_from": p.group(1) if p else None,
            "period_to": p.group(2) if p else None,
        }
        for t, a, lo, hi in _KOTID_ITEM.findall(v)
    ]


def parse_detail(text: str) -> dict | None:
    h = load(text).get("html") or {}
    if not isinstance(h, dict):
        return None
    info = h.get("objektinformation@lagenheter") or ""
    m = _NR.search(info) if isinstance(info, str) else None
    if not m:
        return None
    intresse = h.get("objektintresse") or ""
    dl = _DEADLINE.search(intresse if isinstance(intresse, str) else "")
    status = h.get("objektintressestatus") or ""
    st = _STATUS.search(status if isinstance(status, str) else "")
    data = load(text).get("data")
    obj = data.get("objektinformation@lagenheter") if isinstance(data, dict) else None
    return {
        "objekt_nr": m.group(1),
        "deadline": (f"{dl.group(1)} {dl.group(2) or ''}".strip() if dl else None),
        "applicants": int(st.group(1)) if st else 0,
        "top_days": int(st.group(2)) if st else None,
        "listing": _row(obj) if isinstance(obj, dict) else None,
    }


_OLD_NR = re.compile(r"objektnr'?\]?\s*[,.]?\s*(?:value\s*=\s*)?\[?'([0-9][0-9A-Za-z-]{6,})'")


def _cell(c: str) -> str:
    c = c.split(">", 1)[1] if ">" in c else c
    return htmllib.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c))).strip()


def parse_old_page(text: str) -> Feed:
    """SSSB's 2007–2014 server-rendered list (`index.php?page=sok_ledigt`), one page (10 rows).

    Columns moved between versions, so each value is recognised by its content.
    """
    start = text.find("dtLediga:tbody_element")
    if start < 0:
        return Feed(total=None)
    body = text[start : text.find("</tbody>", start)]
    flat = htmllib.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)))
    m = re.search(r"(?:av totalt|of total|out of)\s+(\d+)", flat)
    total = int(m.group(1)) if m else None
    rows = []
    for tr in body.split("<tr")[1:]:
        cells = [_cell(c) for c in tr.split("<td")[1:]]
        if len(cells) < 8:
            continue
        nr = _OLD_NR.search(tr)
        r = {
            "objekt_nr": nr.group(1) if nr else None,
            "area": cells[2] or None,
            "area_code": None,
            "address": cells[3] or None,
            "type": cells[4] or None,
            "type_group": None,
            "size_m2": None,
            "rent": None,
            "floor": None,
            "move_in": None,
            "published": None,
            "top_days": None,
            "applicants": 0,
            "flags": "|".join(
                htmllib.unescape(a)
                for a in re.findall(r'alt="([^"]+)"', tr)
                if "karta" not in a and "map" not in a.lower()
            ),
            "detail_url": None,
        }
        for c in cells[5:]:
            if _INTEREST.search(c) or c.startswith("0 ("):
                r["top_days"], r["applicants"] = interest(c)
            elif _ISO.fullmatch(c):
                r["move_in"] = c
            elif re.fullmatch(r"[\d \xa0]+(?:kr.*)?", c) and c:
                n = _num(c)
                if "kr" in c or (n is not None and n >= 300):
                    r["rent"] = n
                else:
                    r["size_m2"] = n
        rows.append(r)
    return Feed(total=total, rows=rows)


_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
