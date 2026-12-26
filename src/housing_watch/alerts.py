"""The alerts of PRD §4 (SSSB, BF, Förvaltaren, Akademisk kvart), their wording, and dedupe via
state.db (M3).

state.db holds the alert log, the heartbeat's failure streak and (v2) each SSSB listing's last
state, so a repeated state alerts again (plan watch-hardening, Simon 2026-12-17). It reveals
which listings I could win (so my queue days) and BOOKED_IDS, so it is never committed in the
clear (M4 encrypts it). The public history DB is only read here.

Sending is a callable (`send(alert)`), so M4 plugs in ntfy and tests plug in a fake.
"""

import sqlite3
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from housing_watch.ak import CONTRACT, HOUSING, AkAd
from housing_watch.bf import BASE as BF_BASE
from housing_watch.bf import BfDetail, BfListing, bf_deadline
from housing_watch.config import Config, FvPoints, QueueDays
from housing_watch.fv import FvListing, fv_deadline
from housing_watch.fv import detail_url as fv_url
from housing_watch.heimstaden import LIST_URL as HS_LIST_URL
from housing_watch.history import (
    active,
    ak_seen_since,
    bf_active,
    bf_seen_since,
    fv_active,
    fv_seen_since,
    hs_seen_since,
    sbs_seen_since,
    sssb_deadlines,
    sssb_periods_since,
)
from housing_watch.rules import (
    CHANCE,
    FV_CHANCE,
    AkVerdict,
    BfStatus,
    BfVerdict,
    FvStatus,
    FvVerdict,
    Status,
    Verdict,
    ak_classify,
    bf_classify,
    bf_rank_key,
    classify,
    fixed_term,
    fv_classify,
    fv_rank_key,
    hs_classify,
    rank_key,
    sbs_classify,
    sssb_in_time,
)
from housing_watch.sbs import BASE as SBS_BASE
from housing_watch.sssb import STOCKHOLM, Contract, Listing

GRACE = timedelta(minutes=30)  # a late GitHub run still gets the last call
DIGEST_CATCH_UP = timedelta(hours=24)
LIVE_WINDOW = timedelta(hours=48)  # PRD §1: live top days this close to a deadline
ORDER = {
    "last_call": 0,
    "lead_lost": 1,
    "lead_regained": 1,
    "winnable": 2,
    "first_come": 2,
    "new": 2,
    "heartbeat": 3,
    "setup": 3,
    "digest": 4,
}

