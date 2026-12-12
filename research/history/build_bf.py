"""Build the Bostadsförmedlingen (BF) history CSVs from the raw Wayback captures.

    uv run python research/history/build_bf.py <history-raw dir> <out dir>

Reads `bf_details/`, `bf_alla/` and `bf_statistik/` under the raw dir. Writes:
- bf_details.csv: one row per archived listing page (`aid`), 2014–2022; a let listing has
  the winner's queue start, and `winner_years_at_publish` = published − queue start
  (a lower bound: the winner's queue time when the flat was let is longer);
- bf_ads.csv: one row per ad in the archived `/AllaAnnonser/` lists (2021–2026), with
  BF's queue-time quartiles for similar flats (`similar_q1_years`, `similar_q3_years`);
- bf_let.csv: flats let in the past month (`statistik/data/senaste-manaden`), exact
  winning queue time; `month_total` = all flats BF let that month;
- bf_histograms.csv: flats let per queue-time or rent bin, per year;
- bf_active_queue.csv: people in the queue by the year they joined, per capture;
- bf_headlines.csv: sentences with yearly figures from the statistics pages.
"""

import pathlib
import re
import sys
import urllib.parse
from datetime import date

if __package__ in (None, ""):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from research.history import bf_archive as bf  # noqa: E402
from research.history.build_sssb import write  # noqa: E402


def captures(raw: pathlib.Path):
    if not (raw / "index.tsv").exists():
        return
    for ln in open(raw / "index.tsv", encoding="utf-8"):
        fn, ts, url, _ = ln.rstrip("\n").split("\t")
        yield ts, url, (raw / fn).read_text(encoding="utf-8", errors="replace")


def _date(ts: str) -> str:
    return f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"


def _years(start: str | None, end: str | None) -> float | None:
    try:
        d = date.fromisoformat(end) - date.fromisoformat(start)  # type: ignore[arg-type]
    except TypeError, ValueError:
        return None
    return round(d.days / 365.25, 2)


def details(raw: pathlib.Path) -> list[dict]:
    by: dict[str, dict] = {}
    for ts, url, page in captures(raw):
        d = bf.parse_detail(page)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        aid = (q.get("aid") or [None])[0]
        if d is None or not aid:
            continue
        d.update(aid=aid, capture_ts=ts, capture_date=_date(ts))
        d["winner_years_at_publish"] = _years(d["winner_queue_start"], d["published"])
        old = by.get(aid)
        # keep the most informative capture: let > closed > open, then the latest
        rank = {"let": 2, "closed": 1, "open": 0}
        if old is None or (rank[d["status"]], ts) >= (rank[old["status"]], old["capture_ts"]):
            by[aid] = d
    return sorted(by.values(), key=lambda r: (r["published"] or "", int(r["aid"])))


def ads(raw: pathlib.Path) -> list[dict]:
    by: dict[int, dict] = {}
    for ts, _url, text in captures(raw):
        try:
            rows = bf.parse_list(text)
        except ValueError:
            continue
        for r in rows:
            k = r["annons_id"]
            if k in by:
                by[k]["last_seen"] = _date(ts)
                by[k]["n_snapshots"] += 1
            else:
                by[k] = {**r, "first_seen": _date(ts), "last_seen": _date(ts), "n_snapshots": 1}
    return sorted(by.values(), key=lambda r: (r["published"] or "", r["annons_id"] or 0))


def statistics(raw: pathlib.Path) -> dict[str, list[dict]]:
    let: dict[int, dict] = {}
    hist, active, heads = [], [], {}
    for ts, url, text in captures(raw):
        path = urllib.parse.urlsplit(url).path.lower()
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        if "/data/senaste-manaden" in path:
            total, rows = bf.parse_let(text)
            for r in rows:
                let[r["annons_id"]] = {**r, "month_total": total, "capture_date": _date(ts)}
        elif re.search(r"/data/(kotid|hyra)-per-omrade|allocatedapartments", path):
            h = bf.parse_histogram(text)
            kind = "rent" if "hyra" in path else "queue_years"
            year, queue = (q.get("year") or [None])[0], (q.get("queue") or [""])[0]
            for i, (label, n) in enumerate(h["bins"]):
                hist.append(
                    {"capture_ts": ts, "kind": kind, "year": year, "queue": queue,
                     "bin_order": i, "bin": label, "count": n, "source": path.rsplit("/", 1)[-1]}
                )  # fmt: skip
        elif ts >= "2010" and "/data/" not in path:
            for year, n in bf.parse_active_queue(text):
                active.append({"capture_ts": ts, "capture_date": _date(ts), "start_year": year,
                               "people": n})  # fmt: skip
            for s in bf.headlines(text):
                heads.setdefault(s, {"first_seen": _date(ts), "url": url, "sentence": s})
    # one table per capture date is enough (the same table sits on several pages)
    seen, act = set(), []
    for r in sorted(active, key=lambda r: r["capture_ts"]):
        k = (r["capture_date"], r["start_year"])
        if k not in seen:
            seen.add(k)
            act.append(r)
    return {
        "let": sorted(let.values(), key=lambda r: (r["let_date"] or "", r["annons_id"])),
        "hist": hist,
        "active": act,
        "heads": sorted(heads.values(), key=lambda r: r["first_seen"]),
    }


def build(raw: pathlib.Path, out: pathlib.Path) -> dict:
    det = details(raw / "bf_details")
    ad = ads(raw / "bf_alla")
    st = statistics(raw / "bf_statistik")
    for name, rows in (
        ("bf_details.csv", det),
        ("bf_ads.csv", ad),
        ("bf_let.csv", st["let"]),
        ("bf_histograms.csv", st["hist"]),
        ("bf_active_queue.csv", st["active"]),
        ("bf_headlines.csv", st["heads"]),
    ):
        fields = list(rows[0]) if rows else []
        if name == "bf_details.csv" and rows:  # id and capture first
            fields = ["aid", "capture_date"] + [
                f for f in fields if f not in ("aid", "capture_date")
            ]
        write(out / name, fields, rows)
    return {
        "details": len(det),
        "details_let": sum(r["status"] == "let" for r in det),
        "ads": len(ad),
        "let": len(st["let"]),
        "hist_rows": len(st["hist"]),
        "active_rows": len(st["active"]),
        "headlines": len(st["heads"]),
    }


if __name__ == "__main__":
    raw, out = sys.argv[1:]
    print(build(pathlib.Path(raw), pathlib.Path(out)))
