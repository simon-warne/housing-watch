"""The scheduled run (M4): fetch, details, record, alerts, heartbeat, encrypted state.

`python -m housing_watch.run --data DIR [--init] [--test-alert]`

DIR holds `history.sqlite` (public) and `state.db.enc` (Fernet, key = STATE_KEY). The plaintext
state only exists in a temp dir during the run. When the run has saved everything it writes
`DIR/ready`; the workflow pushes only then. Every run that gets that far re-encrypts state,
so every push looks alike (Simon, 2026-11-26).

Logs are one fixed line (`ok: N listings`, `skipped: recent fetch`, `failed: <ErrorType>`,
a ParseError as `failed: ParseError(<field>)`,
then ` · bf ok: M` for Bostadsförmedlingen, ` · fv ok: K` for Förvaltaren and ` · ak ok: A`
for Akademisk kvart, A = ads in its sitemap): the Action log
is public, so no alert counts, titles, queue days or error text. SSSB, BF and Förvaltaren run
one after the other, each in its own try: a failure in one never stops the others' alerts,
and each has its own guard and heartbeat.
"""

import argparse
import http.client
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from housing_watch import ak, bf, fv
from housing_watch.ak import AkAd, AkRef, ak_get, parse_ad, parse_sitemap
from housing_watch.alerts import (
    GRACE,
    LIVE_WINDOW,
    Alert,
    ak_alerted,
    ak_fact_key,
    ak_listing_alerts,
    bf_listing_alerts,
    digest_alert,
    dispatch,
    fv_alerted,
    fv_listing_alerts,
    listing_alerts,
    open_state,
    run_failed,
    run_ok,
    setup_note,
)
from housing_watch.bf import (
    BfDetail,
    BfListing,
    bf_deadline,
    bf_get,
    parse_bf_detail,
    parse_bf_list,
)
from housing_watch.config import (
    ConfigError,
    QueueDays,
    load_bf_since,
    load_booked,
    load_config,
    load_fv_points,
    load_queue_days,
)
from housing_watch.crypto import decrypt, encrypt
from housing_watch.fv import (
    FvDetail,
    FvListing,
    fv_deadline,
    fv_get,
    parse_fv_detail,
    parse_fv_list,
)
from housing_watch.heimstaden import LIST_URL as HS_LIST_URL
from housing_watch.heimstaden import hs_get, parse_hs_page
from housing_watch.history import (
    active,
    ak_active,
    ak_lastmods,
    ak_record,
    bf_detail,
    bf_record,
    fv_detail,
    fv_record,
    hs_record,
    open_db,
    record,
    sbs_record,
)
from housing_watch.ntfy import make_send
from housing_watch.rules import (
    ak_classify,
    bf_worth_details,
    fv_worth_details,
    low_floor,
    sssb_in_time,
)
from housing_watch.sbs import fetch_sbs, sbs_get
from housing_watch.sssb import (
    STOCKHOLM,
    Detail,
    Listing,
    ParseError,
    detail_url,
    http_get,
    list_url,
    load_jsonp,
    parse_detail,
    parse_list,
)

CONFIG = Path(__file__).resolve().parents[2] / "config.yaml"
HISTORY, STATE_ENC, READY = "history.sqlite", "state.db.enc", "ready"
PAUSE_S = 5  # between SSSB requests
DETAIL_CAP = 10  # BF and FV detail requests per run
# July 2026 had up to 23 SSSB listings worth a detail closing within 48 h (plan
# watch-hardening, Simon 2026-12-17): still PAUSE_S apart, well inside the job timeout.
SSSB_DETAIL_CAP = 25
GUARD = timedelta(minutes=25)  # never two list fetches closer than this (plan M4)
BACK_OFF_AFTER = 3  # failed fetches in a row (the heartbeat's 3rd) before a guarded source waits
GUARD_SLACK = timedelta(minutes=5)  # runs drift: a longer source guard is its interval minus this
# Only these fail the run (and so ping "run failed"): they send alerts. SBS, Heimstaden and the
# digest only feed the weekly digest and rely on their own heartbeat (Simon, 2026-11-28).
# Akademisk kvart alerts too (M9), so it is one of them.
ALERTING = ("", "bf", "fv", "ak")


