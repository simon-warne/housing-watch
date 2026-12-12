"""Build the SSSB history CSVs from the raw Wayback captures.

    uv run python research/history/build_sssb.py <raw dir>... <out dir>

Writes:
- sssb_snapshots.csv: one row per listing per capture (feed or detail page);
- sssb_listings.csv: one row per listing (objekt_nr + move-in), its last observed figures;
- sssb_area_kotid.csv: SSSB's own average/min/max winning queue days per area and type;
- sssb_vacancies.csv: number of vacant flats/rooms SSSB showed at each capture.
"""

import csv
import pathlib
import sys
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

if __package__ in (None, ""):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from research.history import sssb_archive as sa  # noqa: E402

SNAP_FIELDS = [
    "capture_ts", "capture_date", "kind", "objekt_nr", "area", "area_code", "address", "type",
    "type_group", "size_m2", "rent", "floor", "move_in", "published", "top_days", "applicants",
    "flags", "deadline", "hours_to_deadline", "feed_total", "feed_rows",
]  # fmt: skip
STOCKHOLM = ZoneInfo("Europe/Stockholm")


def hours_to_deadline(deadline: str | None, ts: str) -> float | None:
    """Hours from a Wayback capture (timestamp in UTC) to SSSB's deadline (Stockholm time)."""
    if not deadline or len(deadline) < 16:
        return None
    dl = datetime.strptime(deadline[:16], "%Y-%m-%d %H:%M").replace(tzinfo=STOCKHOLM)
    at = datetime.strptime(ts[:14], "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    return round((dl - at).total_seconds() / 3600, 2)


def captures(raw: pathlib.Path):
    for ln in open(raw / "index.tsv", encoding="utf-8"):
        fn, ts, url, _ = ln.rstrip("\n").split("\t")
        yield ts, url, (raw / fn).read_text(encoding="utf-8", errors="replace")


def build(raws: list[pathlib.Path], out: pathlib.Path) -> dict:
    snaps, kotid, vac = [], {}, {}
    stats = {"captures": 0, "not_jsonp": 0, "feed": 0, "detail": 0, "kotid": 0, "other": 0}
    for ts, url, text in (c for raw in raws for c in captures(raw)):
        stats["captures"] += 1
        date = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"
        if "dtLediga" in text:  # 2007–2014 server-rendered page
            feed = sa.parse_old_page(text)
            if feed.rows:
                stats["old_page"] = stats.get("old_page", 0) + 1
                if feed.total is not None:
                    vac[ts] = feed.total
                for r in feed.rows:
                    snaps.append(
                        {**r, "capture_ts": ts, "capture_date": date, "kind": "old_page",
                         "deadline": None, "feed_total": feed.total, "feed_rows": len(feed.rows)}
                    )  # fmt: skip
            else:
                stats["other"] += 1
            continue
        try:
            feed = sa.parse_feed(text)
        except sa.NotJsonp:
            stats["not_jsonp"] += 1
            continue
        n = sa.vacancy_count(text)
        if n is not None:
            vac[ts] = n
        if feed.rows:
            stats["feed"] += 1
            for r in feed.rows:
                snaps.append(
                    {**r, "capture_ts": ts, "capture_date": date, "kind": "feed",
                     "deadline": None, "feed_total": feed.total, "feed_rows": len(feed.rows)}
                )  # fmt: skip
            continue
        k = sa.parse_kotid(text)
        if k:
            stats["kotid"] += 1
            area = sa.area_code(url)
            for r in k:
                key = (area, r["type"], r["period_from"], r["period_to"])
                kotid.setdefault(key, {**r, "area_code": area, "capture_ts": ts})
            continue
        d = sa.parse_detail(text)
        if d:
            stats["detail"] += 1
            base = d["listing"] or {"objekt_nr": d["objekt_nr"]}
            snaps.append(
                {**base, "capture_ts": ts, "capture_date": date, "kind": "detail",
                 "top_days": d["top_days"], "applicants": d["applicants"],
                 "deadline": d["deadline"], "feed_total": None, "feed_rows": None}
            )  # fmt: skip
            continue
        stats["other"] += 1

    # the same capture can sit in two raw dirs (and a 2009 page repeats rows): count it once
    seen, unique, before = set(), [], len(snaps)
    for r in snaps:
        key = (r["capture_ts"], r["objekt_nr"], r["kind"])
        if key not in seen:
            seen.add(key)
            unique.append(
                {**r, "hours_to_deadline": hours_to_deadline(r["deadline"], r["capture_ts"])}
            )
    snaps = sorted(unique, key=lambda r: (r["capture_ts"], r["objekt_nr"] or ""))
    stats["duplicates_dropped"] = before - len(snaps)
    write(out / "sssb_snapshots.csv", SNAP_FIELDS, snaps)

    # one row per listing: objekt_nr is reused over the years, so key on move-in too
    by: dict[tuple, list[dict]] = {}
    for r in snaps:
        by.setdefault((r["objekt_nr"], r.get("move_in")), []).append(r)
    listings = []
    for (nr, move_in), rs in by.items():
        info = next((r for r in reversed(rs) if r.get("area")), rs[-1])
        last = rs[-1]
        listings.append(
            {
                "objekt_nr": nr, "move_in": move_in, "area": info.get("area"),
                "area_code": info.get("area_code"), "address": info.get("address"),
                "type": info.get("type"), "size_m2": info.get("size_m2"), "rent": info.get("rent"),
                "floor": info.get("floor"), "flags": info.get("flags"),
                "published": next((r["published"] for r in rs if r.get("published")), None),
                "deadline": next((r["deadline"] for r in rs if r.get("deadline")), None),
                "first_seen": rs[0]["capture_date"], "last_seen": last["capture_date"],
                "n_snapshots": len(rs),
                "last_top_days": last["top_days"], "last_applicants": last["applicants"],
                "max_top_days": max((r["top_days"] for r in rs if r["top_days"] is not None),
                                    default=None),
                "max_applicants": max(r["applicants"] or 0 for r in rs),
            }
        )  # fmt: skip
    listings.sort(key=lambda r: (r["first_seen"], r["objekt_nr"] or ""))
    write(out / "sssb_listings.csv", list(listings[0]) if listings else [], listings)

    krows = sorted(kotid.values(), key=lambda r: (r["period_to"] or "", r["area_code"] or ""))
    write(
        out / "sssb_area_kotid.csv",
        ["period_from", "period_to", "area_code", "type", "avg_days", "min_days", "max_days",
         "capture_ts"],
        krows,
    )  # fmt: skip
    write(
        out / "sssb_vacancies.csv",
        ["capture_ts", "capture_date", "vacant"],
        [{"capture_ts": t, "capture_date": f"{t[:4]}-{t[4:6]}-{t[6:8]}", "vacant": n}
         for t, n in sorted(vac.items())],
    )  # fmt: skip
    stats.update(snapshots=len(snaps), listings=len(listings), kotid_rows=len(krows))
    return stats


def write(path: pathlib.Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    *raws, out = sys.argv[1:]
    print(build([pathlib.Path(r) for r in raws], pathlib.Path(out)))