STATE_VERSION = 2
STATE_SCHEMA = """
CREATE TABLE IF NOT EXISTS alerts (
    id         INTEGER PRIMARY KEY,
    listing_id TEXT,
    kind       TEXT NOT NULL,
    state_key  TEXT NOT NULL,
    sent_at    TEXT NOT NULL,
    message    TEXT NOT NULL
);
-- COALESCE: a plain UNIQUE treats NULLs as distinct, so heartbeat alerts would never dedupe.
CREATE UNIQUE INDEX IF NOT EXISTS alerts_dedupe
    ON alerts (COALESCE(listing_id, ''), kind, state_key);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""
# v2 (plan watch-hardening): one row per active SSSB listing. `state`: winnable | tied | quiet,
# or held | lost when booked. Each change of state starts a new `episode`; a new `published`
# (a re-listing) starts again at 0.
LISTING_STATES = """
CREATE TABLE IF NOT EXISTS listing_states (
    listing_id TEXT PRIMARY KEY,
    published  TEXT NOT NULL,
    state      TEXT NOT NULL,
    episode    INTEGER NOT NULL,
    since      TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class Alert:
    kind: str  # last_call | lead_lost | lead_regained | winnable | first_come | new (AK) |
    # heartbeat | setup | digest
    listing_id: str | None
    state_key: str  # with kind and listing_id: one alert per listing and state
    priority: str  # urgent | high | low
    title: str
    body: str
    url: str | None
    compact_body: str | None = None  # core message if optional text exceeds the push limit


@dataclass(frozen=True)
class Dispatched:
    sent: list[Alert]
    failed: list[tuple[Alert, Exception]]


def open_state(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version > STATE_VERSION:
        conn.close()
        raise RuntimeError(f"state DB v{version} is newer than this code (v{STATE_VERSION})")
    if version < STATE_VERSION:
        # v0: a new DB. v1 → v2 adds listing_states; v1's alert keys stay valid (episode 0).
        conn.executescript((STATE_SCHEMA if version == 0 else "") + LISTING_STATES)
        conn.execute(f"PRAGMA user_version = {STATE_VERSION}")
        conn.commit()
    return conn


# --- wording ---
def _kr(n: int) -> str:
    return f"{n:,} kr"


def _when(dt: datetime) -> str:
    d = dt.astimezone(STOCKHOLM)
    return f"{d:%a} {d.day} {d:%b %H:%M}"


def _floor(n: float) -> str:
    return "ground floor" if n == 0 else f"floor {n}"


def _link(url: str) -> str:
    """SSSB's detaljUrl is http://; the site serves https, so the tap link uses that."""
    return "https://" + url.removeprefix("http://") if url.startswith("http://") else url


def _head(x: Listing) -> str:
    return f"{x.area}, {x.type}, {_kr(x.rent)}"


def _applicants(n: int) -> str:
    return f"{n} applicant" + ("" if n == 1 else "s")


def _marks(v: Verdict) -> str:
    m = [s for s, on in (("tied", v.status == Status.TIED), ("over budget", v.over_budget)) if on]
    return f" ({', '.join(m)})" if m else ""


def _left(delta: timedelta) -> str:
    h, m = divmod(int(delta.total_seconds() // 60), 60)
    return " ".join(p for p in (f"{h} h" if h else "", f"{m} min" if m else "") if p) or "now"


def _episode_key(base: str, episode: int) -> str:
    """Episode 0 keeps the pre-v2 key, so an upgrade resends nothing."""
    return base if episode == 0 else f"{base}#{episode}"


FIXED_TERM_NOTE = "Fixed term: you keep your days only if you stay the whole period"
TERMS_UNCLEAR = "Contract terms unclear: check the listing"
TERMS_NOTES = {
    Contract.STANDARD: None,
    Contract.LEAVE_EARLY: "May have to leave early: renovation planned",
    Contract.NO_RIGHT: "No right to stay: SSSB can end the contract",
    Contract.FIXED: FIXED_TERM_NOTE,
}


def _terms(x: Listing) -> list[str]:
    """The contract line of an SSSB alert, none for a standard contract. Terms not read yet
    count as unclear: silence would look like a standard contract (Simon, 2026-12-25)."""
    note = FIXED_TERM_NOTE if fixed_term(x) else TERMS_NOTES.get(x.contract, TERMS_UNCLEAR)
    return [note] if note else []


def _winnable(v: Verdict, mine: int, dl: datetime | None, episode: int = 0) -> Alert:
    x = v.listing
    flags = f" ({', '.join(x.flags)})" if x.flags else ""
    if x.top_days is None:
        days = f"No bookings yet · you have {mine}"
    else:
        days = f"Top {x.top_days} vs your {mine} · {_applicants(x.applicants)}"
    lines = [
        f"{x.area} · {x.address}, {_floor(x.floor)}",
        f"{_kr(x.rent)}/month{flags} · move-in {x.move_in.isoformat()}",
        days,
    ]
    if dl:
        lines.append(f"Book by {_when(dl)}")
    lines += _terms(x)
    return Alert(
        kind="winnable",
        listing_id=x.id,
        state_key=_episode_key(f"{v.status}@{x.published.isoformat()}", episode),
        priority="high",
        title=f"Winnable{_marks(v)}: {_head(x)}",
        body="\n".join(lines),
        url=_link(x.detail_url),
    )


def _last_call(v: Verdict, mine: int, dl: datetime, now: datetime, cfg: Config) -> Alert:
    x = v.listing
    local, today = dl.astimezone(STOCKHOLM), now.astimezone(STOCKHOLM).date()
    day = "today" if local.date() == today else f"{local:%a} {local.day} {local:%b}"
    if x.top_days is None:
        lead = f"no bookings yet, you have {mine}"
    elif v.status == Status.TIED:
        lead = f"you are tied {mine} vs {x.top_days} · {_applicants(x.applicants)}"
    else:
        lead = f"you lead {mine} vs {x.top_days} · {_applicants(x.applicants)}"
    return Alert(
        kind="last_call",
        listing_id=x.id,
        state_key=dl.astimezone(UTC).isoformat(),
        priority="urgent",
        title=f"LAST CALL, closes {local:%H:%M}{_marks(v)}: {_head(x)}",
        body=f"Closes {local:%H:%M} {day} (in {_left(dl - now)}) · {lead}\n"
        f"{x.address}, {_floor(x.floor)} · move-in {x.move_in.isoformat()}"
        + "".join(f"\n{line}" for line in _terms(x)),
        url=_link(x.detail_url),
    )


def _lead_lost(x: Listing, mine: int, dl: datetime | None, episode: int = 0) -> Alert:
    closes = f" · closes {_when(dl)}" if dl else ""
    return Alert(
        kind="lead_lost",
        listing_id=x.id,
        state_key=_episode_key(f"lost@{x.published.isoformat()}", episode),
        priority="high",
        title=f"Lead lost: {x.area}, {x.address}",
        body=f"Top is now {x.top_days}, you have {mine} · {_applicants(x.applicants)}{closes}",
        url=_link(x.detail_url),
    )


def _lead_regained(x: Listing, mine: int, dl: datetime | None, episode: int) -> Alert:
    closes = f" · closes {_when(dl)}" if dl else ""
    return Alert(
        kind="lead_regained",
        listing_id=x.id,
        state_key=_episode_key(f"regained@{x.published.isoformat()}", episode),
        priority="high",
        title=f"Lead regained: {x.area}, {x.address}",
        body=f"You're top again with {mine} days · {_applicants(x.applicants)}{closes}",
        url=_link(x.detail_url),
    )


# --- deciding ---
def _rollover(now: datetime) -> bool:
    """00:00–01:00 Stockholm: my +1 queue day has landed, but SSSB adds its +1 to some
    listings one run later (23:07 and 23:37 UTC in the history). A change of state seen in
    this hour is held back to the 01:07 run (review of plan watch-hardening)."""
    return now.astimezone(STOCKHOLM).hour == 0


def _logged_episode(state: sqlite3.Connection, x: Listing, pub: str) -> int:
    """The highest episode already in the alert log for this listing and `published`, so a
    listing back after a run off the list doesn't reuse a key that was already sent."""
    keys = state.execute(
        "SELECT state_key FROM alerts WHERE listing_id = ? AND kind IN "
        "('winnable', 'lead_lost', 'lead_regained') AND state_key LIKE ?",
        (x.id, f"%@{pub}%"),
    ).fetchall()
    # "tied@<pub>" is episode 0 (also every v1 key), "tied@<pub>#2" episode 2.
    return max((int(k.partition("#")[2] or 0) for (k,) in keys), default=0)


def _track(
    state: sqlite3.Connection | None, x: Listing, new: str, now: datetime
) -> tuple[int, str | None] | None:
    """Store the listing's state for this run; return (episode, previous state), or None
    when a change is held back in the rollover hour (keep quiet, keep the old state).

    A change of state starts a new episode. A first sighting or a re-listing (new
    `published`) starts with no previous state, at the highest episode already logged for it
    (0 for a new listing, and for every listing on the upgrade from v1). Without a state DB:
    always (0, None).
    """
    if state is None:
        return 0, None
    pub = x.published.isoformat()
    row = state.execute(
        "SELECT published, state, episode FROM listing_states WHERE listing_id = ?", (x.id,)
    ).fetchone()
    if row is not None and row["published"] == pub and row["state"] == new:
        return row["episode"], row["state"]
    fresh = row is None or row["published"] != pub
    if not fresh and _rollover(now):
        return None
    episode, prev = (
        (_logged_episode(state, x, pub), None) if fresh else (row["episode"] + 1, row["state"])
    )
    with state:
        state.execute(
            "INSERT INTO listing_states (listing_id, published, state, episode, since) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(listing_id) DO UPDATE SET "
            "published = excluded.published, state = excluded.state, "
            "episode = excluded.episode, since = excluded.since",
            (x.id, pub, new, episode, now.astimezone(UTC).isoformat()),
        )
    return episode, prev


def _prune(state: sqlite3.Connection | None, active_ids: set[str]) -> None:
    if state is None:
        return
    gone = [
        (r["listing_id"],)
        for r in state.execute("SELECT listing_id FROM listing_states")
        if r["listing_id"] not in active_ids
    ]
    if gone:
        with state:
            state.executemany("DELETE FROM listing_states WHERE listing_id = ?", gone)


def _mine(queue: QueueDays, now: datetime) -> int:
    if now.tzinfo is None:
        raise ValueError("now must be tz-aware")
    return queue.on(now.astimezone(STOCKHOLM).date())


def listing_alerts(
    hist: sqlite3.Connection,
    cfg: Config,
    queue: QueueDays,
    booked: frozenset[str],
    now: datetime,
    skip: frozenset[str] = frozenset(),
    state: sqlite3.Connection | None = None,
) -> list[Alert]:
    """Winnable, last call, lead lost and lead regained for every active listing, urgent
    first, then by rank.

    Call this only after a successful run: on a failed run the DB still holds the previous
    state, which may be stale. `skip`: listings whose detail page failed this run get no
    winnable or last call (their figure may be stale: M4's false-winnable risk). Lead lost
    still counts, since a stale figure can only be too low (Simon, 2026-11-28); for the same
    reason it never counts as the lead regained.

    `state` (state.db v2): each listing's state is stored, and a change of state is a new
    alert, so tied → winnable → tied pings three times (plan watch-hardening). Without it,
    each state alerts once per listing, as before.
    """
    mine = _mine(queue, now)
    window = timedelta(hours=cfg.last_call_hours) + GRACE
    out: list[tuple[tuple, Alert]] = []
    listed = active(hist)
    for x, dl in listed:
        v = classify(x, cfg, mine)
        if x.id in booked:
            # My own booking makes me the top applicant; only someone with more days matters.
            lost = x.top_days is not None and x.top_days > mine
            if x.id in skip and not lost:
                continue  # a stale figure can't prove the lead is back: keep the old state
            tracked = _track(state, x, "lost" if lost else "held", now)
            if tracked is None:
                continue
            episode, prev = tracked
            if lost:
                out.append((rank_key(v), _lead_lost(x, mine, dl, episode)))
            elif prev == "lost":
                out.append((rank_key(v), _lead_regained(x, mine, dl, episode)))
            continue
        if x.id in skip:
            continue  # its figure may be stale: keep the old state
        if dl and dl <= now:
            continue  # closed: SSSB may still list it, but booking is over (no false "winnable")
        alertable = v.eligible and v.ahead
        tracked = _track(state, x, str(v.status) if alertable else "quiet", now)
        if tracked is None or not alertable:
            continue
        episode = tracked[0]
        if dl and dl - now <= window:
            out.append((rank_key(v), _last_call(v, mine, dl, now, cfg)))  # replaces "winnable"
        else:
            out.append((rank_key(v), _winnable(v, mine, dl, episode)))
    _prune(state, {x.id for x, _ in listed})
    out.sort(key=lambda p: (ORDER[p[1].kind], p[0]))
    return [a for _, a in out]


def _digest_moment(cfg: Config, now: datetime) -> datetime:
    """The most recent configured digest time (weekday + HH:MM, Stockholm) at or before now."""
    local = now.astimezone(STOCKHOLM)
    back = (local.weekday() - cfg.digest_weekday) % 7
    moment = datetime.combine(local.date() - timedelta(days=back), cfg.digest_time, STOCKHOLM)
    if moment > local:
        moment = datetime.combine(moment.date() - timedelta(days=7), cfg.digest_time, STOCKHOLM)
    return moment


@dataclass(frozen=True)
class DigestRow:
    text: str
    url: str


@dataclass(frozen=True)
class Pick:
    """An open room to apply for: a line in the Sunday push (plan digest-push)."""

    text: str
    url: str
    deadline: datetime | None


@dataclass(frozen=True)
class Early:
    """An open room I could win within rent.max, but its move-in is before the window. SSSB only:
    BF and FV ad pages with such a move-in are never read again, so their queue is stale."""

    area: str
    rent: int


@dataclass(frozen=True)
class Section:
    """One source in the weekly digest: summary lines, the listed rows, the rows only counted in
    the summary (over budget, after the window, other type), and the title's suffix (M7). For
    the push: `picks`, `early`, and `also` (a source that never alerts: open rooms that fit)."""

    name: str
    head: tuple[str, ...]
    rows: tuple[DigestRow, ...]
    counted: tuple[DigestRow, ...]
    title: str
    picks: tuple[Pick, ...] = ()
    early: tuple[Early, ...] = ()
    also: tuple[str, int] | None = None


@dataclass(frozen=True)
class Digest:
    week: str  # "2026-W48"
    moment: datetime  # the digest time that ends the week (Stockholm)
    since: datetime  # 7 days before
    title: str
    sections: tuple[Section, ...]  # SSSB first; other sources only with rows
    early_before: str  # the month the move-in window starts, "April"

    @property
    def head(self) -> list[str]:
        return [line for s in self.sections for line in s.head]

    @property
    def body(self) -> str:
        """Every summary line, then every listed row: the full digest as text, never cut."""
        return "\n".join(self.head + [r.text for s in self.sections for r in s.rows])

    # --- the Sunday push, also the top of the Mac file (Simon, 2026-12-23) ---
    @property
    def picks(self) -> list[Pick]:
        """Every open room to apply for, first deadline first, unknown deadlines last."""
        found = [p for s in self.sections for p in s.picks]
        return sorted(found, key=lambda p: (p.deadline is None, p.deadline or self.moment))

    @property
    def push_title(self) -> str:
        n = len(self.picks)
        return f"Week {self.moment.isocalendar().week}: {n or 'nothing'} to apply for"

    @property
    def push_notes(self) -> list[str]:
        """The lines under the rooms: could win but too early, and sources that never alert."""
        early = [e for s in self.sections for e in s.early]
        also = [s.also for s in self.sections if s.also and s.also[1]]
        notes = [_early_line(early, self.early_before)] if early else []
        if also:
            notes.append("Also in the full list: " + ", ".join(f"{a} {n}" for a, n in also) + ".")
        return notes


PUSH_ROOMS = 5  # rooms, and areas in the "before April" line


def _early_line(early: list[Early], month: str) -> str:
    areas = sorted(Counter(e.area for e in early).items(), key=lambda p: (-p[1], p[0]))
    rent = _kr(min(e.rent for e in early))
    if len(early) == 1:
        return f"1 room you could win, but move-in is before {month}: {areas[0][0]}. {rent}."
    where = [f"{a} {n}" for a, n in areas[:PUSH_ROOMS]]
    if (rest := len(areas) - PUSH_ROOMS) > 0:
        where.append(f"{rest} other area" + ("" if rest == 1 else "s"))
    return (
        f"{len(early)} rooms you could win, but move-in is before {month}: "
        f"{', '.join(where)}. From {rent}."
    )


# Short names for the push; any other type is shown as it is.
PUSH_KINDS = {
    "rum i korridor": "corridor",
    "studentkorridor": "corridor",
    "studentlägenhet": "student flat",
    "ungdomslägenhet": "youth flat",
    "1 rum & pentry": "studio",
    "1 rum & kök": "studio",
    "1 rum o kokvrå": "studio",
    "1 rum o kök": "studio",
}


def _pick(
    area: str, kind: str, source: str, rent: int, dl: datetime | None, tags: Iterable[str], url: str
) -> Pick:
    kind = PUSH_KINDS.get(kind.casefold(), kind)
    parts = [f"{area} {kind}{f' ({source})' if source else ''}, {_kr(rent)}"]
    if dl:
        parts.append(f"by {_day(dl.astimezone(STOCKHOLM).date())}")
    if tags := ", ".join(tags):
        parts.append(tags)
    return Pick(" · ".join(parts), url, dl)


def _queue_tags(v: BfVerdict | FvVerdict, dl: datetime, at: datetime) -> list[str]:
    """BF and FV: a tie may be my own application, and the queue is on the ad page, which is
    read once and then only in the last LIVE_WINDOW (run.pick_bf_details)."""
    tags = []
    if v.status == "tied":
        tags.append("tied (maybe you)")
    elif v.status == "no applicants shown":
        tags.append("no applicants shown")
    if dl - at > LIVE_WINDOW and v.status != BfStatus.FIRST_COME:
        tags.append("check queue")
    return tags + (["over budget"] if getattr(v, "over_budget", False) else [])


AFTER_WINDOW = "after the move-in window"


def build_digest(
    hist: sqlite3.Connection,
    cfg: Config,
    queue: QueueDays,
    booked: frozenset[str],
    now: datetime,
    bf_since: date | None = None,
    fv_points: FvPoints | None = None,
    moment: datetime | None = None,
) -> Digest:
    """The whole weekly digest for the week ending at `moment` (default: the latest digest
    time at or before now). A past week, or the latest one from 24 h after its end, shows
    each listing as known at its end: nothing first seen, changed or removed later. SSSB uses
    each period's last state by the cutoff."""
    latest = _digest_moment(cfg, now)
    moment = moment or latest
    # Current data only as long as the push could still go out; later it is a past week.
    fresh = moment == latest and now.astimezone(UTC) - moment.astimezone(UTC) <= DIGEST_CATCH_UP
    until = None if fresh else moment
    at = until or now
    since = datetime.combine(moment.date() - timedelta(days=7), cfg.digest_time, STOCKHOLM)
    mine = _mine(queue, moment)
    # All closures contribute to the range; each ID contributes only its latest
    # period to the listing count and the Markdown rows.
    latest_by_id = {}
    winning: dict[str, list[int]] = defaultdict(list)
    for listing, removed in sssb_periods_since(hist, since, moment):
        verdict = classify(listing, cfg, mine)
        latest_by_id[listing.id] = (verdict, removed)
        if removed and verdict.category == "alert" and listing.top_days is not None:
            winning[listing.area].append(listing.top_days)
    rows = list(latest_by_id.values())
    ranges = [
        f"{a} {min(d)}–{max(d)}" if min(d) != max(d) else f"{a} {d[0]}"
        for a, d in sorted(winning.items(), key=lambda p: (cfg.tier(p[0]), p[0]))
    ]
    open_ahead = sum(
        1
        for v, removed in rows
        if not removed and v.eligible and v.ahead and v.listing.id not in booked
    )
    # For the push: open now and not booked by me already. `at`, not `moment`: the counts end at
    # the digest time, but this run's own fetch comes after it and decides what I can book.
    deadlines = sssb_deadlines(hist, at)
    current = {x.id: (x, removed) for x, removed in sssb_periods_since(hist, since, at)}
    chances = [
        (v, dl)
        for x, removed in current.values()
        if not removed
        and x.id not in booked
        and (v := classify(x, cfg, mine)).ahead
        and ((dl := deadlines.get(x.id)) is None or dl > at)
    ]
    chances.sort(key=lambda p: rank_key(p[0]))
    # Move-in before the window: listed (Simon, 2026-11-26). After it: counted only.
    shown = sorted(
        (p for p in rows if p[0].listing.move_in <= cfg.move_in_to),
        key=lambda p: (not sssb_in_time(p[0].listing, cfg), rank_key(p[0])),
    )
    late = sorted((p for p in rows if p not in shown), key=lambda p: rank_key(p[0]))

    head = ["Winning days by area: " + (" · ".join(ranges) or "none closed this week")]
    if late:
        head.append(f"{len(late)} more after the move-in window")

    def row(v: Verdict, removed, prefix=""):
        return DigestRow(
            prefix + _digest_line(v, removed, booked, cfg), _link(v.listing.detail_url)
        )

    sssb = Section(
        "SSSB",
        tuple(head),
        tuple(row(v, r) for v, r in shown),
        tuple(row(v, r, f"{AFTER_WINDOW}: ") for v, r in late),
        "",
        picks=tuple(
            _pick(
                x.area,
                x.type,
                "",
                x.rent,
                dl,
                (["tied"] if v.status == Status.TIED else [])
                + (["over budget"] if v.over_budget else [])
                + (["fixed term"] if fixed_term(x) else []),
                _link(x.detail_url),
            )
            for v, dl in chances
            if v.eligible and (x := v.listing)
        ),
        early=tuple(
            Early(v.listing.area, v.listing.rent)
            for v, _ in chances
            if v.category == "alert"
            and not v.eligible  # a fixed-term room is a pick already
            and v.listing.move_in < cfg.move_in_from
            and v.listing.rent <= cfg.rent_max
        ),
    )
    others = [
        _fv_digest(hist, cfg, _fv_mine(fv_points, at), since, at, until),
        _sbs_digest(hist, cfg, since, until),
        _hs_digest(hist, cfg, since, until),
        _ak_digest(hist, cfg, since, until),
        _bf_digest(hist, cfg, bf_since, since, at, until),
    ]
    sections = (sssb, *(s for s in others if s is not None))
    week = moment.isocalendar()
    return Digest(
        week=f"{week.year}-W{week.week:02d}",
        moment=moment,
        since=since,
        title=f"Weekly digest, week {week.week}: {len(rows)} seen, {open_ahead} winnable"
        + "".join(s.title for s in sections),
        sections=sections,
        early_before=f"{cfg.move_in_from:%B}",
    )


def digest_alert(
    hist: sqlite3.Connection,
    cfg: Config,
    queue: QueueDays,
    booked: frozenset[str],
    now: datetime,
    bf_since: date | None = None,
    fv_points: FvPoints | None = None,
) -> Alert | None:
    """The weekly digest push, due from the digest time until 24 h later (catch-up for late
    runs). Only the rooms to apply for, what I could win too early, and where the full list is
    (Simon, 2026-12-23): the counts and winning ranges are in the Mac file (M7)."""
    moment = _digest_moment(cfg, now)
    if now.astimezone(UTC) - moment.astimezone(UTC) > DIGEST_CATCH_UP:
        return None
    d = build_digest(hist, cfg, queue, booked, now, bf_since, fv_points)
    lines = [f"• {p.text}" for p in d.picks[:PUSH_ROOMS]]
    if len(d.picks) > PUSH_ROOMS:
        lines.append(f"+{len(d.picks) - PUSH_ROOMS} more")
    return Alert(
        kind="digest",
        listing_id=None,
        state_key=d.week,
        priority="low",
        title=d.push_title,
        body="\n".join([*lines, *d.push_notes, f"Full list on the Mac: {d.week}"]),
        url=None,
    )


def _digest_line(v: Verdict, removed: datetime | None, booked: frozenset[str], cfg: Config):
    x = v.listing
    kind = f"other type: {x.type}" if v.category == "other" else x.type
    tags = [str(v.status)]
    if x.rent > cfg.rent_max and v.category != "digest":  # 2+ rooms: rent would be shared
        tags.append("over budget")
    if x.id in booked:
        tags.append("booked")
    if removed:
        tags.append("closed")
    if fixed_term(x):
        tags.append("fixed term")
    if x.move_in < cfg.move_in_from:
        early = "" if sssb_in_time(x, cfg) else "early "
        tags.append(f"{early}move-in {x.move_in.isoformat()}")
    top = x.top_days if x.top_days is not None else "none"
    return f"{x.area}, {kind}, {_kr(x.rent)} · top {top} · {', '.join(tags)}"


# --- Bostadsförmedlingen (M5 part B) ---
def _bf_kind(x: BfListing) -> str:
    return "Bostad snabbt" if x.bostad_snabbt else x.type


def _bf_head(x: BfListing) -> str:
    rent = _kr(x.rent) if x.rent is not None else "rent unknown"
    return f"{x.district}, {_bf_kind(x)}, {rent}"


def _bf_where(x: BfListing) -> str:
    return x.address + (f", {_floor(x.floor)}" if x.floor is not None else "")


def _bf_marks(v: BfVerdict) -> str:
    m = [
        s
        for s, on in (
            ("tied", v.status == BfStatus.TIED),
            ("no applicants shown", v.status == BfStatus.NO_APPLICANTS_SHOWN),
            ("over budget", v.over_budget),
        )
        if on
    ]
    return f" ({', '.join(m)})" if m else ""


def _day(d: date) -> str:
    return f"{d:%a} {d.day} {d:%b}"


def _bf_lines(v: BfVerdict, since: date) -> list[str]:
    x, d = v.listing, v.detail
    lines = [f"{x.district} · {_bf_where(x)}", f"{_kr(x.rent)}/month · move-in {d.move_in}"]
    if v.status == BfStatus.FIRST_COME:
        lines.append("Bostad snabbt: first come, queue time not needed · apply early")
    elif d.top_dates:
        lines.append(f"Top queue since {min(d.top_dates)} vs yours {since}")
    else:
        lines.append(f"No applicants shown · yours {since}")
    lines.append(f"Apply by {_day(x.deadline)}")
    return lines


def _bf_alert(v: BfVerdict, since: date, now: datetime, window: timedelta) -> Alert | None:
    x, d = v.listing, v.detail
    dl = bf_deadline(x.deadline)
    if dl <= now:
        return None
    url = BF_BASE + x.url
    lid = f"bf:{x.id}"
    if v.status == BfStatus.FIRST_COME:
        return Alert(
            kind="first_come",
            listing_id=lid,
            state_key=f"first@{x.advertised_from.isoformat()}",
            priority="high",
            title=f"BF · First come{_bf_marks(v)}: {_bf_head(x)}",
            body="\n".join(_bf_lines(v, since)),
            url=url,
        )
    if dl - now <= window:
        local, today = dl.astimezone(STOCKHOLM), now.astimezone(STOCKHOLM).date()
        day = "today" if local.date() == today else _day(local.date())
        if not d.top_dates:
            lead = f"no applicants shown, yours {since}"
        else:
            word = "tied" if v.status == BfStatus.TIED else "you lead"
            lead = f"{word}: yours {since} vs top {min(d.top_dates)}"
        return Alert(
            kind="last_call",
            listing_id=lid,
            state_key=dl.astimezone(UTC).isoformat(),
            priority="urgent",
            title=f"BF · LAST CALL, closes {local:%H:%M}{_bf_marks(v)}: {_bf_head(x)}",
            body=f"Closes {local:%H:%M} {day} (in {_left(dl - now)}) · {lead}\n"
            f"{_bf_where(x)} · move-in {d.move_in}",
            url=url,
        )
    if v.status == BfStatus.NO_APPLICANTS_SHOWN:
        return None  # last call only (Simon, 2026-11-26)
    return Alert(
        kind="winnable",
        listing_id=lid,
        state_key=f"{v.status}@{x.advertised_from.isoformat()}",
        priority="high",
        title=f"BF · Winnable{_bf_marks(v)}: {_bf_head(x)}",
        body="\n".join(_bf_lines(v, since)),
        url=url,
    )


def _bf_conditions_line(conditions: tuple[str, ...]) -> str:
    link_hint = "Alla villkor i annonsen."
    shown = []
    for condition in conditions:
        summary = " · ".join([*shown, condition])
        if len(summary.encode("utf-8")) > 240:
            break
        if condition:
            shown.append(condition)
    if shown:
        return "Anmälningsvillkor: " + " · ".join(shown) + ". " + link_hint
    return link_hint


def bf_listing_alerts(
    hist: sqlite3.Connection,
    cfg: Config,
    since: date | None,
    fresh: Mapping[str, BfDetail] | frozenset[str],
    now: datetime,
) -> list[Alert]:
    """BF winnable, last call and first come, urgent first, then by rank.

    Only listings whose detail page was fetched this run (`fresh`): the BF list has no top
    figure, so an older detail could be stale. No queue date (secret unset) → no alerts."""
    if now.tzinfo is None:
        raise ValueError("now must be tz-aware")
    if since is None:
        return []
    window = timedelta(hours=cfg.last_call_hours) + GRACE
    out: list[tuple[tuple, Alert]] = []
    for x, d in bf_active(hist):
        if x.id not in fresh or d is None:
            continue
        if isinstance(fresh, Mapping):
            d = fresh[x.id]
        v = bf_classify(x, d, cfg, since)
        if not (v.eligible and v.status in CHANCE):
            continue
        a = _bf_alert(v, since, now, window)
        if a:
            a = replace(
                a, body=a.body + "\n" + _bf_conditions_line(d.conditions), compact_body=a.body
            )
            out.append((bf_rank_key(v), a))
    out.sort(key=lambda p: (ORDER[p[1].kind], p[0]))
    return [a for _, a in out]


def _bf_digest(
    hist: sqlite3.Connection,
    cfg: Config,
    since: date | None,
    week_start: datetime,
    at: datetime,
    until: datetime | None = None,
) -> Section | None:
    """The BF section; None without BF rows in scope of a watched type. Collective houses are
    listed last and counted on their own line, never in "seen" (Simon, 2026-12-23)."""
    in_scope = [
        (v, removed)
        for x, d, removed in bf_seen_since(hist, week_start, until)
        if (v := bf_classify(x, d, cfg, since)).tier is not None and v.category != "other"
    ]
    if not in_scope:
        return None
    rows = [p for p in in_scope if p[0].category != "collective"]
    collective = sorted(
        (p for p in in_scope if p[0].category == "collective"), key=lambda p: bf_rank_key(p[0])
    )
    winning: dict[tuple[int, str], list[date]] = defaultdict(list)
    for v, removed in rows:
        if removed and v.category == "alert" and v.detail and v.detail.top_dates:
            winning[(v.tier, v.listing.district)].append(min(v.detail.top_dates))
    ranges = [
        f"{a} {min(d)}–{max(d)}" if min(d) != max(d) else f"{a} {d[0]}"
        for (_, a), d in sorted(winning.items())
    ]
    chance = {BfStatus.WINNABLE, BfStatus.TIED, BfStatus.FIRST_COME}
    open_chance = sum(1 for v, removed in rows if not removed and v.eligible and v.status in chance)
    shown = sorted(
        (p for p in rows if p[0].detail is None or p[0].detail.move_in <= cfg.move_in_to),
        key=lambda p: (not p[0].in_window, bf_rank_key(p[0])),
    )
    late = sorted((p for p in rows if p not in shown), key=lambda p: bf_rank_key(p[0]))
    # As bf_listing_alerts: no queue date set → nothing to claim.
    chances = [
        v
        for v, removed in sorted(rows, key=lambda p: bf_rank_key(p[0]))
        if since
        and not removed
        and v.eligible
        and v.status in CHANCE
        and bf_deadline(v.listing.deadline) > at
    ]
    head = []
    if rows:
        head = [
            f"BF: {len(rows)} seen, {open_chance} winnable"
            + (f", {len(late)} after the window" if late else ""),
            "BF winning dates: " + (" · ".join(ranges) or "none closed this week"),
        ]
    if collective:  # last, so a push that is too long loses this line first
        head.append(f"BF collective houses: {len(collective)}")

    def row(v: BfVerdict, removed, prefix=""):
        return DigestRow(prefix + _bf_digest_line(v, removed, cfg), BF_BASE + v.listing.url)

    return Section(
        "BF",
        tuple(head),
        tuple(row(v, r) for v, r in shown + collective),
        tuple(row(v, r, f"{AFTER_WINDOW}: ") for v, r in late),
        f" · BF {len(rows)} seen, {open_chance} winnable" if rows else "",
        picks=tuple(
            _pick(
                x.district,
                _bf_kind(x),
                "BF",
                x.rent,
                dl,
                _queue_tags(v, dl, at),
                BF_BASE + x.url,
            )
            for v in chances
            if (x := v.listing) and (dl := bf_deadline(x.deadline))
        ),
        also=(
            "BF collective houses",
            sum(1 for v, r in collective if not r and bf_deadline(v.listing.deadline) > at),
        ),
    )


def _bf_digest_line(v: BfVerdict, removed: datetime | None, cfg: Config) -> str:
    x, d = v.listing, v.detail
    if v.category == "collective":  # no detail page is fetched: no queue or move-in dates
        tags = "collective house, check conditions" + (", closed" if removed else "")
        return f"BF {_bf_head(x)} · apply by {x.deadline.isoformat()} · {tags}"
    tags = [str(v.status)]
    if x.rent is not None and x.rent > cfg.rent_max and v.category == "alert":
        tags.append("over budget")
    if removed:
        tags.append("closed")
    if d and d.move_in < cfg.move_in_from:
        tags.append(f"early move-in {d.move_in.isoformat()}")
    top = (min(d.top_dates).isoformat() if d.top_dates else "none") if d else "?"
    return f"BF {_bf_head(x)} · top {top} · {', '.join(tags)}"


# --- Förvaltaren (M6) ---
def _fv_mine(points: FvPoints | None, now: datetime) -> int | None:
    if now.tzinfo is None:
        raise ValueError("now must be tz-aware")
    return None if points is None else points.on(now.astimezone(STOCKHOLM).date())


def _fv_head(x: FvListing) -> str:
    return f"{x.area}, {x.type}, {_kr(x.rent)}"


def _fv_marks(v: FvVerdict) -> str:
    m = [
        s
        for s, on in (
            ("tied", v.status == FvStatus.TIED),
            ("no applicants shown", v.status == FvStatus.NO_APPLICANTS_SHOWN),
        )
        if on
    ]
    return f" ({', '.join(m)})" if m else ""


def _fv_applicants(v: FvVerdict) -> str:
    n = v.detail.applicants if v.detail.applicants is not None else v.listing.applicants
    return _applicants(n)


def _fv_alert(
    v: FvVerdict, mine: int, alerted: frozenset[tuple[str, str]], now: datetime, window: timedelta
) -> Alert | None:
    x, d = v.listing, v.detail
    dl = fv_deadline(x.deadline)
    if dl <= now:
        return None  # closed: no false "winnable" after the deadline
    lid, url = f"fv:{x.id}", fv_url(x)
    told = (lid, x.deadline.isoformat()) in alerted  # this ad, not an earlier one (M6 review)
    if v.status == FvStatus.BEHIND:
        if not told:
            return None
        return Alert(
            kind="lead_lost",
            listing_id=lid,
            state_key=f"lost@{x.deadline.isoformat()}",
            priority="high",
            title=f"FV · Lead lost: {x.area}, {x.address}",
            body=f"Top is now {d.top_points}, you have {mine} · {_fv_applicants(v)}"
            f" · closes {_when(dl)}",
            url=url,
        )
    if v.status not in FV_CHANCE:
        return None
    if dl - now <= window:
        local, today = dl.astimezone(STOCKHOLM), now.astimezone(STOCKHOLM).date()
        day = "today" if local.date() == today else _day(local.date())
        if d.top_points is None:
            lead = f"no applicants shown, you have {mine}"
        else:
            word = "tied" if v.status == FvStatus.TIED else "you lead"
            lead = f"{word} {mine} vs {d.top_points} · {_fv_applicants(v)}"
        return Alert(
            kind="last_call",
            listing_id=lid,
            state_key=f"last@{x.deadline.isoformat()}",
            priority="urgent",
            title=f"FV · LAST CALL, closes {local:%H:%M}{_fv_marks(v)}: {_fv_head(x)}",
            body=f"Closes {local:%H:%M} {day} (in {_left(dl - now)}) · {lead}\n"
            f"{x.address}, {_floor(x.floor)} · move-in {d.move_in.isoformat()}",
            url=url,
        )
    if v.status == FvStatus.NO_APPLICANTS_SHOWN:
        return None  # last call only (Simon, 2026-11-26)
    if v.status == FvStatus.TIED and told:
        return None  # after my own alert, a tie is most likely my own application
    return Alert(
        kind="winnable",
        listing_id=lid,
        state_key=f"{v.status}@{x.deadline.isoformat()}",
        priority="high",
        title=f"FV · Winnable{_fv_marks(v)}: {_fv_head(x)}",
        body="\n".join(
            [
                f"{x.area} · {x.address}, {_floor(x.floor)}",
                f"{_kr(x.rent)}/month · move-in {d.move_in.isoformat()}",
                f"Top {d.top_points} points vs your {mine} · {_fv_applicants(v)}",
                f"Apply by {_day(x.deadline)}",
            ]
        ),
        url=url,
    )


def fv_alerted(state: sqlite3.Connection) -> frozenset[tuple[str, str]]:
    """(listing id, deadline) of FV ads I was already told I could win (winnable or last call;
    both keys end in "@<deadline>"), from the alert log. A later "behind" on the same ad is a
    lost lead; a re-listing has a new deadline, so it starts fresh."""
    rows = state.execute(
        "SELECT DISTINCT listing_id, state_key FROM alerts "
        "WHERE listing_id LIKE 'fv:%' AND kind IN ('winnable', 'last_call')"
    ).fetchall()
    return frozenset((r[0], r[1].rpartition("@")[2]) for r in rows)


def fv_listing_alerts(
    hist: sqlite3.Connection,
    cfg: Config,
    points: FvPoints | None,
    fresh: frozenset[str],
    alerted: frozenset[tuple[str, str]],
    now: datetime,
) -> list[Alert]:
    """FV winnable, last call and lead lost, urgent first, then by rank.

    Only listings whose detail page was fetched this run (`fresh`): the top points exist only
    there. No points (secrets unset) → no alerts."""
    mine = _fv_mine(points, now)
    if mine is None:
        return []
    window = timedelta(hours=cfg.last_call_hours) + GRACE
    out: list[tuple[tuple, Alert]] = []
    for x, d in fv_active(hist):
        if x.id not in fresh or d is None:
            continue
        v = fv_classify(x, d, cfg, mine)
        if not v.eligible:
            continue
        if a := _fv_alert(v, mine, alerted, now, window):
            out.append((fv_rank_key(v), a))
    out.sort(key=lambda p: (ORDER[p[1].kind], p[0]))
    return [a for _, a in out]


def _fv_digest(
    hist: sqlite3.Connection,
    cfg: Config,
    mine: int | None,
    week_start: datetime,
    at: datetime,
    until: datetime | None = None,
) -> Section | None:
    """The FV section; None without FV rows."""
    rows = [
        (fv_classify(x, d, cfg, mine), removed)
        for x, d, removed in fv_seen_since(hist, week_start, until)
    ]
    if not rows:
        return None
    winning: dict[str, list[int]] = defaultdict(list)
    for v, removed in rows:
        if removed and v.category == "alert" and v.detail and v.detail.top_points is not None:
            winning[v.listing.area].append(v.detail.top_points)
    ranges = [
        f"{a} {min(p)}–{max(p)}" if min(p) != max(p) else f"{a} {p[0]}"
        for a, p in sorted(winning.items())
    ]
    chance = {FvStatus.WINNABLE, FvStatus.TIED}
    open_chance = sum(1 for v, removed in rows if not removed and v.eligible and v.status in chance)
    # 1-room flats over budget are only counted (Simon, 2026-11-26); 2+ rooms stay listed.
    over = [p for p in rows if p[0].category != "digest" and p[0].listing.rent > cfg.rent_max]
    listed = [p for p in rows if p not in over]
    shown = sorted(
        (p for p in listed if p[0].detail is None or p[0].detail.move_in <= cfg.move_in_to),
        key=lambda p: (not p[0].in_window, p[0].category != "alert", fv_rank_key(p[0])),
    )
    late = [p for p in listed if p not in shown]
    chances = [
        v
        for v, removed in sorted(rows, key=lambda p: fv_rank_key(p[0]))
        if not removed
        and v.eligible
        and v.status in FV_CHANCE
        and fv_deadline(v.listing.deadline) > at
    ]
    head = (
        f"FV: {len(rows)} seen, {open_chance} winnable"
        + (f", {len(late)} after the window" if late else "")
        + (f", {len(over)} over budget (not listed)" if over else ""),
        "FV winning points: " + (" · ".join(ranges) or "none closed this week"),
    )

    def row(v: FvVerdict, removed, prefix=""):
        return DigestRow(prefix + _fv_digest_line(v, removed, cfg), fv_url(v.listing))

    counted = [(p, "over budget") for p in over] + [(p, AFTER_WINDOW) for p in late]
    return Section(
        "FV",
        head,
        tuple(row(v, r) for v, r in shown),
        tuple(
            row(v, r, f"{why}: ")
            for (v, r), why in sorted(counted, key=lambda c: fv_rank_key(c[0][0]))
        ),
        f" · FV {len(rows)} seen, {open_chance} winnable",
        picks=tuple(
            _pick(x.area, x.type, "FV", x.rent, dl, _queue_tags(v, dl, at), fv_url(x))
            for v in chances
            if (x := v.listing) and (dl := fv_deadline(x.deadline))
        ),
    )


def _fv_digest_line(v: FvVerdict, removed: datetime | None, cfg: Config) -> str:
    x, d = v.listing, v.detail
    kind = f"other type: {x.type}" if v.category == "other" else x.type
    tags = [str(v.status)]
    if x.rent > cfg.rent_max and v.category != "digest":  # 2+ rooms: rent would be shared
        tags.append("over budget")
    if x.special:
        tags.append(x.special)
    if removed:
        tags.append("closed")
    if d and d.move_in < cfg.move_in_from:
        tags.append(f"early move-in {d.move_in.isoformat()}")
    top = (d.top_points if d.top_points is not None else "none") if d else "?"
    return f"FV {x.area}, {kind}, {_kr(x.rent)} · top {top} · {', '.join(tags)}"


# --- List-only sources (M6: SBS, Heimstaden): digest only ---
_LIST_ORDER = {"in": 0, "agreement": 1, "early": 2}


def _list_digest(
    rows: list, week_start: datetime, name: str, title_name: str, line, url
) -> Section | None:
    """A list-only source's section from (verdict, first_seen, removed_at) rows; None without
    rows. Only watched rooms within rent and not after the window are listed in the push; the
    rest are counted there (and listed in the Mac file, M7)."""
    if not rows:
        return None
    other = [r for r in rows if not r[0].watched]
    over = [r for r in rows if r[0].watched and r[0].over_budget]
    fit = [r for r in rows if r[0].watched and not r[0].over_budget]
    late = [r for r in fit if r[0].window == "late"]

    def order(r):
        return (_LIST_ORDER.get(r[0].window, 3), r[0].listing.rent, r[0].listing.id)

    shown = sorted((r for r in fit if r[0].window != "late"), key=order)
    counted = [
        f"{len(late)} after the window" if late else "",
        f"{len(over)} over budget" if over else "",
        f"{len(other)} other type" if other else "",
    ]
    counted = [c for c in counted if c]
    head = (
        f"{name}: {len(rows)} seen, {len(shown)} within rent"
        + (", " + ", ".join(counted) + " (not listed)" if counted else ""),
    )

    def row(r, prefix=""):
        v, first, removed = r
        return DigestRow(prefix + line(v, first >= week_start, removed), url(v.listing))

    why = [(r, AFTER_WINDOW) for r in late] + [(r, "over budget") for r in over]
    why += [(r, "other type") for r in other]
    return Section(
        name,
        head,
        tuple(row(r) for r in shown),
        tuple(row(r, f"{w}: ") for r, w in sorted(why, key=lambda c: order(c[0]))),
        f" · {title_name} {len(rows)} seen, {len(shown)} within rent",
        also=(name, sum(1 for v, _, removed in shown if not removed and v.window != "early")),
    )


def _list_tags(v, new: bool, removed: datetime | None, extra: Iterable[str]) -> str:
    tags = ["new"] if new else []
    if removed:
        tags.append("closed")
    tags += extra
    if v.window == "early":
        tags.append("early move-in")
    tags += v.listing.labels
    return " · " + ", ".join(tags) if tags else ""


def _sbs_digest(
    hist: sqlite3.Connection, cfg: Config, week_start: datetime, until: datetime | None = None
) -> Section | None:
    rows = [(sbs_classify(x, cfg), f, r) for x, f, r in sbs_seen_since(hist, week_start, until)]
    return _list_digest(
        rows,
        week_start,
        "SBS",
        "SBS",
        _sbs_digest_line,
        lambda x: f"{SBS_BASE}/lediga-bostader/{x.id}/",
    )


def _sbs_digest_line(v, new: bool, removed: datetime | None) -> str:
    x = v.listing
    when = x.move_in.isoformat() if x.move_in else "by agreement"
    extra = ["short-term"] if v.short_term else []
    return f"SBS {x.address}, {x.rooms}, {_kr(x.rent)} · move-in {when}" + _list_tags(
        v, new, removed, extra
    )


def _hs_digest(
    hist: sqlite3.Connection, cfg: Config, week_start: datetime, until: datetime | None = None
) -> Section | None:
    """Heimstaden keeps no per-listing link: rows link to the list page."""
    rows = [(hs_classify(x, cfg), f, r) for x, f, r in hs_seen_since(hist, week_start, until)]
    return _list_digest(
        rows, week_start, "Heimstaden", "HS", _hs_digest_line, lambda _: HS_LIST_URL
    )


def _hs_digest_line(v, new: bool, removed: datetime | None) -> str:
    x = v.listing
    when = x.move_in.isoformat() if x.move_in else "by agreement"
    extra = ["restricted"] if x.restricted else []
    return f"HS {x.location}, {x.address}, {x.rooms}, {_kr(x.rent)} · move-in {when}" + _list_tags(
        v, new, removed, extra
    )


# --- Akademisk kvart (M9): no queue, so an alert means "new and fits" (Simon, 2026-12-20) ---
def _ak_rooms(n: float) -> str:
    n = int(n) if float(n).is_integer() else n
    return f"{n} room" + ("" if n == 1 else "s")


def _ak_where(ad: AkAd) -> str:
    """The postal town, with AK's area when it says more (a district or municipality)."""
    extra = ad.area and ad.area.casefold() != ad.town.casefold()
    return f"{ad.town} ({ad.area})" if extra else ad.town


def _ak_dates(ad: AkAd, open_ended: str) -> str:
    out = ad.move_out.isoformat() if ad.move_out else open_ended
    return f"{ad.move_in.isoformat()} – {out}"


def ak_fact_key(ad: AkAd) -> str:
    """The facts a ping is about. An ad pings again only when one of these changes, not on a
    republish that only bumps its lastmod (Simon, 2026-12-20). No street: history has none,
    and run.pick_ak recomputes this from history to retry a failed send."""
    return "|".join(
        str(v)
        for v in (
            ad.housing,
            ad.contract,
            ad.town,
            ad.area,
            float(ad.rooms),
            ad.size_m2,
            ad.rent,
            ad.move_in.isoformat(),
            ad.move_out.isoformat() if ad.move_out else "",
            int(ad.union),
        )
    )


def ak_alerted(state: sqlite3.Connection) -> frozenset[tuple[str, str]]:
    """(listing id, fact key) of every AK ad I was pinged about, from the alert log."""
    rows = state.execute(
        "SELECT DISTINCT listing_id, state_key FROM alerts "
        "WHERE listing_id LIKE 'ak:%' AND kind = 'new'"
    ).fetchall()
    return frozenset((r[0], r[1]) for r in rows)


_OWN = {"eget": "own", "delat": "shared"}


def _facility(v: str) -> str:
    return _OWN.get(v.casefold(), v) or "not stated"


def ak_listing_alerts(ads: Iterable[AkAd], cfg: Config, alerted_ids: frozenset[str]) -> list[Alert]:
    """A ping for each ad read this run that fits (rules.ak_classify), keyed on its facts
    (ak_fact_key): dispatch never sends the same facts twice, and an ad whose facts changed and
    that still fits pings again ("Changed" if this ad pinged before). The street is only here,
    never in history."""
    out: list[tuple[tuple, Alert]] = []
    for ad in ads:
        v = ak_classify(ad, cfg)
        if not v.alert:
            continue
        lid = f"ak:{ad.id}"
        toilet, kitchen = _facility(ad.toilet), _facility(ad.kitchen)
        tags = (
            (" · room" if v.kind == "room" else "")
            + (" · over budget" if v.over_budget else "")
            + (" · check area" if v.place == "unknown" else "")
        )
        if toilet == "shared":  # own bathroom is a must for summer (Simon, 2026-12-25: mark it)
            tags += " · shared toilet"
        elif toilet != "own" and v.kind == "room":
            tags += " · check toilet"
        word = "Changed" if lid in alerted_ids else "New"
        lines = [
            f"{ad.street}, {_ak_where(ad)} · {CONTRACT.get(ad.contract, ad.contract)},"
            f" {_ak_rooms(ad.rooms)}",
            f"Move-in {ad.move_in.isoformat()} – "
            + (f"move-out {ad.move_out.isoformat()}" if ad.move_out else "no move-out date"),
        ]
        if ad.toilet or ad.kitchen or v.kind == "room":
            lines.append(f"Toilet: {toilet} · kitchen: {kitchen}")
        if ad.union:
            lines.append("Kårmedlemskap krävs")
        alert = Alert(
            kind="new",
            listing_id=lid,
            state_key=ak_fact_key(ad),
            priority="high",
            title=f"AK · {word}: {ad.town}, {_kr(ad.rent)}, {ad.size_m2} m²{tags}",
            body="\n".join(lines),
            url=ad.url,
        )
        out.append(((v.over_budget, v.place != "in", ad.rent, ad.id), alert))
    out.sort(key=lambda p: p[0])
    return [a for _, a in out]


_AK_WINDOW = {"in": 0, "early": 1, "late": 2}


def _ak_tags(v: AkVerdict, new: bool, removed: datetime | None) -> list[str]:
    ad = v.ad
    tags = ["new"] if new else []
    if removed:
        tags.append("closed")
    if v.alert:
        tags.append("fits")
    if v.kind == "bigger":
        tags.append("bigger flat")
    elif v.kind == "other":
        tags.append("not a whole flat")
    if v.place == "out":
        tags.append("outside the area")
    elif v.place == "unknown":
        tags.append("check area")
    if v.window == "early" and not v.in_time:
        tags.append("early move-in")
    elif v.window == "late":
        tags.append(AFTER_WINDOW)
    if v.over_budget and not v.over_stretch:
        tags.append("over budget")
    if ad.status != 0:
        tags.append("not live")
    if ad.union:
        tags.append("Kårmedlemskap krävs")
    return tags


def _ak_digest_line(v: AkVerdict, new: bool, removed: datetime | None) -> str:
    ad = v.ad
    tags = _ak_tags(v, new, removed)
    return (
        f"AK {_ak_where(ad)}, {HOUSING.get(ad.housing, ad.housing)}, {_ak_rooms(ad.rooms)},"
        f" {ad.size_m2} m², {_kr(ad.rent)} · {_ak_dates(ad, 'open-ended')}"
        + (" · " + ", ".join(tags) if tags else "")
    )


def _ak_digest(
    hist: sqlite3.Connection, cfg: Config, week_start: datetime, until: datetime | None = None
) -> Section | None:
    """Every AK ad read and listed this week, by postal town (never the street): those within
    rent.stretch are listed (fits first), the rest only counted. None without ads."""
    rows = [(ak_classify(a, cfg), f, r) for a, f, r in ak_seen_since(hist, week_start, until)]
    if not rows:
        return None

    def order(r):
        v = r[0]
        return (not v.alert, v.place == "out", _AK_WINDOW[v.window], v.ad.rent, v.ad.id)

    listed = sorted((r for r in rows if not r[0].over_stretch), key=order)
    over = sorted((r for r in rows if r[0].over_stretch), key=order)
    fit = sum(1 for r in rows if r[0].alert)
    head = (
        f"AK: {len(rows)} seen, {fit} fit"
        + (f", {len(over)} over stretch rent (not listed)" if over else ""),
    )

    def row(r, prefix=""):
        v, first, removed = r
        return DigestRow(prefix + _ak_digest_line(v, first >= week_start, removed), v.ad.url)

    return Section(
        "AK",
        head,
        tuple(row(r) for r in listed),
        tuple(row(r, "over stretch rent: ") for r in over),
        f" · AK {len(rows)} seen, {fit} fit",
        picks=tuple(
            _pick(
                v.ad.town,
                v.kind,
                "AK",
                v.ad.rent,
                None,
                (["new"] if first >= week_start else [])
                + ["fits"]
                + (["check area"] if v.place == "unknown" else [])
                + (["over budget"] if v.over_budget else []),
                v.ad.url,
            )
            for v, first, removed in listed
            if v.alert and not removed
        ),
    )


# --- heartbeat (failure streak in state.db meta) ---
SOURCE_NAMES = {"bf": "BF", "fv": "FV", "sbs": "SBS", "hs": "HS", "ak": "AK"}


def _meta(state: sqlite3.Connection, key: str) -> str | None:
    row = state.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def _keys(source: str) -> tuple[str, str, str]:
    p = f"{source}_" if source else ""
    return f"{p}fail_count", f"{p}fail_since", f"{p}last_error"


def run_failed(
    state: sqlite3.Connection, now: datetime, error: str, *, source: str = ""
) -> Alert | None:
    """Count a failed or 0-listing run; from the 3rd in a row, return the heartbeat alert.

    `source="bf"` keeps Bostadsförmedlingen's streak apart from SSSB's (M5)."""
    if now.tzinfo is None:
        raise ValueError("now must be tz-aware")
    k_count, k_since, k_error = _keys(source)
    count = int(_meta(state, k_count) or 0) + 1
    since = _meta(state, k_since) if count > 1 else None
    since = since or now.astimezone(UTC).isoformat()
    with state:
        state.executemany(
            "INSERT INTO meta (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            [(k_count, str(count)), (k_since, since), (k_error, error[:1000])],
        )
    if count < 3:
        return None
    start = datetime.fromisoformat(since).astimezone(STOCKHOLM)
    same_day = start.date() == now.astimezone(STOCKHOLM).date()
    at = f"{start:%H:%M}" if same_day else _when(start)
    return Alert(
        kind="heartbeat",
        listing_id=None,
        state_key=f"{source}@{since}" if source else since,
        priority="high",
        title=f"{SOURCE_NAMES.get(source, 'housing-watch')}: {count} failed runs since {at}",
        body=f"Last error: {error[:1000]}",
        url=None,
    )


def setup_note(source: str, error: str, last_good: str | None = None) -> Alert:
    """A configuration error for one source: that source is skipped until it is fixed.
    Sent once per distinct problem since the source last succeeded."""
    name = SOURCE_NAMES.get(source, "housing-watch")
    fix = "Check heimstaden.district in config.yaml" if source == "hs" else "Fix the GitHub secret"
    return Alert(
        kind="setup",
        listing_id=None,
        state_key=f"{source}:{error}" + (f"@{last_good}" if last_good else ""),
        priority="high",
        title=f"{name}: setup problem, not watching",
        body=f"{error}. {fix}; {name} is skipped until then (the other sources still run).",
        url=None,
    )


def run_ok(state: sqlite3.Connection, *, source: str = "") -> None:
    """A good run ends the streak. Writes nothing if there was none."""
    keys = _keys(source)
    if _meta(state, keys[0]) is not None:
        with state:
            state.execute("DELETE FROM meta WHERE key IN (?, ?, ?)", keys)


# --- sending ---
def _seen(state: sqlite3.Connection, a: Alert) -> bool:
    return (
        state.execute(
            "SELECT 1 FROM alerts WHERE COALESCE(listing_id, '') = COALESCE(?, '') "
            "AND kind = ? AND state_key = ?",
            (a.listing_id, a.kind, a.state_key),
        ).fetchone()
        is not None
    )


def dispatch(
    state: sqlite3.Connection,
    alerts: Iterable[Alert | None],
    send: Callable[[Alert], object],
    now: datetime,
) -> Dispatched:
    """Send each alert not yet logged, then log it. A failed send is not logged, so the next
    run retries it (a duplicate is better than a miss). `None` entries are skipped."""
    sent: list[Alert] = []
    failed: list[tuple[Alert, Exception]] = []
    for a in alerts:
        if a is None or _seen(state, a):
            continue
        try:
            send(a)
        except Exception as e:  # noqa: BLE001 - any send failure means "retry next run"
            failed.append((a, e))
            continue
        with state:
            state.execute(
                "INSERT INTO alerts (listing_id, kind, state_key, sent_at, message) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    a.listing_id,
                    a.kind,
                    a.state_key,
                    now.astimezone(UTC).isoformat(),
                    f"{a.title}\n{a.body}",
                ),
            )
        sent.append(a)
    return Dispatched(sent=sent, failed=failed)
