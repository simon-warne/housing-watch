"""Repeated-state and "lead regained" alerts for SSSB (plan watch-hardening, Simon 2026-12-17).

state.db v2 keeps each active listing's last state (winnable, tied, quiet; held or lost when
booked) and an episode count. A change of state starts a new episode, and a new episode is a
new alert key, so tied → winnable → tied pings three times. Episode 0 keeps the old keys, so
the first run after the upgrade sends nothing already sent. Queue days are made up.
"""

import sqlite3
from dataclasses import replace
from datetime import timedelta

import pytest

from housing_watch.alerts import STATE_SCHEMA, dispatch, listing_alerts, open_state
from housing_watch.history import open_db, record
from tests.test_alerts import CFG, FORUM, T0, Phone, Q, fixture_listings

ROOM = "2405-0508-011"  # Roslagstull corridor room, eligible; I have 180 days on T0's date
BOOKED = frozenset({ROOM})


@pytest.fixture
def state(tmp_path):
    conn = open_state(tmp_path / "state.db")
    yield conn
    conn.close()


@pytest.fixture
def hist(tmp_path):
    conn = open_db(tmp_path / "h.sqlite")
    yield conn
    conn.close()


def room(when, **kw):
    x = next(x for x in fixture_listings(when) if x.id == ROOM)
    return replace(x, **kw)


def step(hist, state, phone, i, *, booked=frozenset(), skip=frozenset(), **kw):
    """Run i (half-hourly, same day: 180 days throughout) with the room changed by kw."""
    now = T0 + timedelta(minutes=30 * i)
    record(hist, [room(now, **kw)], {}, now)
    alerts = listing_alerts(hist, CFG, Q, booked, now, skip=skip, state=state)
    return dispatch(state, alerts, phone, now).sent


def titles(sent):
    return [a.title.split(":")[0] for a in sent]


def row(state, lid=ROOM):
    return state.execute("SELECT * FROM listing_states WHERE listing_id = ?", (lid,)).fetchone()


# --- repeats ---
def test_tied_winnable_tied_pings_three_times(hist, state):
    phone = Phone()
    for i, top in enumerate((180, 179, 180)):
        step(hist, state, phone, i, top_days=top)
    assert titles(phone.got) == ["Winnable (tied)", "Winnable", "Winnable (tied)"]
    assert [a.state_key for a in phone.got] == [
        "tied@2026-11-26",
        "winnable@2026-11-26#1",
        "tied@2026-11-26#2",
    ]


def test_winnable_again_after_a_spell_behind(hist, state):
    phone = Phone()
    for i, top in enumerate((179, 200, 200, 179)):
        step(hist, state, phone, i, top_days=top)
    assert titles(phone.got) == ["Winnable", "Winnable"]
    assert [a.state_key for a in phone.got] == ["winnable@2026-11-26", "winnable@2026-11-26#2"]


def test_no_change_no_repeat(hist, state):
    phone = Phone()
    for i in range(4):
        step(hist, state, phone, i, top_days=179)
    assert titles(phone.got) == ["Winnable"]
    assert row(state)["episode"] == 0


def test_lead_lost_regained_lost(hist, state):
    phone = Phone()
    # My own booking makes me top with 180; someone with 200 days books, cancels, books again.
    for i, top in enumerate((180, 200, 180, 200)):
        step(hist, state, phone, i, booked=BOOKED, top_days=top)
    assert [a.kind for a in phone.got] == ["lead_lost", "lead_regained", "lead_lost"]
    assert [a.state_key for a in phone.got] == [
        "lost@2026-11-26#1",
        "regained@2026-11-26#2",
        "lost@2026-11-26#3",
    ]


def test_lead_regained_wording(hist, state):
    phone = Phone()
    step(hist, state, phone, 0, booked=BOOKED, top_days=200)
    (a,) = step(hist, state, phone, 1, booked=BOOKED, top_days=180, applicants=4)
    assert a.priority == "high"
    assert a.title == "Lead regained: Roslagstull, " + room(T0).address
    assert a.body.startswith("You're top again with 180 days · 4 applicants")
    assert a.url.startswith("https://")


