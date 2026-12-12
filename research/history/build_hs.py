"""Build the Heimstaden (HS) history CSVs from the raw Wayback captures.

    uv run python research/history/build_hs.py <history-raw dir> <out dir>

Reads `hs_ajax/` under the raw dir (`hose_search` JSON, May 2022 – Mar 2023). Writes:
- hs_captures.csv: one row per capture with its filters, `total` (all hits for the query)
  and `returned` (flats in the response; `display_mode=map` returns them all);
- hs_listings.csv: one row per flat (`hs_id`), fields from its last capture, with
  `first_seen`/`last_seen` and the number of capture dates.
"""

import pathlib
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from research.history import hs_archive as hs  # noqa: E402
from research.history.build_sssb import write  # noqa: E402


def _date(ts: str) -> str:
    return f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"


def collect(raw: pathlib.Path) -> tuple[list[dict], list[dict]]:
    caps: list[dict] = []
    by: dict[str, dict] = {}
    if not (raw / "index.tsv").exists():
        return caps, []
    lines = sorted(open(raw / "index.tsv", encoding="utf-8"), key=lambda ln: ln.split("\t")[1])
    for ln in lines:
        fn, ts, url, _ = ln.rstrip("\n").split("\t")
        d = hs.load((raw / fn).read_bytes())
        total, rows = hs.parse_search(d)
        day = _date(ts)
        caps.append({"capture_ts": ts, "capture_date": day, **hs.query(url), "total": total,
                     "returned": len(d["objects"]), "flats": len(rows)})  # fmt: skip
        for r in rows:
            old = by.get(r["hs_id"])
            if old is None:
                by[r["hs_id"]] = {**r, "first_seen": day, "last_seen": day, "n_dates": 1}
            else:
                n = old["n_dates"] + (old["last_seen"] != day)
                old.update(r, last_seen=day, n_dates=n)
    return caps, sorted(by.values(), key=lambda r: (r["first_seen"], r["hs_id"]))


def build(raw: pathlib.Path, out: pathlib.Path) -> dict:
    caps, lst = collect(raw / "hs_ajax")
    write(out / "hs_captures.csv", list(caps[0]) if caps else [], caps)
    write(out / "hs_listings.csv", list(lst[0]) if lst else [], lst)
    return {
        "captures": len(caps),
        "listings": len(lst),
        "stockholm": sum(r["region"] == "Stockholm" for r in lst),
    }


if __name__ == "__main__":
    raw, out = sys.argv[1:]
    print(build(pathlib.Path(raw), pathlib.Path(out)))
