"""The facts behind a room brief (M10, Simon 2026-12-24), for the /room skill.

Run on the Mac only: the facts hold my queue days and destinations, so they go to the private
Housing folder and stdout gets the file's path, nothing else. The listing comes from the public
history; SSSB gets at most one detail request per 30 min (cached), SL's open journey planner
gives travel times (cached per building). Floor plans are linked, never fetched: their host's
robots.txt says no. What can't be read is listed under "unknown", never guessed.

    uv run python -m housing_watch.room <SSSB link or objektNr>
"""

import argparse
import fcntl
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
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from http.client import HTTPException
from pathlib import Path
from typing import Any, TextIO

import yaml

from housing_watch import sssb
from housing_watch.config import Config, ConfigError, QueueDays, load_config, load_queue_days
from housing_watch.digest_md import NAMES, Run, _write, fetch_history, read_keychain
from housing_watch.history import deadline as watch_deadline
from housing_watch.history import latest, open_db, sssb_periods_since
from housing_watch.http import open_without_redirects
from housing_watch.rules import classify, sssb_in_time
from housing_watch.run import CONFIG
from housing_watch.sssb import STOCKHOLM, Listing, ParseError

HOME = Path.home() / "Documents" / "Personal" / "Housing" / "_claude" / "rooms"
CACHE = Path.home() / "Library" / "Application Support" / "housing-watch" / "room"
GAP = timedelta(minutes=30)  # CLAUDE.md: SSSB at most every 30 min
KEEP = timedelta(days=60)  # travel times and building profiles: re-check after this
RECENT = timedelta(days=90)
OLD_HISTORY = timedelta(hours=3)  # the watch runs every 30 min and leaders gain a day at midnight
WIDGETS = ("objektpubliceringstexter", "objektdokument")
SL = "https://journeyplanner.integration.sl.se/v2/"
SL_AGENT = "housing-watch/0.1"

_ID = re.compile(r"\d{4}-\d{4}-\d{3,4}")
_NR = re.compile(r'<dd class="ObjektNummer">\s*([^<\s]+)\s*</dd>')
# A note starts at a heading, or at a new block without one.
_NOTE = re.compile(r"<h[1-6][^>]*>(.*?)</h[1-6]>|<div[^>]*>", re.DOTALL)
_DOCUMENT = re.compile(r'DokumentItem (Typ\w+)".*?href="([^"]+)"', re.DOTALL)
# Notes that say nothing about the contract: every other kind seen June-December 2026, by heading,
# or by how they start if they have none. A note that isn't on this list makes the contract
# unknown, so a new wording is never missed.
_HARMLESS = re.compile(
    r"bredband ingår|individuell (mätning|elmätning|varmvattenmätning)|hiss(ar)?$"
    r"|nyrenoverad bostad|viktig information gällande angiven hyra|q-märkt fastighet"
    r"|sanering av pcb-fogar|kommande fasadrenovering|bostad i mark(plan|nivå)"
    r"|tidigare avtalsstart är möjlig|förråd saknas|rum med kakelugn|kollektivt boende"
    r"|rum i dubblett|bilderna är endast i illustrativt syfte|med reservation för avvikelser"
    r"|underhåll av fasaden|för bilder, se|vänligen notera att (bostaden ligger|fastigheten är)",
    re.IGNORECASE,
)
# Words about the contract, which count even under a harmless heading.
_ABOUT_CONTRACT = re.compile(
    r"besittningsskydd|security of tenure|tidsbest|tidsbegr|evakuering|upphör|flytta|signera ett"
    r"|(max|högst|längst) (\d+|ett|två|tre|fyra) (år|mån)",
    re.IGNORECASE,
)
_WAIVER = re.compile(r"avstående från besittningsskydd", re.IGNORECASE)
_LEAVE = re.compile(r"\bflytta|\blämna|renover|stambyt|evakuer", re.IGNORECASE)
_KNOWN_FLAGS = re.compile(r"10 mån hyra|elström ingår", re.IGNORECASE)

Get = Callable[[str], str]


class Contract(StrEnum):
    STANDARD = "standard"
    NO_RIGHT = "no right to stay"  # avstående från besittningsskydd
    LEAVE_EARLY = "may have to leave early"  # the same, and SSSB already plans for it
    FIXED = "fixed term"
    UNKNOWN = "unknown"