class EmptyRun(Exception):
    """SSSB answered, but with 0 listings (counts as a failed run, PRD §4)."""


# Words of letters joined by @ . _ -, at most one trailing digit (`address1`): no numbers,
# so no id, rent or date can reach the public log (review, 2026-12-03).
_WORD = r"[^\W\d_]+(?:[@._-][^\W\d_]+)*[0-9]?"
_FIELD = re.compile(rf"{_WORD}(?: {_WORD})*")


def error_label(e: Exception) -> str:
    """The error's type for the public log line; a ParseError adds its field (a name from
    the code, or an FV page label), never the raw value (Simon, 2026-12-03)."""
    name = type(e).__name__
    if not isinstance(e, ParseError):
        return name
    field = e.field if isinstance(e.field, str) else ""
    return f"{name}({field if len(field) <= 40 and _FIELD.fullmatch(field) else '?'})"


class PartialRun(Exception):
    """Some BF detail pages didn't parse: the rest were recorded and their alerts stand, but
    the run still counts as failed for the heartbeat (M5 review)."""

    def __init__(self, cause: Exception, n: int, alerts: list):
        super().__init__(str(cause))
        self.cause, self.n, self.alerts = cause, n, alerts


def _meta(state: sqlite3.Connection, key: str) -> str | None:
    row = state.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def _set_meta(state: sqlite3.Connection, key: str, value: str) -> None:
    with state:
        state.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def _history_counts(hist: sqlite3.Connection) -> tuple[int, ...]:
    """Rows per append-only history table, compared one by one: growth in one source must not hide
    a loss in the other (M5 review)."""
    return tuple(
        hist.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        for t in (
            "observations",
            "sssb_periods",
            "bf_observations",
            "fv_observations",
            "sbs_observations",
            "hs_observations",
            "ak_observations",
        )
    )


def _higher(a: int | None, b: int | None) -> int | None:
    return max((x for x in (a, b) if x is not None), default=None)


def merge(x: Listing, d: Detail | None) -> Listing:
    """The higher of the list's and the detail page's figures: can only be too cautious."""
    if d is None:
        return x
    return replace(
        x, top_days=_higher(x.top_days, d.top_days), applicants=max(x.applicants, d.applicants)
    )


def _worth_details(x: Listing, cfg) -> bool:
    """Could alert for *someone*: the public config.yaml rule with status ignored.

    Never my status or BOOKED_IDS: which listings get detail requests shows in the public
    history and in the step's run time, so it must not depend on anything private (M4 review).
    """
    cap = cfg.stretch_cap(x.area)
    rent_ok = x.rent <= cfg.rent_max or (cap is not None and x.rent <= cap)
    alert_type = x.type.casefold() in (t.casefold() for t in cfg.alert_types)
    return alert_type and sssb_in_time(x, cfg) and rent_ok


