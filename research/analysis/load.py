"""history-analysis: loaders. Local files only, all read-only.

- our own public `history.sqlite` (a copy of the `data` branch at a recorded commit);
- the cleaned history CSVs in `research/history/`;
- two unlicensed collectors (Svadola/sssb-stats, ivarhak/Nästet) and BF's per-flat table,
  read in place outside git: only aggregates of them may be written anywhere public.
"""

import csv
import json
import pathlib
import re
import sqlite3

from research.analysis import agg

_BOOKED = re.compile(
    r"bokats av (\d+) person(?:er)?, varav den med flest ködagar just nu har (\d+)"
)
NOT_BOOKED = "Detta objekt har ännu inte bokats."


def csv_rows(path: pathlib.Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _query(db: pathlib.Path, sql: str) -> list[dict]:
    conn = sqlite3.connect(f"{pathlib.Path(db).resolve().as_uri()}?mode=ro", uri=True)
    try:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute(sql)]
    finally:
        conn.close()


def own_sssb(db: pathlib.Path) -> tuple[list[dict], list[dict]]:
    """Our SSSB presence periods and observations (one row per distinct state)."""
    periods = _query(
        db,
        "SELECT listing_id, first_seen, removed_at FROM sssb_periods "
        "ORDER BY listing_id, first_seen",
    )
    observations = _query(
        db,
        "SELECT listing_id, seen_at, area, address, type, published, top_days, applicants, rent "
        "FROM observations ORDER BY listing_id, seen_at, id",
    )
    return periods, observations


def _last_state(db: pathlib.Path, prefix: str, cols: str) -> list[dict]:
    return _query(
        db,
        f"SELECT o.listing_id, l.first_seen, l.removed_at, o.seen_at, {cols} "
        f"FROM {prefix}_listings l JOIN {prefix}_observations o ON o.id = "
        f"(SELECT MAX(id) FROM {prefix}_observations WHERE listing_id = l.id) ORDER BY l.id",
    )


def own_bf(db: pathlib.Path) -> list[dict]:
    """Each BF listing's last state; `top_dates` are the longest queue dates among applicants
    (None = detail page never fetched, [] = fetched and nobody shown)."""
    rows = _last_state(
        db, "bf", "o.type, o.rooms, o.district, o.municipality, o.deadline, o.top_dates_json"
    )
    for r in rows:
        raw = r.pop("top_dates_json")
        r["top_dates"] = None if raw is None else json.loads(raw)
    return rows


def own_fv(db: pathlib.Path) -> list[dict]:
    """Each Förvaltaren listing's last state (top points only when its detail page was read)."""
    return _last_state(db, "fv", "o.area, o.rooms, o.applicants, o.deadline, o.top_points")


def sssb_stats(root: pathlib.Path) -> list[dict]:
    """Svadola/sssb-stats: one row per listing (objektNr + publication date).

    `final_*` is its last sample before the deadline. `status_*` is SSSB's status line read at
    a poll after the deadline (retried for some days while it says "not booked"; the time of
    the read is not stored). Nobody applying gives None days, as in our own data.
    """
    out = []
    for path in sorted((pathlib.Path(root) / "data" / "listings").glob("*.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        final = d.get("slutresultat")
        status = d.get("bokadStatus")
        m = _BOOKED.search(status or "")
        if status and not m and status != NOT_BOOKED:
            raise ValueError(f"{path.name}: unknown status line {status!r}")
        applicants = final["antal_sokande"] if final else None
        rent = re.sub(r"\D", "", d.get("hyra") or "")
        out.append(
            {
                "key": f"{d['objektNr']}__{d['publiceratDatum']}",
                "objekt_nr": d["objektNr"],
                "published": d["publiceratDatum"],
                "area": d["omrade"],
                "type": agg.sssb_type(d["typ"]),
                "deadline": d["deadline"],
                "closed": final is not None,
                "final_days": final["kodagar"] if final and applicants else None,
                "final_applicants": applicants,
                "final_ts": final["ts"] if final else None,
                "status_days": int(m.group(2)) if m else None,
                "status_applicants": int(m.group(1)) if m else (0 if status else None),
                # the listing's own facts, for session D's features (absent in old test data)
                "vaning": d.get("vaning"),
                "hiss": d.get("hiss"),
                "rent": int(rent) if rent else None,
                "size": d.get("yta"),
                "move_in": d.get("inflyttningDatum"),
                "text": d.get("publiceringstexter"),
                "images": d.get("bildFiler"),
                "lat": d.get("lat"),
                "lon": d.get("lon"),
                "building": (d.get("adress") or "").partition(" / ")[0] or None,
            }
        )
    return out


def sssb_snapshots(root: pathlib.Path) -> dict[str, list[tuple[str, int | None, int]]]:
    """sssb-stats' hourly samples (denser near deadlines): listing key → (ts, days, applicants)."""
    out: dict[str, list] = {}
    for path in sorted((pathlib.Path(root) / "data" / "snapshots").glob("*.csv")):
        for r in csv_rows(path):
            days = int(r["kodagar"]) if r["kodagar"] not in ("", None) else None
            out.setdefault(r["listing_key"], []).append((r["ts"], days, int(r["antal_sokande"])))
    return out


def nastet(root: pathlib.Path) -> list[dict]:
    """ivarhak/Nästet (`data` branch): every closing of an SSSB unit in Stockholm."""
    path = pathlib.Path(root) / "history" / "stockholm" / "units.json"
    units = json.loads(path.read_text(encoding="utf-8"))
    return [
        {
            "unit": unit,
            "closed_at": c["closed_at"],
            "final_days": c.get("final_days"),
            "first_seen": c["first_seen"],
        }
        for unit, closings in units.items()
        if unit.startswith("sssb-")
        for c in closings
        if c.get("closed_at")  # a listing still open has no closing yet
    ]


def nastet_unit(area: str, address: str) -> str:
    """Nästet's unit name for one of our listings: "Street 1 / 1203" in Area →
    "sssb-Area-Street 1-1203"."""
    street, _, flat = address.partition(" / ")
    return f"sssb-{area}-{street}-{flat}"


def bf_perflat(path: pathlib.Path) -> list[dict]:
    """BF's per-flat lettings (outside git): only the columns the aggregates need."""
    return [
        {
            "let_year": int(r["let_year"]),
            "kommun": r["kommun"],
            "stadsdel": r["stadsdel"],
            "rooms": r["rooms"],
            "type": r["type"],
            "queue_years": float(r["queue_years"]),
            "rent": int(r["rent"]) if r.get("rent") else None,
            "let_date": r["let_date"],
            "floor": r.get("floor"),
        }
        for r in csv_rows(path)
    ]