def test_held_from_the_start_is_quiet(hist, state):
    phone = Phone()
    for i in range(3):
        step(hist, state, phone, i, booked=BOOKED, top_days=180)
    assert phone.got == []
    assert row(state)["state"] == "held"


# --- the upgrade ---
def test_v1_state_db_migrates_without_resending(tmp_path, hist):
    p = tmp_path / "old.db"
    old = sqlite3.connect(p)
    old.executescript(STATE_SCHEMA)
    old.execute("PRAGMA user_version = 1")
    # What v1 already sent for this listing: tied, then winnable.
    for key in ("tied@2026-11-26", "winnable@2026-11-26"):
        old.execute(
            "INSERT INTO alerts (listing_id, kind, state_key, sent_at, message) "
            "VALUES (?, 'winnable', ?, ?, 'm')",
            (ROOM, key, T0.isoformat()),
        )
    old.commit()
    old.close()
    state = open_state(p)
    assert state.execute("PRAGMA user_version").fetchone()[0] == 2
    phone = Phone()
    step(hist, state, phone, 0, top_days=179)  # still winnable
    assert phone.got == []
    step(hist, state, phone, 1, top_days=180)  # a real change after the upgrade
    assert [a.state_key for a in phone.got] == ["tied@2026-11-26#1"]


def test_fresh_state_db_is_v2(state):
    assert state.execute("PRAGMA user_version").fetchone()[0] == 2
    assert row(state) is None


def test_newer_state_db_is_refused(tmp_path):
    p = tmp_path / "new.db"
    c = sqlite3.connect(p)
    c.execute("PRAGMA user_version = 3")
    c.close()
    with pytest.raises(RuntimeError, match="newer"):
        open_state(p)


# --- edge cases ---
def test_skipped_listing_keeps_its_state(hist, state):
    phone = Phone()
    step(hist, state, phone, 0, top_days=180)  # tied
    step(hist, state, phone, 1, skip=frozenset({ROOM}), top_days=179)  # detail page failed
    assert row(state)["state"] == "tied" and row(state)["episode"] == 0
    step(hist, state, phone, 2, top_days=180)  # tied again: no change, no ping
    assert titles(phone.got) == ["Winnable (tied)"]


def test_skipped_booked_listing_never_regains(hist, state):
    # A stale figure can only be too low, so it can't prove the lead is back.
    phone = Phone()
    step(hist, state, phone, 0, booked=BOOKED, top_days=200)
    step(hist, state, phone, 1, booked=BOOKED, skip=BOOKED, top_days=180)
    assert [a.kind for a in phone.got] == ["lead_lost"]
    assert row(state)["state"] == "lost"


def test_skipped_booked_listing_still_loses_its_lead(hist, state):
    phone = Phone()
    step(hist, state, phone, 0, booked=BOOKED, top_days=180)
    step(hist, state, phone, 1, booked=BOOKED, skip=BOOKED, top_days=200)
    assert [a.kind for a in phone.got] == ["lead_lost"]


def test_republished_listing_starts_at_episode_zero(hist, state):
    phone = Phone()
    step(hist, state, phone, 0, top_days=180)
    step(hist, state, phone, 1, top_days=179)  # episode 1
    later = T0.date() + timedelta(days=6)
    step(hist, state, phone, 2, top_days=179, published=later)
    assert phone.got[-1].state_key == f"winnable@{later.isoformat()}"
    assert row(state)["episode"] == 0


def test_failed_send_is_retried_under_the_same_key(hist, state):
    phone = Phone(fail_on={ROOM})
    step(hist, state, phone, 0, top_days=180)
    step(hist, state, phone, 1, top_days=179)  # winnable, episode 1: send fails
    phone.fail_on.clear()
    sent = step(hist, state, phone, 2, top_days=179)
    assert [a.state_key for a in sent] == ["winnable@2026-11-26#1"]


