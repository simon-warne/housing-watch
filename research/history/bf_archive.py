"""Parse archived Bostadsförmedlingen (BF) pages (Wayback Machine).

Tolerant on purpose, unlike `housing_watch.bf`: a missing field becomes None.

`Lista/details` (one listing), two layouts:
- 2014–2020: "1 rum, Svedmyra" header, queue tags, address; "Annons publicerad:",
  "Anmälan senast:"; facts as "Hyra:\\n 6336 kr/mån" under "Fakta om bostaden".
- late 2020–2022: "Stockholm, Alvik" header after "Tillbaka till bostadslistan", facts
  on one line ("Hyra: 4480 kr/mån"), "Publicerad\\n2015-10-30" further down.
A let listing says "Bostaden är förmedlad" and "Kötid:" with the winner's queue start:
"apr 2008" (month only, up to 2020) or "2006-08-27".
"""

import html as htmllib
import json
import re

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "maj": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "okt": 10, "nov": 11, "dec": 12,
}  # fmt: skip
TAGS = re.compile(
    r"(?:Student|Ungdom|Senior|Nyproduktion|Korttid|Bostadssnabben|Kollektivhus"
    r"|Trygghetsbostad|Ateljé\w*|Kompiskontrakt|Förtur\w*)(?: \w+)?"
)
_ISO = r"(\d{4}-\d{2}-\d{2})"
_N = r"(\d[\d \xa0]*)"


def flat_text(page: str) -> str:
    """Visible text, one tag boundary per line, scripts and styles dropped."""
    t = re.sub(r"(?s)<(script|style)[^>]*>.*?</\1>", "", page)
    t = re.sub(r"<[^>]+>", "\n", t)
    t = htmllib.unescape(t).replace("\xa0", " ")
    lines = (re.sub(r"[ \t\r]+", " ", ln).strip() for ln in t.split("\n"))
    return "\n".join(ln for ln in lines if ln)


def _num(s: str | None) -> int | None:
    s = re.sub(r"\s", "", s or "")
    return int(s) if s.isdigit() else None


def _field(text: str, label: str, value: str) -> re.Match | None:
    """`label:` then the value on the same or the next line."""
    return re.search(rf"(?m)^{label}:?\s*\n?\s*{value}", text)


def floor(raw: str | None) -> int | None:
    s = (raw or "").strip()
    if not s:
        return None
    if s.upper().startswith("BV") or s.lower().startswith("botten"):
        return 0
    if s.lower().startswith("souterr") or s.lower().startswith("källare"):
        return -1
    m = re.match(r"-?\d+", s)
    return int(m.group()) if m else None


def queue_start(raw: str | None) -> tuple[str | None, str | None]:
    """'apr 2008' -> ('2008-04-01', 'month'); '2006-08-27' -> ('2006-08-27', 'day')."""
    s = (raw or "").strip().lower()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return s, "day"
    m = re.fullmatch(r"([a-zåäö]{3})[a-zåäö]*\.?\s+(\d{4})", s)
    if m and m.group(1) in MONTHS:
        return f"{m.group(2)}-{MONTHS[m.group(1)]:02d}-01", "month"
    return None, None


def _header(text: str) -> tuple[str | None, str | None, list[str]]:
    """(municipality, area, tags) from the lines around "Tillbaka till bostadslistan"."""
    i = text.find("Tillbaka till bostadslistan")
    if i < 0:
        return None, None, []
    before = text[:i].split("\n")[-12:]
    after = text[i:].split("\n")[1:14]
    # old layout: "1 rum, Svedmyra" / "1 rok Södermalm" then tags then the address
    for k, ln in enumerate(before):
        m = re.fullmatch(r"\d+\s*(?:rum|rok)\b[,\s]*(.+)", ln)
        if m:
            tags = [x for x in before[k + 1 :] if TAGS.fullmatch(x)]
            return None, m.group(1).strip(), tags
    # new layout: "Stockholm, Alvik" / address / facts / tags until "Bostaden har:"
    if after and "," in after[0] and not re.search(r"\d", after[0]):
        kommun, area = (x.strip() for x in after[0].split(",", 1))
        tags = []
        for x in after[2:]:
            if x.startswith("Bostaden har"):
                break
            if TAGS.fullmatch(x):
                tags.append(x)
        return kommun, area, tags
    return None, None, []


