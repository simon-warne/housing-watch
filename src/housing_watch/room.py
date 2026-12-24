"""The facts behind a room brief (M10, Simon 2026-12-24), for the /room skill.

Run on the Mac only: the facts hold my queue days and destinations, so they go to the private
Housing folder and stdout gets the file's path, nothing else. The listing comes from the public
history; SSSB gets at most one detail request per 30 min (cached), SL's open journey planner
gives travel times (cached per building). Floor plans are linked, never fetched: their host's
robots.txt says no. What can't be read is listed under "unknown", never guessed.

    uv run python -m housing_watch.room <SSSB link or objektNr>
"""

import argparse
import html
import json
import os
import re
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import date, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any, TextIO

import yaml

from housing_watch import sssb
from housing_watch.config import Config, ConfigError, QueueDays, load_config, load_queue_days
from housing_watch.digest_md import NAMES, Run, _write, fetch_history, read_keychain
from housing_watch.history import latest, open_db, sssb_periods_since
from housing_watch.http import open_without_redirects
from housing_watch.rules import classify
from housing_watch.run import CONFIG
from housing_watch.sssb import STOCKHOLM, Listing, ParseError

HOME = Path.home() / "Documents" / "Personal" / "Housing" / "_claude" / "rooms"
CACHE = Path.home() / "Library" / "Application Support" / "housing-watch" / "room"
GAP = timedelta(minutes=30)  # CLAUDE.md: SSSB at most every 30 min
KEEP = timedelta(days=60)  # travel times and building profiles: re-check after this
RECENT = timedelta(days=90)
WIDGETS = ("objektpubliceringstexter", "objektdokument")
SL = "https://journeyplanner.integration.sl.se/v2/"
SL_AGENT = "housing-watch/0.1"

_ID = re.compile(r"\d{4}-\d{4}-\d{3,4}")
_NR = re.compile(r'<dd class="ObjektNummer">\s*([^<\s]+)\s*</dd>')
_SECTION = re.compile(r"<h4>(.*?)</h4>(.*?)(?=<h4>|</div>|\Z)", re.DOTALL)
_DOCUMENT = re.compile(r'DokumentItem (Typ\w+)".*?href="([^"]+)"', re.DOTALL)
# A note about the contract, recognised or not. Anything else (broadband, lift) is ignored.
_ABOUT_CONTRACT = re.compile(
    r"att ta del av|important to read|besittningsskydd|security of tenure|tidsbest|tidsbegr"
    r"|evakuering|max \d+ år|signera ett",
    re.IGNORECASE,
)
_WAIVER = re.compile(r"avstående från besittningsskydd", re.IGNORECASE)

Get = Callable[[str], str]


class Contract(StrEnum):
    STANDARD = "standard"
    NO_RIGHT = "no right to stay"  # avstående från besittningsskydd
    LEAVE_EARLY = "may have to leave early"  # the same, and SSSB already plans for it
    FIXED = "fixed term"
    UNKNOWN = "unknown"


_WORST_FIRST = (Contract.UNKNOWN, Contract.FIXED, Contract.LEAVE_EARLY, Contract.NO_RIGHT)


def parse_target(raw: str) -> tuple[str | None, str | None]:
    """(objektNr, None) or (None, refid) from what Simon pastes."""
    raw = raw.strip()
    if _ID.fullmatch(raw):
        return raw, None
    try:
        return None, sssb.refid_of(raw)
    except ValueError:
        raise ValueError("expected an SSSB listing link or an objektNr") from None


# --- SSSB's detail answer ---
def _text(fragment: str) -> str:
    plain = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"</?a\b[^>]*>", "", fragment)))
    return re.sub(r"\s+", " ", plain).strip()


def parse_notes(raw: str | None) -> list[tuple[str, str]] | None:
    """SSSB's notes as (heading, text); None when the answer has no notes field at all."""
    if raw is None:
        return None
    found = [(_text(h), _text(b)) for h, b in _SECTION.findall(raw)]
    return found or ([("", _text(raw))] if _text(raw) else [])