# A clause SSSB states wins over a note that isn't recognised; facts() still flags that note.
_WORST_FIRST = (Contract.FIXED, Contract.LEAVE_EARLY, Contract.NO_RIGHT, Contract.UNKNOWN)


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


def parse_notes(raw: Any) -> list[tuple[str, str]] | None:
    """SSSB's notes as (heading, text), with no text left out; None when they can't be read."""
    if not isinstance(raw, str):
        return None
    parts = ["", *_NOTE.split(raw)]  # heading (None for a block), text, heading, text...
    notes = [(_text(h or ""), _text(b)) for h, b in zip(parts[::2], parts[1::2], strict=True)]
    return [n for n in notes if any(n)]


def _note_kind(heading: str, text: str) -> Contract | None:
    """What one note says about the contract; None if nothing, UNKNOWN if it isn't recognised."""
    both = f"{heading} {text}"
    if _HARMLESS.match(heading or text) and not _ABOUT_CONTRACT.search(both):
        return None
    if re.search(r"tidsbest|tidsbegr", both, re.IGNORECASE):
        return Contract.FIXED
    if not _WAIVER.search(text):
        return Contract.UNKNOWN
    return Contract.LEAVE_EARLY if _LEAVE.search(both) else Contract.NO_RIGHT


def contract(notes: Sequence[tuple[str, str]] | None, flags: Sequence[str]) -> Contract:
    """The contract type, from SSSB's own wording. Anything unrecognised is never "standard"."""
    if notes is None:
        return Contract.UNKNOWN
    kinds = {_note_kind(heading, text) for heading, text in notes}
    if found := next((k for k in _WORST_FIRST if k in kinds), None):
        return found
    return Contract.STANDARD if all(map(_KNOWN_FLAGS.fullmatch, flags)) else Contract.UNKNOWN