def _rotate(xs: list, now: datetime, cap: int) -> list:
    """Shift by `cap` per half-hour slot, so over two runs every listing gets a turn."""
    if not xs:
        return xs
    k = int(now.timestamp() // 1800) * cap % len(xs)
    return xs[k:] + xs[:k]


def pick_details(
    hist: sqlite3.Connection, listings: Sequence[Listing], cfg, now: datetime
) -> list[Listing]:
    """Listings that need a detail request this run (public facts only, see _worth_details).

    No known deadline or contract terms, or published anew: fetched once (record() keeps
    them). Closing within 48 h: every run, for live top days,
    those in the last-call window first; rotated when there are more than SSSB_DETAIL_CAP.
    Closed: never. At most SSSB_DETAIL_CAP; the rest wait for the next run.
    """
    urgent_by = timedelta(hours=cfg.last_call_hours) + GRACE
    urgent: list[Listing] = []
    near: list[Listing] = []
    unknown: list[Listing] = []
    no_terms: list[Listing] = []  # read before the terms were kept (v8)
    stored = {x.id: (x, dl) for x, dl in active(hist)}
    for x in sorted(listings, key=lambda x: x.id):
        if not _worth_details(x, cfg):
            continue
        known, dl = stored.get(x.id, (None, None))
        if known is None or dl is None or known.published != x.published:
            unknown.append(x)
        elif now < dl <= now + urgent_by:
            urgent.append(x)
        elif now < dl <= now + LIVE_WINDOW:
            near.append(x)
        elif now < dl and known.contract is None:
            no_terms.append(x)
    for xs in (unknown, no_terms):
        xs.sort(key=lambda x: (cfg.tier(x.area), low_floor(x.floor), x.rent, x.id))
    cap = SSSB_DETAIL_CAP
    return (_rotate(urgent, now, cap) + _rotate(near, now, cap) + unknown + no_terms)[:cap]


def pick_bf_details(
    hist: sqlite3.Connection, listings: Sequence[BfListing], cfg, now: datetime
) -> list[BfListing]:
    """BF listings that need a detail page this run, by public facts only (bf_worth_details,
    the list's deadline, the stored move-in): closing within 48 h → every run, the last-call
    window first, rotated; never fetched → once; known move-in outside the window or closed →
    never. At most DETAIL_CAP."""
    urgent_by = timedelta(hours=cfg.last_call_hours) + GRACE
    urgent: list[BfListing] = []
    near: list[BfListing] = []
    unknown: list[BfListing] = []
    for x in sorted(listings, key=lambda x: x.id):
        if not bf_worth_details(x, cfg):
            continue
        dl = bf_deadline(x.deadline)
        d = bf_detail(hist, x.id)
        if dl <= now or (d and not cfg.move_in_from <= d.move_in <= cfg.move_in_to):
            continue
        if dl <= now + urgent_by:
            urgent.append(x)
        elif dl <= now + LIVE_WINDOW:
            near.append(x)
        elif d is None:
            unknown.append(x)
    tier = cfg.bf.tier
    unknown.sort(key=lambda x: (tier(x.municipality, x.district), low_floor(x.floor), x.rent, x.id))
    cap = DETAIL_CAP
    return (_rotate(urgent, now, cap) + _rotate(near, now, cap) + unknown)[:cap]


def _watch_bf(hist, cfg, since, now, get, sleep) -> tuple[int, list]:
    listings = parse_bf_list(get(bf.LIST_URL), now)
    if not listings:
        raise EmptyRun("0 BF listings parsed")
    details: dict[str, BfDetail] = {}
    errors: list[Exception] = []
    for x in pick_bf_details(hist, listings, cfg, now):
        sleep(PAUSE_S)
        try:
            details[x.id] = parse_bf_detail(get(bf.detail_url(x)), x)
        except (ParseError, OSError) as e:  # one odd or missing page must not block the others
            errors.append(e)
    bf_record(hist, listings, details, now)
    alerts = bf_listing_alerts(hist, cfg, since, details, now)
    if errors:
        raise PartialRun(errors[0], len(listings), alerts)
    return len(listings), alerts


def pick_fv_details(
    hist: sqlite3.Connection, listings: Sequence[FvListing], cfg, now: datetime
) -> list[FvListing]:
    """FV flats that need a detail page this run, by public facts only (fv_worth_details, the
    list's deadline, the stored move-in), never my points: closing within 48 h → every run,
    the last-call window first, rotated; never fetched → once; known move-in outside the
    window or closed → never. At most DETAIL_CAP."""
    urgent_by = timedelta(hours=cfg.last_call_hours) + GRACE
    urgent: list[FvListing] = []
    near: list[FvListing] = []
    unknown: list[FvListing] = []
    for x in sorted(listings, key=lambda x: x.id):
        if not fv_worth_details(x, cfg):
            continue
        dl = fv_deadline(x.deadline)
        d = fv_detail(hist, x.id)
        if dl <= now or (d and not cfg.move_in_from <= d.move_in <= cfg.move_in_to):
            continue
        if dl <= now + urgent_by:
            urgent.append(x)
        elif dl <= now + LIVE_WINDOW:
            near.append(x)
        elif d is None:
            unknown.append(x)
    unknown.sort(key=lambda x: (low_floor(x.floor), x.rent, x.id))
    cap = DETAIL_CAP
    return (_rotate(urgent, now, cap) + _rotate(near, now, cap) + unknown)[:cap]


def _watch_fv(hist, cfg, points, state, now, get, sleep) -> tuple[int, list]:
    listings = parse_fv_list(get(fv.LIST_URL), now)
    if not listings:
        raise EmptyRun("0 FV listings parsed")
    details: dict[str, FvDetail] = {}
    errors: list[Exception] = []
    for x in pick_fv_details(hist, listings, cfg, now):
        sleep(PAUSE_S)
        try:
            details[x.id] = parse_fv_detail(get(fv.detail_url(x)), x)
        except (ParseError, OSError) as e:  # one odd or missing page must not block the others
            errors.append(e)
    fv_record(hist, listings, details, now)
    alerts = fv_listing_alerts(hist, cfg, points, frozenset(details), fv_alerted(state), now)
    if errors:
        raise PartialRun(errors[0], len(listings), alerts)
    return len(listings), alerts


AK_BAD_WAIT = timedelta(hours=24)  # an ad page that didn't parse: tried again after this


def pick_ak(
    hist: sqlite3.Connection,
    refs: Sequence[AkRef],
    cfg,
    alerted: frozenset,
    cap: int,
    bad: Mapping[str, str] = {},
) -> list[AkRef]:
    """AK ad pages to read this run, at most `cap`: first an ad that fits but whose ping was
    never sent (a failed send: the street for the push is only on the page), then ads never
    read or whose lastmod changed, newest change first. An ad whose page failed (`bad`: id →
    its lastmod then) waits until its lastmod changes or AK_BAD_WAIT has passed (the caller
    drops expired entries): AK ads live for months, and one odd page must not keep every run
    red or take every slot (review, 2026-12-20). The rest wait for the next run."""
    by_id = {r.id: r for r in refs}
    stored = ak_lastmods(hist)
    pending = [
        by_id[a.id]
        for a in sorted(ak_active(hist), key=lambda a: a.id)
        if a.id in by_id
        and stored.get(a.id) == _ak_key(by_id[a.id].lastmod)
        and bad.get(a.id) != stored[a.id]  # its page failed: wait, as below
        and (f"ak:{a.id}", ak_fact_key(a)) not in alerted
        and ak_classify(a, cfg).alert
    ]
    stale = sorted(
        (
            r
            for r in refs
            if stored.get(r.id) != _ak_key(r.lastmod) and bad.get(r.id) != _ak_key(r.lastmod)
        ),
        key=lambda r: (-r.lastmod.timestamp(), r.id),
    )
    return (pending + stale)[:cap]


def _ak_key(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat()


def _watch_ak(hist, cfg, state, now, get, sleep) -> tuple[int, list]:
    """Akademisk kvart (M9): the sitemap, then up to ak.detail_cap ad pages, each failing
    alone; pings for read ads that fit."""
    refs = parse_sitemap(get(ak.SITEMAP_URL))
    if not refs:
        raise EmptyRun("0 AK ads in the sitemap")
    alerted = ak_alerted(state)
    # id -> [lastmod, failed at], private state only; entries older than AK_BAD_WAIT expire.
    bad = {
        i: v
        for i, v in json.loads(_meta(state, "ak_bad") or "{}").items()
        if now - datetime.fromisoformat(v[1]) < AK_BAD_WAIT
    }
    ads: list[AkAd] = []
    errors: list[Exception] = []
    picked = pick_ak(hist, refs, cfg, alerted, cfg.ak.detail_cap, {i: v[0] for i, v in bad.items()})
    for r in picked:
        sleep(PAUSE_S)
        try:
            ads.append(parse_ad(get(r.url), r, now))
            bad.pop(r.id, None)
        # One odd or missing page must not block the others: any fetch or decode error too
        # (IncompleteRead, a bad charset; review 2026-12-20).
        except (ParseError, OSError, ValueError, LookupError, http.client.HTTPException) as e:
            errors.append(e)
            bad[r.id] = [_ak_key(r.lastmod), now.astimezone(UTC).isoformat()]
    _set_meta(state, "ak_bad", json.dumps(bad, sort_keys=True))
    ak_record(hist, refs, ads, now)
    alerts = ak_listing_alerts(ads, cfg, frozenset(i for i, _ in alerted))
    if errors:
        raise PartialRun(errors[0], len(refs), alerts)
    return len(refs), alerts


def _watch_sbs(hist, cfg, now, get, sleep) -> tuple[int, list]:
    """SBS is digest only: record the list pages, no alerts (Simon, 2026-11-26)."""
    listings = fetch_sbs(get, sleep, now, max_pages=cfg.sbs.max_pages, pause=PAUSE_S)
    # fetch_sbs returns [] only for the site's exact "no results" page (Simon, 2026-11-27).
    sbs_record(hist, listings, now, confirmed_empty=not listings)
    return len(listings), []


def _watch_hs(hist, cfg, now, get) -> tuple[int, list]:
    """Heimstaden is digest only: one list page (all of Sweden, checked against its total),
    the configured district recorded, no alerts (Simon, 2026-11-26/27)."""
    listings = parse_hs_page(get(HS_LIST_URL), now, cfg.heimstaden.district)
    hs_record(hist, listings, now)
    return len(listings), []


def _watch(hist, cfg, queue: QueueDays, booked, now, get, sleep, state) -> tuple[int, list]:
    listings = parse_list(load_jsonp(get(list_url())), now)
    if not listings:
        raise EmptyRun("0 listings parsed")
    details: dict[str, Detail] = {}
    failed: set[str] = set()
    errors: list[Exception] = []
    for x in pick_details(hist, listings, cfg, now):
        sleep(PAUSE_S)
        try:
            d = parse_detail(load_jsonp(get(detail_url(x))), x.id, x.flags)
            if d.deadline > now:
                details[x.id] = d
            else:  # closed, or relisted with a page that lags the list: quiet, read again
                failed.add(x.id)
        except (ParseError, OSError) as e:  # one odd or missing page must not block the others
            failed.add(x.id)
            errors.append(e)
    listings = [merge(x, details.get(x.id)) for x in listings]
    record(hist, listings, details, now)
    alerts = listing_alerts(hist, cfg, queue, booked, now, skip=frozenset(failed), state=state)
    if errors:
        raise PartialRun(errors[0], len(listings), alerts)
    return len(listings), alerts


def _secret(load: Callable[[], object]) -> tuple[object, ConfigError | None]:
    try:
        return load(), None
    except ConfigError as e:
        return None, e


def _ok(value, err: ConfigError | None):
    """The secret's value inside a source's part; its load error fails only that part."""
    if err is not None:
        raise err
    return value


def _test_alert(now: datetime) -> Alert:
    return Alert(
        kind="test",
        listing_id=None,
        state_key=now.astimezone(UTC).isoformat(),
        priority="high",
        title="housing-watch test",
        body="Test from the watch workflow (M4). If you see this, real alerts reach your phone.",
        url=None,
    )


def run(
    data: Path,
    env: Mapping[str, str],
    *,
    get: Callable[[str], str],
    bf_get: Callable[[str], str] | None = None,
    fv_get: Callable[[str], str] | None = None,
    sbs_get: Callable[[str], str] | None = None,
    hs_get: Callable[[str], str] | None = None,
    ak_get: Callable[[str], str] | None = None,
    send: Callable[[Alert], object],
    sleep: Callable[[float], object],
    now: datetime,
    init: bool = False,
    test_alert: bool = False,
    config: Path = CONFIG,
) -> int:
    """One scheduled run. Returns 0 (ok or skipped) or 1 (saved and ready, but SSSB, BF,
    Förvaltaren or Akademisk kvart failed, or an alert could not be sent). Failures of SBS,
    Heimstaden or the digest, and a bad per-source secret (it sends a setup note), keep 0: they
    show in the log line and feed their own heartbeat (Simon, 2026-11-28).

    `bf_get` fetches Bostadsförmedlingen, `fv_get` Förvaltaren, `sbs_get` SBS, `hs_get`
    Heimstaden (these two with their own guard, `every_hours`) and `ak_get` Akademisk kvart;
    None leaves that source out (tests of one source).

    Setup problems (config, QUEUE_DAYS, key, missing or unexpected files, a shrinking
    history) raise instead, before `ready` exists, so nothing is pushed. A bad per-source
    secret (BF_QUEUE_SINCE, FV_POINTS_AT) fails only that source's part, with one
    `setup` note per problem.
    """
    if now.tzinfo is None:
        raise ValueError("now must be tz-aware")
    if test_alert:
        send(_test_alert(now))
        print("ok: test alert", flush=True)
        return 0

    cfg = load_config(config)
    queue = load_queue_days(env)
    booked = load_booked(env)
    # Per-source secrets: a bad one stops only that source's part, with a note (Simon,
    # 2026-11-26). QUEUE_DAYS and STATE_KEY are needed by everything, so they raise here.
    bf_since, bf_err = _secret(lambda: load_bf_since(env))
    fv_points, fv_err = _secret(lambda: load_fv_points(env, now.astimezone(STOCKHOLM).date()))
    key = env.get("STATE_KEY")
    encrypt(b"", key)  # a bad key fails here, before any request

    data = Path(data)
    hist_p, enc_p, ready = data / HISTORY, data / STATE_ENC, data / READY
    ready.unlink(missing_ok=True)
    if init:
        if hist_p.exists() or enc_p.exists():
            raise FileExistsError("--init with existing data")
    elif not (hist_p.exists() and enc_p.exists()):
        raise FileNotFoundError("data missing (use --init only for the very first run)")
    data.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        state_p = Path(tmp) / "state.db"
        if enc_p.exists():
            state_p.write_bytes(decrypt(enc_p.read_bytes(), key))
        hist, state = open_db(hist_p), open_state(state_p)
        try:
            before = _history_counts(hist)
            alerts: list = []
            failures: list[Exception] = []  # only ALERTING sources: these fail the run
            parts: list[str] = []
            ok: list[str] = []

            def part(name, meta_key, label, work, ok_guard=None):
                """`ok_guard`: also wait this long after the last *successful* fetch; a
                failed one is retried next run (SBS, Simon 2026-11-27), until the heartbeat's
                3rd failure in a row; then `ok_guard` after each attempt (Simon, 2026-12-10)."""
                last = _meta(state, meta_key)
                last_ok = _meta(state, f"{meta_key}_ok") if ok_guard else None
                fails = int(_meta(state, f"{meta_key}_fails") or 0) if ok_guard else 0
                if (
                    (last and now - datetime.fromisoformat(last) < GUARD)
                    or (last_ok and now - datetime.fromisoformat(last_ok) < ok_guard)
                    or (fails >= BACK_OFF_AFTER and now - datetime.fromisoformat(last) < ok_guard)
                ):
                    parts.append(f"{label}skipped: recent fetch")
                    return
                _set_meta(state, meta_key, now.astimezone(UTC).isoformat())
                try:
                    n, found = work()
                    if ok_guard:
                        _set_meta(state, f"{meta_key}_ok", now.astimezone(UTC).isoformat())
                        _set_meta(state, f"{meta_key}_fails", "0")
                    _set_meta(state, f"{meta_key}_last_good", now.astimezone(UTC).isoformat())
                    run_ok(state, source=name)
                    alerts.extend(found)
                    parts.append(f"{label}ok: {n}" + ("" if name else " listings"))
                    ok.append(name)
                except ConfigError as e:  # a bad secret: one note (the signal), run stays green
                    if ok_guard:  # a bad setting fails every run: back off too (review 12-10)
                        _set_meta(state, f"{meta_key}_fails", str(fails + 1))
                    alerts.append(setup_note(name, str(e), _meta(state, f"{meta_key}_last_good")))
                    parts.append(f"{label}failed: ConfigError")
                except Exception as e:  # noqa: BLE001 - every failure feeds the heartbeat
                    if ok_guard:
                        _set_meta(state, f"{meta_key}_fails", str(fails + 1))
                    if isinstance(e, PartialRun):
                        alerts.extend(e.alerts)
                        ok.append(name)  # recorded: the digest may use it
                        e = e.cause
                    if name in ALERTING:
                        failures.append(e)
                    alerts.append(run_failed(state, now, f"{type(e).__name__}: {e}", source=name))
                    parts.append(f"{label}failed: {error_label(e)}")

            part(
                "",
                "last_fetch",
                "",
                lambda: _watch(hist, cfg, queue, booked, now, get, sleep, state),
            )
            if bf_get is not None:
                part(
                    "bf",
                    "bf_last_fetch",
                    "bf ",
                    lambda: _watch_bf(hist, cfg, _ok(bf_since, bf_err), now, bf_get, sleep),
                )
            if fv_get is not None:
                part(
                    "fv",
                    "fv_last_fetch",
                    "fv ",
                    lambda: _watch_fv(hist, cfg, _ok(fv_points, fv_err), state, now, fv_get, sleep),
                )
            if sbs_get is not None:
                part(
                    "sbs",
                    "sbs_last_fetch",
                    "sbs ",
                    lambda: _watch_sbs(hist, cfg, now, sbs_get, sleep),
                    ok_guard=cfg.sbs.every - GUARD_SLACK,
                )
            if hs_get is not None:
                part(
                    "hs",
                    "hs_last_fetch",
                    "hs ",
                    lambda: _watch_hs(hist, cfg, now, hs_get),
                    ok_guard=cfg.heimstaden.every - GUARD_SLACK,
                )
            if ak_get is not None:
                part(
                    "ak",
                    "ak_last_fetch",
                    "ak ",
                    lambda: _watch_ak(hist, cfg, state, now, ak_get, sleep),
                )
            if ok:  # after every part, so it has this run's data and survives either failing
                try:
                    alerts.append(
                        digest_alert(
                            hist, cfg, queue, booked, now, bf_since=bf_since, fv_points=fv_points
                        )
                    )
                    run_ok(state, source="digest")
                except Exception as e:  # noqa: BLE001 - digest only: own heartbeat, green
                    alerts.append(
                        run_failed(state, now, f"{type(e).__name__}: {e}", source="digest")
                    )
                    parts.append(f"digest failed: {error_label(e)}")
            if any(n < b for n, b in zip(_history_counts(hist), before, strict=True)):
                raise RuntimeError("history shrank; not saving")
            # A failed send is retried next run, but fails this one (Simon, 2026-11-28).
            done = dispatch(state, alerts, send, now)
            unsent = bool(done.failed)
            if any(a.kind == "digest" for a in done.sent):  # weekly whatever my days: public
                parts.append("digest sent")  # week 48 went missing unseen (Simon, 2026-11-30)
            if unsent:
                parts.append("send failed")  # no count: alert counts are private
            line = " · ".join(parts)
            failed = bool(failures) or unsent
        finally:
            hist.close()
            state.close()
        enc_p.write_bytes(encrypt(state_p.read_bytes(), key))
    ready.touch()
    print(line, flush=True)
    return 1 if failed else 0


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="housing_watch.run")
    p.add_argument("--data", required=True, type=Path)
    p.add_argument("--init", action="store_true", help="first run: no data branch yet")
    p.add_argument("--test-alert", action="store_true", help="send one test alert, nothing else")
    args = p.parse_args(argv)
    try:
        env = dict(os.environ)
        return run(
            args.data,
            env,
            get=http_get,
            bf_get=bf_get,
            fv_get=fv_get,
            sbs_get=sbs_get,
            hs_get=hs_get,
            ak_get=ak_get,
            send=make_send(env.get("NTFY_TOPIC", "")),
            sleep=time.sleep,
            now=datetime.now(UTC),
            init=args.init,
            test_alert=args.test_alert,
        )
    except Exception as e:  # noqa: BLE001 - the public log gets the type only
        print(f"error: {type(e).__name__}", flush=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
