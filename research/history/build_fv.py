"""Build the Förvaltaren (FV) history CSVs from the raw Wayback captures.

    uv run python research/history/build_fv.py <history-raw dir> <out dir>

Reads `fv_ledigt/` under the raw dir. Writes:
- fv_captures.csv: one row per list capture (2016–2026), `n_listings` 0 for "no hits";
  `scope` is `all` for the full list, else the filter in the path (bolotto, an area);
- fv_snapshots.csv: one row per listing per capture, with applicants at that moment and
  `days_to_deadline` (capture date to "Sista anmälan"; 0 when it says "Nu", i.e. the
  last day to apply is now);
- fv_listings.csv: one row per listing (`fv_id` + deadline + move-in), with the first and
  last snapshot; `applicants_max` is the highest count seen (a lower bound on the final),
  `last_days_to_deadline` how close to the deadline the last snapshot was.
"""

import pathlib
import sys
import urllib.parse
from datetime import date

if __package__ in (None, ""):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from research.history import fv_archive as fv  # noqa: E402
from research.history.build_sssb import write  # noqa: E402

SNAPSHOT_ONLY = ("capture_ts", "capture_date", "scope", "applicants", "days_to_deadline")


def _date(ts: str) -> str:
    return f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"


def scope(url: str) -> str:
    path = urllib.parse.urlsplit(url).path.rstrip("/")
    for base in ("/ledigt/sok/lagenhet", "/ledigt/lagenhet"):
        if path == base:
            return "all"
        if path.startswith(base + "/"):
            return path[len(base) + 1 :]
    return path


def collect(raw: pathlib.Path) -> tuple[list[dict], list[dict]]:
    caps, snaps = [], []
    if not (raw / "index.tsv").exists():
        return caps, snaps
    for ln in open(raw / "index.tsv", encoding="utf-8"):
        fn, ts, url, _ = ln.rstrip("\n").split("\t")
        rows = fv.parse_list(fv.decode((raw / fn).read_bytes()))
        if rows is None:
            continue
        d, sc = _date(ts), scope(url)
        caps.append({"capture_ts": ts, "capture_date": d, "scope": sc, "url": url,
                     "n_listings": len(rows)})  # fmt: skip
        for r in rows:
            if r["deadline_now"]:  # "Nu": the last day to apply is now
                left = 0
            else:
                left = (date.fromisoformat(r["deadline"]) - date.fromisoformat(d)).days
            snaps.append({"capture_ts": ts, "capture_date": d, "scope": sc, **r,
                          "days_to_deadline": left})  # fmt: skip
    caps.sort(key=lambda r: r["capture_ts"])
    snaps.sort(key=lambda r: (r["capture_ts"], r["fv_id"]))
    return caps, snaps


def listings(snaps: list[dict]) -> list[dict]:
    by: dict[tuple, dict] = {}
    for s in snaps:  # sorted by capture time
        mv = s["move_in"] or "Nu"
        k = (s["fv_id"], s["deadline"] or "Nu", mv)
        row = {k2: v for k2, v in s.items() if k2 not in SNAPSHOT_ONLY}
        if s["deadline_now"] and (s["fv_id"], s["capture_date"], mv) in by:
            # "Nu" on the deadline day: the same ad seen earlier with its date
            k = (s["fv_id"], s["capture_date"], mv)
            row["deadline"] = s["capture_date"]
        old = by.get(k)
        row["applicants_last"] = s["applicants"]
        row["last_days_to_deadline"] = s["days_to_deadline"]
        if old is None:
            by[k] = {**row, "first_seen": s["capture_date"], "last_seen": s["capture_date"],
                     "n_snapshots": 1, "applicants_first": s["applicants"],
                     "applicants_max": s["applicants"]}  # fmt: skip
            continue
        same_capture = old["last_seen"] == s["capture_date"]
        old.update(row, last_seen=s["capture_date"])
        old["n_snapshots"] += 0 if same_capture else 1
        old["applicants_max"] = max(old["applicants_max"], s["applicants"])
    return sorted(by.values(), key=lambda r: (r["first_seen"], r["fv_id"]))


def build(raw: pathlib.Path, out: pathlib.Path) -> dict:
    caps, snaps = collect(raw / "fv_ledigt")
    lst = listings(snaps)
    write(out / "fv_captures.csv", list(caps[0]) if caps else [], caps)
    write(out / "fv_snapshots.csv", list(snaps[0]) if snaps else [], snaps)
    write(out / "fv_listings.csv", list(lst[0]) if lst else [], lst)
    return {
        "captures": len(caps),
        "empty_captures": sum(c["n_listings"] == 0 for c in caps),
        "snapshots": len(snaps),
        "listings": len(lst),
        "years": f"{caps[0]['capture_date'][:4]}–{caps[-1]['capture_date'][:4]}" if caps else "",
    }


if __name__ == "__main__":
    raw, out = sys.argv[1:]
    print(build(pathlib.Path(raw), pathlib.Path(out)))