def _documents(raw: str | None) -> dict[str, str]:
    """Links to SSSB's floor plan of the building and the plan of the room. Never fetched."""
    names = {"TypVanrit": "floor_plan", "TypOrit": "room_plan"}
    out = {}
    for kind, href in _DOCUMENT.findall(raw if isinstance(raw, str) else ""):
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

    def _next_read(self) -> datetime:
        if not self.clock.exists():
            return self.now
        try:
            last = datetime.fromisoformat(self.clock.read_text(encoding="utf-8"))
        except ValueError:  # damaged: the file's own time says when it was written
            last = datetime.fromtimestamp(self.clock.stat().st_mtime, UTC)
        return last + GAP

    def _claim(self) -> datetime | None:
        """Take this half hour's request, or say when the next one is free. Locked, so two runs
        at once can't both take it; written before the request, so a failed one counts too."""
        self.cache.mkdir(parents=True, exist_ok=True)
        with (self.cache / "lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self.now < (free := self._next_read()):
                return free
            _write(self.clock, self.now.isoformat())
        return None

    def _kept(self, objekt_nr: str | None, refid: str) -> dict | None:
        paths = [self.cache / f"{objekt_nr}.json"] if objekt_nr else self.cache.glob("*-*-*.json")
        for p in paths:
            try:
                entry = json.loads(p.read_text(encoding="utf-8"))
                datetime.fromisoformat(entry["read_at"])
                mine = entry["id"] == objekt_nr if objekt_nr else entry["refid"] == refid
                if mine and entry["body"]:
                    return entry
            except OSError, ValueError, KeyError, TypeError:
                continue  # missing or damaged: as if never read
        return None

    def read(self, objekt_nr: str | None, refid: str) -> dict | None:
        """{"id", "refid", "read_at", "body"}, however old, or None. `problem` says why it isn't
        from now; the caller decides what an old answer may still be used for."""
        kept = self._kept(objekt_nr, refid)
        if kept and self.now - datetime.fromisoformat(kept["read_at"]) < GAP:
            return kept
        if free := self._claim():
            at = free.astimezone(STOCKHOLM).strftime("%H:%M")
            self.problem = f"SSSB was read less than 30 min ago; next read possible at {at}"
            return kept
        try:
            body = self.get(sssb.detail_widgets_url(refid, WIDGETS))
            nr = _detail_id(body)
            if objekt_nr and nr != objekt_nr:
                raise ParseError("objektNr", nr, objekt_nr, why="wrong object")
        except (OSError, HTTPException, ParseError) as e:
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


def recent(hist: sqlite3.Connection, x: Listing, queue: QueueDays, now: datetime) -> dict[str, Any]:
    """The last leader of each listing of the same area and type that closed in the last 90 days,
    against the days I had on its closing day."""
    closed = [
        (y.top_days, queue.on(removed.astimezone(STOCKHOLM).date()))
        for y, removed in sssb_periods_since(hist, now - RECENT, now)
        if removed and (y.area, y.type) == (x.area, x.type)
    ]
    tops = sorted(top for top, _ in closed if top is not None)
    out: dict[str, Any] = {"days_back": RECENT.days, "closed": len(closed)}
    out["no_applicants"] = len(closed) - len(tops)
    if tops:
        out |= {"lowest": tops[0], "median": round(statistics.median(tops)), "highest": tops[-1]}
    out["i_would_have_led"] = sum(top is None or mine > top for top, mine in closed)
    out["note"] = "last leader seen, not the winner; my days are those of each closing day"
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
    """The building's coordinates; LookupError unless street, number and town all match."""
    m = re.fullmatch(r"(\D+?) (\d+) ?([A-Z]?)", building)
    if not m or not city:
        raise LookupError("no full address")
    want = (m[1].casefold(), (m[2] + m[3]).casefold(), city.casefold())
    params = {"name_sf": f"{m[1]} {m[2]}{m[3]}, {city}", "type_sf": "any", "any_obj_filter_sf": 12}
    for loc in json.loads(get(f"{SL}stop-finder?{urllib.parse.urlencode(params)}"))["locations"]:
        street, town = loc.get("streetName") or "", (loc.get("parent") or {}).get("name") or ""
        number = (loc.get("buildingNumber") or "").replace(" ", "")
        if (street.casefold(), number.casefold(), town.casefold()) == want and loc.get("coord"):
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
    try:
        places = json.loads(settings.read_text(encoding="utf-8"))
        datetime.strptime(places["arrive_by"], "%H:%M")
        [(d["name"], float(d["lat"]), float(d["lon"])) for d in places["destinations"]]
    except ValueError, KeyError, TypeError:
        return {"to": {}}, "travel: settings.json can't be read"
    kept = cache / f"travel {building.replace('/', '-')}.json"
    try:
        old = json.loads(kept.read_text(encoding="utf-8"))
        fresh = now - datetime.fromisoformat(old["travel"]["read_at"]) < KEEP
        if fresh and old["places"] == places:
            return old["travel"], ""
    except OSError, ValueError, KeyError, TypeError:
        pass  # never asked, or damaged: ask again
    if not city:
        return {"to": {}}, "travel: SSSB's page is needed first, for the town"
    try:
        got = travel(building, city, places, now, get, pause)
    except (OSError, HTTPException, LookupError, ValueError, TypeError, AttributeError) as e:
        return {"to": {}}, f"travel: SL gave no usable answer ({type(e).__name__})"
    _write(kept, json.dumps({"places": places, "travel": got}, ensure_ascii=False))
    return got, ""


# --- building profiles ---
def find_profile(
    home: Path, area: str, building: str, today: date
) -> tuple[dict | None, list[str]]:
    """The profile whose front matter covers this building (and whether it is due a re-check),
    and the names of profiles that can't be read."""
    broken = []
    for p in sorted((home / "buildings").glob("*.md")):
        try:
            front = yaml.safe_load(p.read_text(encoding="utf-8").split("---\n", 2)[1])
            covers, addresses = front["area"] == area, front["addresses"]
            checked = date.fromisoformat(str(front["checked"]))
        except OSError, yaml.YAMLError, LookupError, ValueError, TypeError:
            broken.append(f"building profile {p.name} can't be read")
            continue
        if covers and (addresses == "all" or building in addresses):
            recheck = today - checked > KEEP
            found = {"path": str(p), "checked": checked.isoformat(), "recheck": recheck}
            return found, broken
    return None, [*broken, f"no building profile for {building}"]


# --- everything together ---
def _city(body: dict) -> str:
    info = (body.get("data") or {}).get("objektinformation@lagenheter") or {}
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(info.get("kartURL") or "").query).get("q", [""])
    return q[0].rsplit(",", 1)[1].strip() if "," in q[0] else ""


def _listed_since(hist: sqlite3.Connection, objekt_nr: str) -> datetime:
    row = hist.execute(
        "SELECT MAX(first_seen) FROM sssb_periods WHERE listing_id = ?", (objekt_nr,)
    ).fetchone()
    return datetime.fromisoformat(row[0])