def contract(notes: Sequence[tuple[str, str]] | None, flags: Sequence[str]) -> Contract:
    """The contract type, from SSSB's own wording. Unrecognised wording is unknown."""
    if notes is None:
        return Contract.UNKNOWN
    kinds = set()
    for heading, text in notes:
        if not _ABOUT_CONTRACT.search(f"{heading} {text}"):
            continue
        if re.search(r"tidsbest|tidsbegr", f"{heading} {text}", re.IGNORECASE):
            kinds.add(Contract.FIXED)
        elif not _WAIVER.search(text):
            kinds.add(Contract.UNKNOWN)
        else:
            leave = re.search(r"\bflytta", text, re.IGNORECASE)
            kinds.add(Contract.LEAVE_EARLY if leave else Contract.NO_RIGHT)
    if kinds:
        return next(k for k in _WORST_FIRST if k in kinds)
    limited = any(re.search(r"max \d+ år", f, re.IGNORECASE) for f in flags)
    return Contract.UNKNOWN if limited else Contract.STANDARD


def _documents(raw: str | None) -> dict[str, str]:
    """Links to SSSB's floor plan of the building and the plan of the room. Never fetched."""
    names = {"TypVanrit": "floor_plan", "TypOrit": "room_plan"}
    out = {}
    for kind, href in _DOCUMENT.findall(raw or ""):
        url = urllib.parse.urljoin("https://minasidor.sssb.se/", html.unescape(href))
        if kind in names and url.startswith("https://"):
            out[names[kind]] = url
    return out


def _detail_id(body: str) -> str:
    info = (sssb.load_jsonp(body).get("html") or {}).get("objektinformation@lagenheter")
    m = _NR.search(info) if isinstance(info, str) else None
    if not m:
        raise ParseError("objektinformation@lagenheter", None, why="no objektNr")
    return m.group(1)


class DetailReader:
    """At most one SSSB request per GAP, whatever is asked; the last answer per room is kept."""

    def __init__(self, cache: Path, get: Get, now: datetime):
        self.cache, self.get, self.now = cache, get, now
        self.clock = cache / "last-sssb-request"
        self.problem = ""

    def next_read(self) -> datetime:
        if not self.clock.exists():
            return self.now
        return datetime.fromisoformat(self.clock.read_text(encoding="utf-8")) + GAP

    def _kept(self, objekt_nr: str | None, refid: str) -> dict | None:
        paths = [self.cache / f"{objekt_nr}.json"] if objekt_nr else self.cache.glob("*-*-*.json")
        for p in paths:
            if p.exists():
                entry = json.loads(p.read_text(encoding="utf-8"))
                if objekt_nr or entry["refid"] == refid:
                    return entry
        return None

    def read(self, objekt_nr: str | None, refid: str) -> dict | None:
        """{"id", "refid", "read_at", "body"}, or None with the reason in `problem`."""
        kept = self._kept(objekt_nr, refid)
        if kept and self.now - datetime.fromisoformat(kept["read_at"]) < GAP:
            return kept
        if self.now < (free := self.next_read()):
            at = free.astimezone(STOCKHOLM).strftime("%H:%M")
            self.problem = f"SSSB was read less than 30 min ago; next read possible at {at}"
            return kept
        _write(self.clock, self.now.isoformat())  # before the request: a failed one counts too
        try:
            body = self.get(sssb.detail_widgets_url(refid, WIDGETS))
            nr = _detail_id(body)
            if objekt_nr and nr != objekt_nr:
                raise ParseError("objektNr", nr, objekt_nr, why="wrong object")
        except (OSError, ParseError) as e:
            self.problem = f"SSSB's page couldn't be read ({type(e).__name__})"
            return kept
        entry = {"id": nr, "refid": refid, "read_at": self.now.isoformat(), "body": body}
        _write(self.cache / f"{nr}.json", json.dumps(entry, ensure_ascii=False))
        return entry