def parse_detail(page: str) -> dict | None:
    """One archived `Lista/details` page; None when it is not a listing (error page, etc.)."""
    text = flat_text(page)
    rent = _field(text, "Hyra", rf"{_N}(?:\s*-\s*{_N})?\s*kr")
    size = _field(
        text, "(?:Yta|Boyta)", r"(\d+(?:[,.]\d+)?)(?:\s*-\s*(\d+(?:[,.]\d+)?))?\s*(?:kvm|m²)"
    )
    if not rent and not size:
        return None
    kommun, area, tags = _header(text)
    rooms = _field(text, "Antal rum", r"(\d+)")
    fl = _field(text, "Våning", r"([^\n]+)")
    move = _field(text, "Inflyttning", _ISO)
    pub = _field(text, "(?:Annons publicerad|Publicerad)", _ISO)
    dl = _field(text, "(?:Anmälan senast|Anmälningsbar till)", _ISO)
    kt = _field(text, "Kötid", r"([^\n]+)")
    nr = _field(text, "Lägenhetsnummer", r"(\d+)")
    many = re.search(r"(?m)^(\d+) bostäder$", text)
    q, prec = queue_start(kt.group(1) if kt else None)
    if "Bostaden är förmedlad" in text:
        status = "let"
    elif "Annonseringen är avslutad" in text or "Du kan inte anmäla intresse" in text:
        status = "closed"
    else:
        status = "open"  # neither marker: the ad was live when the page was saved
    h1 = [
        flat_text(h)
        for h in re.findall(r"(?s)<h1[^>]*>(.*?)</h1>", page)
        if "Kakor" not in h and "Krav" not in h and "Fakta" not in h
    ]

    def sz(s):
        return round(float(s.replace(",", "."))) if s else None

    return {
        "address": h1[0] if h1 else None,
        "municipality": kommun,
        "area": area,
        "tags": "|".join(tags),
        "rooms": int(rooms.group(1)) if rooms else None,
        "size_m2": sz(size.group(1)) if size else None,
        "size_m2_max": sz(size.group(2)) if size and size.group(2) else None,
        "rent": _num(rent.group(1)) if rent else None,
        "rent_max": _num(rent.group(2)) if rent and rent.group(2) else None,
        "floor": floor(fl.group(1)) if fl else None,
        "move_in": move.group(1) if move else None,
        "published": pub.group(1) if pub else None,
        "deadline": dl.group(1) if dl else None,
        "n_flats": int(many.group(1)) if many else 1,
        "status": status,
        "winner_queue_start": q,
        "winner_queue_precision": prec,
        "flat_nr": nr.group(1) if nr else None,
    }


# --- AllaAnnonser (JSON list, 2021 on) ------------------------------------------------

LIST_TAGS = (
    "Nyproduktion", "Ungdom", "Student", "Senior", "Korttid", "Vanlig", "Bostadssnabben",
    "BostadSnabbt", "KompisUngdom", "Kollektivbostad", "Studentkorridor", "Studentlagenhet",
    "Familjelagenhet", "Hyresradhus",
)  # fmt: skip


def _plain(key: str) -> str:
    """Keys drift between 'LägenhetId' and 'LagenhetId': compare without diacritics."""
    return key.replace("ä", "a").replace("ö", "o").replace("å", "a")


def parse_list(text: str) -> list[dict]:
    """One archived `/AllaAnnonser/` JSON list; ValueError if it is not one."""
    data = json.loads(text)  # JSONDecodeError is a ValueError
    if not isinstance(data, list):
        raise ValueError("not a list")
    rows = []
    for raw in data:
        if not isinstance(raw, dict):
            continue
        o = {_plain(k): v for k, v in raw.items()}
        sim = o.get("LiknadeLagenhetStatistik") or {}
        rent, lo_rent, hi_rent = o.get("Hyra"), o.get("LagstaHyran"), o.get("HogstaHyran")
        size, lo_size, hi_size = o.get("Yta"), o.get("LagstaYtan"), o.get("HogstaYtan")
        rows.append(
            {
                "annons_id": o.get("AnnonsId"),
                "flat_id": o.get("LagenhetId"),
                "municipality": o.get("Kommun"),
                "area": o.get("Stadsdel"),
                "address": o.get("Gatuadress"),
                "rooms": o.get("AntalRum") or o.get("LagstaAntalRum"),
                "size_m2": size if size is not None else lo_size,
                "size_m2_max": hi_size if size is None else None,
                "rent": rent if rent is not None else lo_rent,
                "rent_max": hi_rent if rent is None else None,
                "floor": o.get("Vaning"),
                "n_flats": o.get("Antal"),
                "published": o.get("AnnonseradFran"),
                "deadline": o.get("AnnonseradTill"),
                "move_in": o.get("Inflyttningsdatum"),
                "queue": o.get("KoNamn") or o.get("Ko"),
                "tags": "|".join(t for t in LIST_TAGS if o.get(t) is True),
                "similar_q1_years": sim.get("KotidFordelningQ1") if isinstance(sim, dict) else None,
                "similar_q3_years": sim.get("KotidFordelningQ3") if isinstance(sim, dict) else None,
                "lat": o.get("KoordinatLatitud"),
                "lon": o.get("KoordinatLongitud"),
                "url": o.get("Url"),
            }
        )
    return rows


