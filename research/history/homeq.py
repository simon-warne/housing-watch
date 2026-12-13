"""HomeQ "Kötider" page: average queue points and years by region, rooms and kind, per quarter.

HomeQ overwrites the page each quarter and keeps no archive (DECISIONS 2026-12-13), so a monthly
Action runs `snapshot`: one GET, and a new CSV block plus a gzipped copy of the page only when
the statistics period has changed. Not part of the watcher.

    python -m research.history.homeq snapshot <outdir>
    python -m research.history.homeq build <outdir> <page.html>...   (seed from saved pages)
"""

import csv
import gzip
import html
import pathlib
import re
import sys
import urllib.request
from collections.abc import Callable

URL = "https://www.homeq.se/hemlycka/anvanda-homeq/kotid"
USER_AGENT = "housing-watch/0.1 (+github.com/simon-warne/housing-watch)"
TIMEOUT_S = 60
FIELDS = [
    "period_start",
    "period_end",
    "updated",
    "region",
    "rooms",
    "kind",
    "points",
    "years",
    "delta_pct",
]
CSV_NAME = "homeq_kotider.csv"
_MONTH_NAMES = (
    "januari februari mars april maj juni juli augusti september oktober november december"
)
MONTHS = {m: i + 1 for i, m in enumerate(_MONTH_NAMES.split())}
MINUS = str.maketrans({"−": "-", "–": "-"})


class ParseError(Exception):
    pass


def _num(s: str) -> float:
    return float(s.translate(MINUS).replace("\xa0", "").replace(" ", "").replace(",", "."))


def _cell(s: str) -> tuple[int | None, float | None]:
    m = re.fullmatch(r"([\d\s\xa0]+) köpoäng \(([\d,]+) år\)", s.strip())
    if m:
        return int(_num(m[1])), _num(m[2])
    if s.strip() in ("-", "–", "−", ""):
        return None, None
    raise ParseError(f"cell: {s!r}")


def _delta(s: str) -> float | None:
    s = s.strip().translate(MINUS)
    if s in ("-", ""):
        return None
    m = re.fullmatch(r"(-?[\d,]+)\s*%", s)
    if not m:
        raise ParseError(f"delta: {s!r}")
    return _num(m[1])


def _text(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def _period(text: str) -> tuple[str, str]:
    m = re.search(r"perioden (\d{1,2}) (\w+)(?: (\d{4}))? till (\d{1,2}) (\w+) (\d{4})", text)
    if not m or m[2] not in MONTHS or m[5] not in MONTHS:
        raise ParseError("no statistics period")
    y2 = int(m[6])
    y1 = int(m[3]) if m[3] else y2
    return (
        f"{y1:04d}-{MONTHS[m[2]]:02d}-{int(m[1]):02d}",
        f"{y2:04d}-{MONTHS[m[5]]:02d}-{int(m[4]):02d}",
    )


def parse(page: str) -> dict:
    """Period, 'Uppdaterad' date ('' on old pages) and one row per region, rooms and kind.

    rooms "all" / kind "all" is the region's headline sentence. Missing values ("-": too few
    lettings, per HomeQ's FAQ) are None.
    """
    plain = _text(re.sub(r"<script.*?</script>", "", page, flags=re.S))
    start, end = _period(plain)
    up = re.search(r"Uppdaterad:\s*(\d{4}-\d\d-\d\d)", plain)
    rows = []
    sections = re.findall(r"<h3[^>]*>Kötider i ([^<]+)</h3>(.*?)</table>", page, flags=re.S)
    for region, body in sections:
        region = html.unescape(region).strip()
        base = {"period_start": start, "period_end": end, "updated": up[1] if up else ""}
        s = re.search(
            r"var den genomsnittliga kötiden för en lägenhet ([\d,]+) år, vilket motsvarar "
            r"([\d\s\xa0]+) köpoäng\. Detta är en (ökning|minskning) med ([\d,]+)\s*%",
            _text(body),
        )
        if not s:
            raise ParseError(f"{region}: no average sentence")
        sign = -1 if s[3] == "minskning" else 1
        rows.append(
            base
            | {"region": region, "rooms": "all", "kind": "all", "points": int(_num(s[2]))}
            | {"years": _num(s[1]), "delta_pct": sign * _num(s[4])}
        )
        head = [_text(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", body, flags=re.S)]
        kinds = [h.lower() for h in head[1::2]]
        if head[:1] != ["Antal rum"] or not kinds or set(kinds) - {"succession", "nyproduktion"}:
            raise ParseError(f"{region}: header {head}")
        for tr in re.findall(r"<tr>(.*?)</tr>", body, flags=re.S):
            cells = [_text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)]
            if not cells:
                continue
            m = re.fullmatch(r"(\d) rum", cells[0])
            if not m or len(cells) != 1 + 2 * len(kinds):
                raise ParseError(f"{region}: row {cells}")
            for i, kind in enumerate(kinds):
                points, years = _cell(cells[1 + 2 * i])
                rows.append(
                    base
                    | {"region": region, "rooms": m[1], "kind": kind, "points": points}
                    | {"years": years, "delta_pct": _delta(cells[2 + 2 * i])}
                )
    if len(sections) < 2:
        raise ParseError(f"only {len(sections)} region tables")
    return {"period_start": start, "period_end": end, "updated": up[1] if up else "", "rows": rows}


def fetch() -> str:
    req = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT}, method="GET")
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
        return r.read().decode("utf-8")


def _fmt(v) -> str:
    return "" if v is None else str(v)


def save(page: str, out: pathlib.Path) -> str:
    """Add this page's quarter to <out>/homeq_kotider.csv and <out>/raw/, unless it is there."""
    parsed = parse(page)  # raises before anything is written
    label = f"{parsed['period_start']}..{parsed['period_end']}"
    path = out / CSV_NAME
    if path.exists():
        with open(path, encoding="utf-8", newline="") as f:
            if any(r["period_end"] == parsed["period_end"] for r in csv.DictReader(f)):
                return f"unchanged {label}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "raw").mkdir(exist_ok=True)
    raw = out / "raw" / f"kotider_{parsed['period_end']}.html.gz"
    raw.write_bytes(gzip.compress(page.encode("utf-8"), mtime=0))
    new = not path.exists()
    with open(path, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        if new:
            w.writeheader()
        for r in parsed["rows"]:
            w.writerow({k: _fmt(r[k]) for k in FIELDS})
    return f"new {label}"


def snapshot(get: Callable[[], str], out: pathlib.Path) -> str:
    return save(get(), out)


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "snapshot":
        print(snapshot(fetch, pathlib.Path(argv[1])))
        return 0
    if len(argv) >= 3 and argv[0] == "build":
        out = pathlib.Path(argv[1])
        pages = [pathlib.Path(p).read_text(encoding="utf-8") for p in argv[2:]]
        for page in sorted(pages, key=lambda p: parse(p)["period_end"]):
            print(save(page, out))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