# --- rent and queue ---
def yearly_rent(rent: int, flags: Sequence[str]) -> dict[str, int]:
    """Corridor rooms marked "10 mån hyra" have no rent in June and July."""
    months = 10 if any(re.match(r"10 mån", f, re.IGNORECASE) for f in flags) else 12
    return {
        "per_month": rent,
        "months_charged": months,
        "per_year": rent * months,
        "average_per_month": round(rent * months / 12),
    }


def recent(hist: sqlite3.Connection, x: Listing, mine: int, now: datetime) -> dict[str, Any]:
    """The last leader of each listing of the same area and type that closed in the last 90 days."""
    tops = sorted(
        y.top_days
        for y, removed in sssb_periods_since(hist, now - RECENT, now)
        if removed and (y.area, y.type) == (x.area, x.type) and y.top_days is not None
    )
    out: dict[str, Any] = {"days_back": RECENT.days, "closed": len(tops)}
    if tops:
        out |= {"lowest": tops[0], "median": round(statistics.median(tops)), "highest": tops[-1]}
        out["i_would_have_led"] = sum(mine > t for t in tops)
        out["note"] = "last leader seen, not the winner: a leader can decline"
    return out


# --- travel ---
def sl_get(url: str, *, opener=open_without_redirects) -> str:
    """A plain GET to SL's journey planner, never anything else."""
    if not url.startswith(SL):
        raise ValueError("sl_get only fetches SL's journey planner")
    req = urllib.request.Request(url, headers={"User-Agent": SL_AGENT}, method="GET")
    with opener(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def _coord(lat: float, lon: float) -> str:
    return f"{lon}:{lat}:WGS84[dd.ddddd]"


def _find(building: str, city: str, get: Get) -> tuple[float, float]:
    name = re.sub(r"(\d+) ([A-Z])$", r"\1\2", building) + (f", {city}" if city else "")
    params = {"name_sf": name, "type_sf": "any", "any_obj_filter_sf": 12}
    found = json.loads(get(f"{SL}stop-finder?{urllib.parse.urlencode(params)}"))["locations"]
    street = re.sub(r" \d.*", "", building).casefold()
    for loc in found:
        if loc.get("streetName", "").casefold() == street and loc["type"] == "singlehouse":
            return loc["coord"][0], loc["coord"][1]
    raise LookupError("SL doesn't know the address")


def _route(legs: Sequence[dict]) -> str:
    """ "walk 4 · Metro 14 6 · walk 3": minutes last, walks in a row added up."""
    out: list[tuple[str, float]] = []
    for leg in legs:
        t = leg.get("transportation") or {}
        kind = (t.get("product") or {}).get("name", "?")
        name = "walk" if kind == "footpath" else f"{kind} {t.get('disassembledName', '')}".strip()
        minutes = leg.get("duration", 0) / 60
        if name == "walk" and out and out[-1][0] == "walk":
            minutes += out.pop()[1]
        out.append((name, minutes))
    return " · ".join(f"{name} {round(m)}" for name, m in out)


def travel(building: str, city: str, places: dict, now: datetime, get: Get, pause) -> dict:
    """Door to door on a Tuesday 3–4 weeks ahead, arriving by `arrive_by`: SL's fastest trip."""
    day = now.astimezone(STOCKHOLM).date() + timedelta(days=21)
    day += timedelta(days=(1 - day.weekday()) % 7)
    lat, lon = _find(building, city, get)
    to = {}
    for d in places["destinations"]:
        pause(1)
        params = {
            "type_origin": "coord",
            "name_origin": _coord(lat, lon),
            "type_destination": "coord",
            "name_destination": _coord(d["lat"], d["lon"]),
            "calc_number_of_trips": 3,
            "language": "en",
            "itd_date": day.strftime("%Y%m%d"),
            "itd_time": places["arrive_by"].replace(":", ""),
            "itd_trip_date_time_dep_arr": "arr",
        }
        trips = json.loads(get(f"{SL}trips?{urllib.parse.urlencode(params)}"))["journeys"]
        best = min(trips, key=lambda t: t["tripDuration"])
        to[d["name"]] = {
            "minutes": round(best["tripDuration"] / 60),
            "changes": best["interchanges"],
            "route": _route(best["legs"]),
        }
    when = f"arriving by {places['arrive_by']} on {day.isoformat()}"
    return {"to": to, "when": when, "source": "SL journey planner", "read_at": now.isoformat()}


def _travel_cached(
    building: str, city: str, home: Path, cache: Path, now: datetime, get: Get, pause
) -> tuple[dict, str]:
    """(travel, "") or ({"to": {}}, why it is unknown). Only a full answer is kept."""
    settings = home / "settings.json"
    if not settings.exists():
        return {"to": {}}, "travel: no destinations set (settings.json)"
    places = json.loads(settings.read_text(encoding="utf-8"))
    kept = cache / f"travel {building.replace('/', '-')}.json"
    if kept.exists():
        old = json.loads(kept.read_text(encoding="utf-8"))
        fresh = now - datetime.fromisoformat(old["travel"]["read_at"]) < KEEP
        if fresh and old["places"] == places:
            return old["travel"], ""
    try:
        got = travel(building, city, places, now, get, pause)
    except (OSError, LookupError, ValueError, TypeError) as e:
        return {"to": {}}, f"travel: SL gave no usable answer ({type(e).__name__})"
    _write(kept, json.dumps({"places": places, "travel": got}, ensure_ascii=False))
    return got, ""


# --- building profiles ---
def find_profile(home: Path, area: str, building: str, today: date) -> dict | None:
    """The profile whose front matter covers this building, and whether it is due a re-check."""
    for p in sorted((home / "buildings").glob("*.md")):
        parts = p.read_text(encoding="utf-8").split("---\n", 2)
        front = yaml.safe_load(parts[1]) if len(parts) == 3 and not parts[0] else None
        if not isinstance(front, dict) or front.get("area") != area:
            continue
        addresses = front.get("addresses")
        if addresses == "all" or (isinstance(addresses, list) and building in addresses):
            checked = date.fromisoformat(str(front["checked"]))
            old = today - checked > KEEP
            return {"path": str(p), "checked": checked.isoformat(), "recheck": old}
    return None


# --- everything together ---
def _city(body: dict) -> str:
    info = (body.get("data") or {}).get("objektinformation@lagenheter") or {}
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(info.get("kartURL") or "").query).get("q", [""])
    return q[0].rsplit(",", 1)[1].strip() if "," in q[0] else ""


