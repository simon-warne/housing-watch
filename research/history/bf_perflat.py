"""BF per-flat statistics (`/statistik/data/kotid-per-omrade-bostader`): every let flat since 1994.

One row per flat let through Bostadskön: area, address, rooms, m², rent, the winner's queue start
and queue years, the let date. Ten rows a page, so the full pull is ~20k GETs.

Safeguards (DECISIONS 2026-12-13): one request per PAUSE_S, newest year first, resumable (pages
already on disk are skipped), stop at the first 403/429 without retrying, a hard request cap.
The raw pages and the per-flat CSV stay outside git (an address plus a winner's queue start is
close to personal data); only the aggregates are committed, with cells under MIN_CELL
flats left blank, and only as the privacy audit writes them (it also blanks any cell another
published cell could be subtracted from): `python -m research.analysis.privacy_audit`.

    python -m research.history.bf_perflat pull <outdir> [first_year last_year]
    python -m research.history.bf_perflat build <outdir> <perflat.csv>
"""

import csv
import datetime as dt
import json
import pathlib
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from collections.abc import Callable, Iterable

from research.analysis import trace
from research.analysis.agg import bf_area_group

BASE = "https://bostad.stockholm.se/statistik/data/kotid-per-omrade-bostader"
UA = "housing-watch-history-research/0.1 (personal research; polite, 1 req/3s)"
PAUSE_S = 3.0
PER_PAGE = 10
GROUPS = list(range(0, 21, 2))  # BF's 2-year queue-time bands; 20 = "20 år eller mer"
YEARS = list(range(1994, dt.date.today().year + 1))
MAX_REQUESTS = 32_000  # approved: ~30k
SERVER_RETRIES = 2
RETRY_WAIT_S = 60.0
MIN_CELL = 10  # quartiles of fewer lettings come too close to single tenants (audit, 17 Dec)
REFUSED_MARKER = "REFUSED"  # written on a 403/429; while it exists, pull never starts
DONE_MARKER = "DONE"
FIELDS = [
    "let_year",
    "queue_group",
    "annons_id",
    "lagenhet_id",
    "kommun",
    "stadsdel",
    "adress",
    "rooms",
    "m2",
    "floor",
    "rent",
    "type",
    "queue_start",
    "queue_years",
    "let_date",
]


class ParseError(Exception):
    pass


class Refused(Exception):
    """BF answered 403 or 429: stop, don't retry."""


class Failed(Exception):
    pass


class CapReached(Exception):
    pass


def url(year: int, group: int, page: int) -> str:
    q = {
        "apartmentType": "Alla",
        "area": "",
        "buildingType": "",
        "queue": "Bostadskön",
        "rooms": "",
        "year": str(year),
        "page": str(page),
        "sort": "15",  # earliest queue start first; paging proved stable over the Dec 2026 pull
        "group": str(group),
    }
    return f"{BASE}?{urllib.parse.urlencode(q)}"