def _history_time(hist: sqlite3.Connection) -> datetime:
    """The last change the watch recorded; the leaders' days alone change every night."""
    row = hist.execute(
        "SELECT MAX(MAX(seen_at), (SELECT COALESCE(MAX(removed_at), '') FROM listings)) "
        "FROM observations"
    ).fetchone()
    return datetime.fromisoformat(row[0])


def facts(
    hist: sqlite3.Connection,
    x: Listing,
    gone: bool,
    entry: dict | None,
    problem: str,
    cfg: Config,
    queue: QueueDays,
    now: datetime,
) -> tuple[dict[str, Any], str]:
    """Everything except travel and the profile, and the town for the travel lookup."""
    as_of = _history_time(hist)
    unknown = [problem] if problem else []
    if now - as_of > OLD_HISTORY:
        unknown.append(f"anything after {_day(as_of)}: the watch's history stops there")
    notes, links, city, queue_read = None, {"listing": x.detail_url}, "", as_of
    deadline = watch_deadline(hist, x.id)
    read_at = datetime.fromisoformat(entry["read_at"]) if entry else None
    if read_at and read_at < _listed_since(hist, x.id):
        read_at = None  # an answer about an earlier listing of the same room
    if read_at:
        body = sssb.load_jsonp(entry["body"])
        page = body.get("html") or {}
        notes, city = parse_notes(page.get("objektpubliceringstexter")), _city(body)
        links |= _documents(page.get("objektdokument"))
        if now - read_at >= GAP:  # the notes may still hold; the queue and deadline don't
            unknown.append(f"changes to SSSB's notes since {_day(read_at)}")
        else:
            try:
                live = sssb.parse_detail(body, x.id)
                deadline, queue_read = live.deadline, read_at
                x = replace(x, top_days=live.top_days, applicants=live.applicants)
            except ParseError as e:
                unknown.append(f"live queue: {e.field} not recognised")
    if deadline is None:
        unknown.append("deadline: not read yet")
    kind = contract(notes, x.flags)
    if notes is None:
        unknown.append("contract type: SSSB's notes not read")
    elif kind == Contract.UNKNOWN or Contract.UNKNOWN in {_note_kind(*n) for n in notes}:
        unknown.append("contract: some notes or flags aren't recognised, read them")
    mine = queue.on(now.astimezone(STOCKHOLM).date())
    v = classify(x, cfg, mine)
    by = deadline.astimezone(STOCKHOLM) if deadline else None
    return {
        "built": now.isoformat(),
        "open": not gone,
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
            "read_at": as_of.isoformat(),
        },
        "contract": {
            "kind": kind,
            "notes": [{"heading": h, "text": t} for h, t in notes or []],
            "source": "SSSB's notes on the listing",
            "read_at": read_at.isoformat() if read_at else None,
        },
        "rent": yearly_rent(x.rent, x.flags) | {"read_at": as_of.isoformat()},
        "queue": {
            "top_days": x.top_days,
            "applicants": x.applicants,
            "read_at": queue_read.isoformat(),
            "my_days": mine,
            "my_days_at_deadline": queue.on(by.date()) if by else None,
            "status": v.status,
            "deadline": by.isoformat() if by else None,
            "recent": recent(hist, x, queue, now),
        },
        "fit": {
            "watched_type": v.category == "alert",
            "move_in_in_window": sssb_in_time(x, cfg),  # a fixed-term room may start earlier
            "rent_within_max": x.rent <= cfg.rent_max,
            "rent_cap_here": cfg.stretch_cap(x.area) or cfg.rent_max,
        },
        "links": links,
        "unknown": unknown,
    }, city


def _day(at: datetime) -> str:
    return at.astimezone(STOCKHOLM).strftime("%Y-%m-%d %H:%M")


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
        today = now.astimezone(STOCKHOLM).date()
        f["profile"], missing = find_profile(args.home, area, building, today)
        f["unknown"] += ([why] if why else []) + missing
        out = args.home / "facts" / f"{f['listing']['id']}.json"
        _write(out, json.dumps(f, ensure_ascii=False, indent=1))
    except (ConfigError, RuntimeError, ValueError, OSError, sqlite3.Error) as e:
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
    return facts(hist, x, bool(gone), entry, problem, cfg, queue, now)


if __name__ == "__main__":
    sys.exit(main())
