"""Parse archived Förvaltaren list pages (`/ledigt/lagenhet`, `/ledigt/sok/lagenhet`).

The same ASP.NET page from 2016 to 2026: a table (column order changed: "Område, Adress"
up to ~2019, then "Adress, Område") plus a hidden block view with labelled fields
("Område", "Antal rum", "Yta", "Våning", "Hyra", "Inflyttning", "Sista anmälan", "Antal").
The block view also has the move-in date, so rows come from it; the table is only used to
check the count. "Antal" is the number of applicants at capture time. "Sista anmälan" and
"Inflyttning" can be "Nu": for the deadline that means the last day to apply is now.
Tags are icon titles (Korttidskontrakt, Ungdomsboende, 55Plus, 65+).
Pages from 2016 are cp1252, later ones UTF-8.
"""

import html as htmllib
import re

LABELS = ("Område", "Antal rum", "Yta", "Våning", "Hyra", "Inflyttning", "Sista anmälan", "Antal")
EMPTY = "Sökningen resulterade ej i några träffar."
_BLOCK = re.compile(r'(?s)<ul class="templatelist block objectlist[^"]*">(.*?)</ul>')
_ROW = re.compile(r'<tr class="listitem-')
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")


def decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def tag(title: str) -> str:
    return {"55Plus": "55+", "65Plus": "65+"}.get(title, title)


def _int(s: str, what: str) -> int:
    v = re.sub(r"\s", "", s)
    if not re.fullmatch(r"-?\d+", v):
        raise ValueError(f"{what}: {s!r}")
    return int(v)


def _date(s: str, what: str) -> tuple[str | None, bool]:
    """('2016-05-13', False), or (None, True) for "Nu"."""
    if s == "Nu":
        return None, True
    if not _ISO.fullmatch(s):
        raise ValueError(f"{what}: {s!r}")
    return s, False


def _block(b: str) -> dict:
    a = re.search(r'href="[^"]*detalj/id/([0-9A-Za-z-]+)"[^>]*>([^<]*)</a>', b)
    if not a:
        raise ValueError("block without a detail link")
    f = {
        lab: htmllib.unescape(val).replace("\xa0", " ").strip()
        for lab, val in re.findall(r"(?s)<label>(.*?)</label>\s*<span[^>]*>(.*?)</span>", b)
    }
    missing = [lab for lab in LABELS if lab not in f]
    if missing:
        raise ValueError(f"{a.group(1)}: missing {missing}")
    move_in, move_in_now = _date(f["Inflyttning"], "Inflyttning")
    deadline, deadline_now = _date(f["Sista anmälan"], "Sista anmälan")
    icons = re.search(r'(?s)<li class="icons">(.*?)</li>', b)
    return {
        "fv_id": a.group(1),
        "address": htmllib.unescape(a.group(2)).strip(),
        "area": f["Område"],
        "rooms": _int(f["Antal rum"], "Antal rum"),
        "size_m2": _int(f["Yta"], "Yta"),
        "floor": _int(f["Våning"], "Våning"),
        "rent": _int(f["Hyra"], "Hyra"),
        "move_in": move_in,
        "move_in_now": move_in_now,
        "deadline": deadline,
        "deadline_now": deadline_now,
        "applicants": _int(f["Antal"], "Antal"),
        "tags": "|".join(tag(t) for t in re.findall(r'title="([^"]*)"', icons.group(1)))
        if icons
        else "",
    }


def parse_list(page: str) -> list[dict] | None:
    """Rows of a list page; [] for "no hits"; None when the page holds no list."""
    blocks = _BLOCK.findall(page)
    n_rows = len(_ROW.findall(page))
    if not blocks and not n_rows:
        return [] if EMPTY in page else None
    if len(blocks) != n_rows:
        raise ValueError(f"table has {n_rows} rows, block view {len(blocks)}")
    return [_block(b) for b in blocks]