def pages(total: int) -> int:
    return max(1, -(-total // PER_PAGE))


def parse_page(raw: bytes) -> tuple[list[dict], int, int]:
    try:
        d = json.loads(raw)
        total, offset = int(d["total"]), int(d.get("offset") or 0)
        rows = json.loads(d["objects"]) if d.get("objects") else []
    except (ValueError, KeyError, TypeError) as e:
        raise ParseError(f"not a statistics page: {raw[:80]!r}") from e
    if not isinstance(rows, list):
        raise ParseError("objects is not a list")
    return rows, total, offset


def http_get(u: str) -> tuple[int, bytes]:
    req = urllib.request.Request(
        u, headers={"User-Agent": UA, "Accept": "application/json"}, method="GET"
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except (urllib.error.URLError, TimeoutError) as e:
        print(f"network error: {e}", file=sys.stderr)
        return 0, b""


def _name(year: int, group: int, page: int) -> str:
    return f"{year}_{group:02d}_{page:04d}.json"


def pull(
    get: Callable[[str], tuple[int, bytes]],
    out: pathlib.Path,
    years: Iterable[int] = YEARS,
    groups: Iterable[int] = GROUPS,
    sleep: Callable[[float], None] = time.sleep,
    max_requests: int = MAX_REQUESTS,
) -> int:
    """Fetch every page not yet on disk. Returns the number of requests made."""
    raw = out / "raw"
    log = out / "requests.log"
    made = 0
    if (out / REFUSED_MARKER).exists():
        raise Refused(f"BF refused earlier: {(out / REFUSED_MARKER).read_text().strip()}")

    def fetch(year: int, group: int, page: int) -> tuple[list[dict], int]:
        nonlocal made
        path = raw / _name(year, group, page)
        if path.exists():
            rows, total, _ = parse_page(path.read_bytes())
            return rows, total
        for attempt in range(SERVER_RETRIES + 1):
            if made >= max_requests:
                raise CapReached(f"{made} requests")
            u = url(year, group, page)
            status, data = get(u)
            made += 1
            sleep(PAUSE_S)
            out.mkdir(parents=True, exist_ok=True)
            with open(log, "a", encoding="utf-8") as f:
                stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
                f.write(f"{stamp} {status} {len(data)} {u}\n")
            if status in (403, 429):
                (out / REFUSED_MARKER).write_text(f"{stamp} {status} {u}\n", encoding="utf-8")
                raise Refused(f"{status} on {u}")
            if status == 200:
                break
            if attempt < SERVER_RETRIES:
                sleep(RETRY_WAIT_S * (attempt + 1))
        else:
            raise Failed(f"{status} on {u} after {SERVER_RETRIES} retries")
        rows, total, offset = parse_page(data)
        if offset != (page - 1) * PER_PAGE or (page > 1 and not rows):
            raise ParseError(f"{u}: offset {offset}, {len(rows)} rows")
        raw.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(path)  # atomic: a stopped run never leaves half a page
        return rows, total

    for year in sorted(years, reverse=True):
        for group in groups:
            _, total = fetch(year, group, 1)
            for page in range(2, pages(total) + 1):
                fetch(year, group, page)
    out.mkdir(parents=True, exist_ok=True)
    (out / DONE_MARKER).write_text(f"{made} requests this run\n", encoding="utf-8")
    return made


def _date(s: str | None) -> str:
    return (s or "")[:10]


def build(out: pathlib.Path, csv_path: pathlib.Path) -> dict:
    """Raw pages → one CSV row per let flat (deduplicated). Reports buckets with rows missing."""
    seen: set[tuple[int, int, str]] = set()
    expected: dict[tuple[int, int], int] = {}
    got: dict[tuple[int, int], int] = defaultdict(int)
    rows_out = []
    for path in sorted((out / "raw").glob("*.json")):
        year, group, _ = (int(x) for x in path.stem.split("_"))
        rows, total, _ = parse_page(path.read_bytes())
        expected[(year, group)] = total
        for r in rows:
            # one ad can let many flats under the same annons_id, lagenhet_id and date:
            # only a fully identical row is a duplicate
            key = (year, group, json.dumps(r, sort_keys=True))
            if key in seen:
                continue
            seen.add(key)
            got[(year, group)] += 1
            rows_out.append(
                {
                    "let_year": year,
                    "queue_group": group,
                    "annons_id": r.get("annons_id"),
                    "lagenhet_id": r.get("lagenhet_id"),
                    "kommun": r.get("kommun"),
                    "stadsdel": r.get("stadsdel"),
                    "adress": r.get("adress"),
                    "rooms": r.get("rum"),
                    "m2": r.get("yta"),
                    "floor": r.get("vaning"),
                    "rent": r.get("hyra"),
                    "type": r.get("kort_beskrivning"),
                    "queue_start": _date(r.get("kotid_datum_kort") or r.get("kotid_datum")),
                    "queue_years": r.get("kotid"),
                    "let_date": _date(r.get("avregistreringsdatum")),
                }
            )
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows_out)
    short = sorted((y, g, got[(y, g)], n) for (y, g), n in expected.items() if got[(y, g)] < n)
    return {"rows": len(rows_out), "expected": sum(expected.values()), "short_buckets": short}


AGG_FIELDS = [
    "let_year",
    "kommun",
    "stadsdel",
    "rooms",
    "type",
    "n",
    "median_years",
    "p25_years",
    "p75_years",
    "median_rent",
]


def _read(csv_path: pathlib.Path) -> list[dict]:
    with open(csv_path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_cells(
    path: pathlib.Path, fields: list[str], cells: Iterable[dict], newline: str = "\n"
) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fields, lineterminator=newline)
        w.writeheader()
        for row in cells:
            w.writerow({k: "" if row.get(k) is None else row[k] for k in fields})


AGG_NEWLINE = "\r\n"  # as the committed file was first written


def aggregate_cells(rows: Iterable[dict]) -> list[dict]:
    """Per let year × kommun × stadsdel × rooms × type: count, queue-years quartiles, median
    rent. No addresses; cells under MIN_CELL flats keep only their count. `rows` are the
    per-flat CSV's rows."""
    cells: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        k = (r["let_year"], r["kommun"], r["stadsdel"], r["rooms"], r["type"])
        cells[k].append(r)
    out = []
    for k in sorted(cells, key=lambda k: (int(k[0]), *(str(x) for x in k[1:]))):
        rs = cells[k]
        row = dict(zip(AGG_FIELDS[:5], k, strict=True)) | {"n": len(rs)}
        with_rent = [r for r in rs if r["rent"]]
        if len(rs) >= MIN_CELL:
            ys = sorted(float(r["queue_years"]) for r in rs if r["queue_years"])
            rents = [float(r["rent"]) for r in with_rent]
            q1, _, q3 = statistics.quantiles(ys, n=4, method="inclusive")
            row |= {
                "median_years": round(statistics.median(ys), 2),
                "p25_years": round(q1, 2),
                "p75_years": round(q3, 2),
                "median_rent": round(statistics.median(rents)) if rents else None,
            }
        trace.mark(row, [r for r in rs if r["queue_years"]])
        out.append(trace.mark(row, with_rent, cols=("median_rent",)))
    return out


def aggregate(csv_path: pathlib.Path, agg_path: pathlib.Path) -> int:
    cells = aggregate_cells(_read(csv_path))
    write_cells(agg_path, AGG_FIELDS, cells, AGG_NEWLINE)
    return len(cells)


MONTH_QUARTILES_MIN = 10  # with fewer, a quartile of these coarse cells is one flat's value

MONTH_FIELDS = [
    "let_year",
    "let_month",
    "area_group",
    "type",
    "n",
    "median_years",
    "p25_years",
    "p75_years",
]


def aggregate_month_cells(rows: Iterable[dict]) -> list[dict]:
    """Per let year × let month × area group (inner city, rest of Stockholm, other
    municipalities) × type: count and queue-years quartiles, for the season question.
    No addresses; cells under MONTH_QUARTILES_MIN flats keep only their count."""
    cells: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        k = (
            int(r["let_year"]),
            int(r["let_date"][5:7]),
            bf_area_group(r["kommun"], r["stadsdel"]),
            r["type"],
        )
        cells[k].append(r)
    out = []
    for k in sorted(cells):
        ys = sorted(float(r["queue_years"]) for r in cells[k])
        row = dict(zip(MONTH_FIELDS[:4], k, strict=True)) | {"n": len(ys)}
        if len(ys) >= MONTH_QUARTILES_MIN:
            q1, _, q3 = statistics.quantiles(ys, n=4, method="inclusive")
            row |= {
                "median_years": round(statistics.median(ys), 2),
                "p25_years": round(q1, 2),
                "p75_years": round(q3, 2),
            }
        out.append(trace.mark(row, cells[k]))
    return out


def aggregate_month(csv_path: pathlib.Path, agg_path: pathlib.Path) -> int:
    cells = aggregate_month_cells(_read(csv_path))
    write_cells(agg_path, MONTH_FIELDS, cells)
    return len(cells)


def main(argv: list[str]) -> int:
    if len(argv) in (2, 4) and argv[0] == "pull":
        years = range(int(argv[2]), int(argv[3]) + 1) if len(argv) == 4 else YEARS
        try:
            n = pull(http_get, pathlib.Path(argv[1]), years=years)
        except Failed as e:  # network or server trouble: launchd may start it again later
            print(f"FAILED: {e}", flush=True)
            return 1
        except (Refused, CapReached, ParseError) as e:  # needs a person: exit 0, no restart
            print(f"STOPPED: {type(e).__name__}: {e}", flush=True)
            return 0
        print(f"done: {n} requests", flush=True)
        return 0
    if len(argv) == 3 and argv[0] == "build":
        print(build(pathlib.Path(argv[1]), pathlib.Path(argv[2])))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