# --- statistics pages ----------------------------------------------------------------


def parse_let(text: str) -> tuple[int | None, list[dict]]:
    """`statistik/data/senaste-manaden` JSON page: (flats let last month, 10 rows)."""
    d = json.loads(text)
    objs = d.get("objects")
    objs = json.loads(objs) if isinstance(objs, str) else objs or []
    rows = []
    for o in objs:
        rooms = o.get("rum")
        rows.append(
            {
                "annons_id": o.get("annons_id"),
                "flat_id": o.get("lagenhet_id"),
                "municipality": o.get("kommun"),
                "area": o.get("stadsdel"),
                "address": re.sub(r"\s+", " ", o.get("adress") or "").strip() or None,
                "rooms": int(rooms) if isinstance(rooms, float) and rooms.is_integer() else rooms,
                "size_m2": o.get("yta"),
                "floor": floor(str(o.get("vaning") or "")),
                "rent": o.get("hyra"),
                "kind": o.get("kort_beskrivning"),
                "queue_start": (o.get("kotid_datum_kort") or o.get("kotid_datum") or "")[:10]
                or None,
                "queue_years": o.get("kotid"),
                "let_date": (o.get("avregistreringsdatum") or "")[:10] or None,
                "lat": o.get("latitud"),
                "lon": o.get("longitud"),
            }
        )
    return d.get("total"), rows


def parse_histogram(text: str) -> dict:
    """`statistik/data/{kotid,hyra}-per-omrade` and `AllocatedApartments` JSON."""
    d = json.loads(text)
    if "GroupedList" in d:  # 2021 `statistiktjansten/AllocatedApartments`
        bins = [(str(g.get("QueueTime")), g.get("Count")) for g in d["GroupedList"]]
        return {"caption": "AllocatedApartments", "x": "Kötid (år, övre gräns)", "bins": bins}
    labels = [lb.get("short") for lb in d.get("labels") or []]
    data = ((d.get("datasets") or [{}])[0]).get("data") or []
    x = ((d.get("axes") or {}).get("x") or {}).get("short")
    return {"caption": d.get("caption"), "x": x, "bins": list(zip(labels, data, strict=False))}


def parse_active_queue(page: str) -> list[tuple[int, int]]:
    """'Kötider från ett visst år' table: (start year, people in the queue from that year)."""
    for t in re.findall(r"(?s)<table.*?</table>", page):
        if "visst år" not in t:
            continue
        rows = []
        for tr in re.findall(r"(?s)<tr.*?</tr>", t):
            cells = [flat_text(c) for c in re.findall(r"(?s)<t[dh][^>]*>(.*?)</t[dh]>", tr)]
            if len(cells) >= 2 and re.fullmatch(r"\d{4}", cells[0]):
                n = _num(cells[1])
                if n is not None:
                    rows.append((int(cells[0]), n))
        return rows
    return []


_HEADLINE = re.compile(
    r"[^.\n]*(?:genomsnittlig\w* kötid\w*[^.\n]*\d|fick \d[\d ]* personer|förmedlade vi \d"
    r"|personer i bostadskön|förmedlades \w+ med en genomsnittlig)[^.\n]*",
    re.I,
)


def headlines(page: str) -> list[str]:
    """Sentences with yearly figures (average queue time, people housed, queue size)."""
    out: list[str] = []
    for m in _HEADLINE.finditer(flat_text(page)):
        s = re.sub(r"\s+", " ", m.group()).strip(" :–-")
        if re.search(r"\d", s) and s not in out:
            out.append(s)
    return out