def facts(
    hist: sqlite3.Connection,
    x: Listing,
    entry: dict | None,
    problem: str,
    cfg: Config,
    queue: QueueDays,
    now: datetime,
) -> tuple[dict[str, Any], str]:
    """Everything except travel and the profile, and the city for the travel lookup."""
    today = now.astimezone(STOCKHOLM).date()
    row = hist.execute("SELECT removed_at FROM listings WHERE id = ?", (x.id,)).fetchone()
    unknown = [problem] if problem else []
    notes, links, city, deadline = None, {"listing": x.detail_url}, "", None
    if entry:
        body = sssb.load_jsonp(entry["body"])
        page = body.get("html") or {}
        notes, city = parse_notes(page.get("objektpubliceringstexter")), _city(body)
        links |= _documents(page.get("objektdokument"))
        try:
            live = sssb.parse_detail(body, x.id)
            deadline = live.deadline
            x = replace(x, top_days=live.top_days, applicants=live.applicants)
        except ParseError as e:
            unknown.append(f"deadline and live queue: {e.field} not recognised")
    kind = contract(notes, x.flags)
    if kind == Contract.UNKNOWN:
        unknown.append("contract type: " + ("read the notes" if notes else "SSSB's notes not read"))
    mine = queue.on(today)
    v = classify(x, cfg, mine)
    return {
        "built": now.isoformat(),
        "open": row["removed_at"] is None,
        "listing": {
            "id": x.id,
            "area": x.area,
            "address": x.address,
            "type": x.type,
            "size_m2": x.size_m2,
            "floor": x.floor,
            "flags": list(x.flags),
            "move_in": x.move_in.isoformat(),
            "published": x.published.isoformat(),
            "source": "SSSB's list, from the watch's history",
        },
        "contract": {
            "kind": kind,
            "notes": [{"heading": h, "text": t} for h, t in notes or []],
            "source": "SSSB's notes on the listing",
            "read_at": entry["read_at"] if entry else None,
        },
        "rent": yearly_rent(x.rent, x.flags),
        "queue": {
            "top_days": x.top_days,
            "applicants": x.applicants,
            "my_days": mine,
            "my_days_at_deadline": queue.on(deadline.date()) if deadline else None,
            "status": v.status,
            "deadline": deadline.isoformat() if deadline else None,
            "recent": recent(hist, x, mine, now),
        },
        "fit": {
            "watched_type": v.category == "alert",
            "move_in_in_window": v.in_window,
            "rent_within_max": x.rent <= cfg.rent_max,
            "rent_cap_here": cfg.stretch_cap(x.area) or cfg.rent_max,
        },
        "links": links,
        "unknown": unknown,
    }, city


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] = os.environ,
    run: Run = subprocess.run,
    get: Get = sssb.http_get,
    sl_get: Get = sl_get,
    now: datetime | None = None,
    stdout: TextIO = sys.stdout,
    pause: Callable[[float], None] = time.sleep,
) -> int:
    ap = argparse.ArgumentParser(prog="room", description=__doc__.split("\n")[0])
    ap.add_argument("target", help="an SSSB listing link, or its objektNr")
    ap.add_argument("--home", type=Path, default=HOME)
    ap.add_argument("--cache", type=Path, default=CACHE)
    ap.add_argument("--history", type=Path, help="use this history.sqlite, don't fetch")
    ap.add_argument(
        "--secrets-from-env", action="store_true", help="read the names from the environment"
    )
    args = ap.parse_args(argv)
    now = now or datetime.now(STOCKHOLM)
    try:
        objekt_nr, refid = parse_target(args.target)
        cfg = load_config(CONFIG)
        secrets = (
            {k: env[k] for k in NAMES if k in env} if args.secrets_from_env else read_keychain(run)
        )
        queue = load_queue_days(secrets)
        reader = DetailReader(args.cache, get, now)
        with tempfile.TemporaryDirectory() as tmp:
            hist = open_db(args.history or fetch_history(Path(tmp), run))
            try:
                f, city = _room(hist, objekt_nr, refid, reader, cfg, queue, now)
            finally:
                hist.close()
        area, building = f["listing"]["area"], f["listing"]["address"].split(" / ")[0]
        f["travel"], why = _travel_cached(building, city, args.home, args.cache, now, sl_get, pause)
        f["profile"] = find_profile(args.home, area, building, now.astimezone(STOCKHOLM).date())
        f["unknown"] += [why] if why else []
        f["unknown"] += [] if f["profile"] else [f"no building profile for {building}"]
        out = args.home / "facts" / f"{f['listing']['id']}.json"
        _write(out, json.dumps(f, ensure_ascii=False, indent=1))
    except (ConfigError, RuntimeError, ValueError) as e:
        print(f"room: {e}", file=stdout)
        return 1
    print(out, file=stdout)
    return 0


def _room(
    hist: sqlite3.Connection,
    objekt_nr: str | None,
    refid: str | None,
    reader: DetailReader,
    cfg: Config,
    queue: QueueDays,
    now: datetime,
) -> tuple[dict[str, Any], str]:
    entry = None
    if objekt_nr is None:
        entry = reader.read(None, refid)
        if entry is None:
            raise RuntimeError(f"can't tell which room the link is: {reader.problem}")
        objekt_nr = entry["id"]
    x = latest(hist, objekt_nr)
    if x is None:
        raise RuntimeError(f"{objekt_nr} isn't in the watch's history yet (it runs at :07 and :37)")
    gone = hist.execute("SELECT removed_at FROM listings WHERE id = ?", (x.id,)).fetchone()[0]
    if entry is None and not gone:
        entry = reader.read(x.id, sssb.refid_of(x.detail_url))
    problem = "no longer on SSSB's list" if gone else reader.problem
    return facts(hist, x, entry, problem, cfg, queue, now)


if __name__ == "__main__":
    sys.exit(main())