def test_removed_listings_are_pruned(hist, state):
    phone = Phone()
    step(hist, state, phone, 0, top_days=179)
    now = T0 + timedelta(minutes=30)
    other = next(x for x in fixture_listings(now) if x.id == FORUM)
    record(hist, [other], {}, now)  # the room is gone
    listing_alerts(hist, CFG, Q, frozenset(), now, state=state)
    assert row(state) is None
    assert row(state, FORUM)["state"] == "quiet"


def test_without_state_keys_are_as_before(hist):
    record(hist, [room(T0, top_days=180)], {}, T0)
    (a,) = listing_alerts(hist, CFG, Q, frozenset(), T0)
    assert a.state_key == "tied@2026-11-26"


# --- review fixes ---
def at(hist, state, phone, when, *, booked=frozenset(), **kw):
    record(hist, [room(when, **kw)], {}, when)
    alerts = listing_alerts(hist, CFG, Q, booked, when, state=state)
    return dispatch(state, alerts, phone, when).sent


# 26 Nov 23:37 CET; my +1 day lands at 00:00, SSSB's in the 00:07 or the 00:37 run.
EVE = T0.replace(hour=22, minute=37)


def test_midnight_rollover_lag_is_no_repeat(hist, state):
    # Review finding: SSSB adds its +1 to some listings one run after mine, so a tied listing
    # reads as winnable at 00:07 and tied again at 00:37. That must not ping twice a night.
    phone = Phone()
    at(hist, state, phone, EVE, top_days=180)  # tied, 180 vs 180
    at(hist, state, phone, EVE + timedelta(minutes=30), top_days=180)  # 00:07: 181 vs 180
    at(hist, state, phone, EVE + timedelta(minutes=60), top_days=181)  # 00:37: SSSB caught up
    at(hist, state, phone, EVE + timedelta(minutes=90), top_days=181)  # 01:07
    assert titles(phone.got) == ["Winnable (tied)"]
    assert row(state)["state"] == "tied" and row(state)["episode"] == 0


def test_real_change_in_the_rollover_hour_pings_after_it(hist, state):
    phone = Phone()
    at(hist, state, phone, EVE, top_days=180)  # tied
    at(hist, state, phone, EVE + timedelta(minutes=30), top_days=180)  # 00:07: held back
    at(hist, state, phone, EVE + timedelta(minutes=60), top_days=180)  # 00:37: held back
    sent = at(hist, state, phone, EVE + timedelta(minutes=90), top_days=180)  # 01:07
    assert [a.state_key for a in sent] == ["winnable@2026-11-26#1"]


def test_booked_rollover_lag_is_no_lead_lost(hist, state):
    phone = Phone()
    at(hist, state, phone, EVE, booked=BOOKED, top_days=180)  # held
    # 00:07: someone at 181 already has SSSB's +1, mine is 181 too: still held, no ping.
    at(hist, state, phone, EVE + timedelta(minutes=30), booked=BOOKED, top_days=181)
    assert phone.got == []


def test_episodes_survive_a_listing_missing_for_one_run(hist, state):
    # Review finding: a listing off the list for one run lost its row; back with the same
    # `published` it restarted at episode 0, and its next keys were already in the log.
    phone = Phone()
    step(hist, state, phone, 0, top_days=180)  # tied, episode 0
    step(hist, state, phone, 1, top_days=179)  # winnable, episode 1
    now = T0 + timedelta(minutes=60)
    record(hist, [next(x for x in fixture_listings(now) if x.id == FORUM)], {}, now)
    listing_alerts(hist, CFG, Q, frozenset(), now, state=state)  # the room is gone: pruned
    step(hist, state, phone, 3, top_days=180)  # back, tied
    step(hist, state, phone, 4, top_days=179)  # winnable again
    assert titles(phone.got) == ["Winnable (tied)", "Winnable", "Winnable (tied)", "Winnable"]
    assert len({a.state_key for a in phone.got}) == 4
