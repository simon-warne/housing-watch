"""SSSB contract terms in the alerts (plan sssb-contract-terms, Simon 2026-12-25). Offline;
queue days and notes are made up, apart from the two saved detail pages."""

import copy
import sqlite3
from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from housing_watch import run as runmod
from housing_watch.alerts import FIXED_TERM_NOTE, _last_call, listing_alerts, open_state
from housing_watch.history import MIGRATIONS, SCHEMA_VERSION, latest, open_db, record
from housing_watch.history import deadline as stored_deadline
from housing_watch.ntfy import PUSH_MAX
from housing_watch.rules import classify
from housing_watch.sssb import Contract, Detail, detail_url, parse_detail
from tests.test_alerts import CFG, STHLM, STRIX, T0, Q, fixture_listings, load
from tests.test_run import FakeSSSB, _unwrap, _wrap, go

NOTES = "objektpubliceringstexter"
FORUM = "2118-0405-003"
DL = datetime(2026, 11, 30, 16, 0, tzinfo=STHLM)
LEAVE = "May have to leave early: renovation planned"
NO_RIGHT = "No right to stay: SSSB can end the contract"
UNCLEAR = "Contract terms unclear: check the listing"
WAIVER = "Du behöver signera ett avstående från besittningsskydd."


@pytest.fixture
def hist(tmp_path):
    conn = open_db(tmp_path / "history.sqlite")
    yield conn
    conn.close()


def strix(**kw):
    return replace(next(x for x in fixture_listings() if x.id == STRIX), **kw)


def det(kind, dl=DL):
    return Detail(deadline=dl, applicants=5, top_days=132, contract=kind)


def page(notes):
    p = copy.deepcopy(load("2026-11-26-detail-5102-3203-028.jsonp"))
    p["html"][NOTES] = notes
    return p


# --- reading ---
def test_the_saved_forum_page_may_have_to_be_left_early():
    d = parse_detail(load("2026-12-24-detail-notes-2118-0405-003.jsonp"), FORUM, ("Max 4 år",))
    assert d.contract == Contract.LEAVE_EARLY


@pytest.mark.parametrize(
    ("notes", "flags", "want"),
    [
        ("", (), Contract.STANDARD),  # what SSSB sends for a room without notes (Jerum, 24 Dec)
        ("", ("10 mån hyra", "Elström ingår"), Contract.STANDARD),
        ("", ("Max 4 år",), Contract.UNKNOWN),
        (f"<div><h4>Viktigt</h4>{WAIVER}</div>", (), Contract.NO_RIGHT),
        ("<div><h4>Nytt</h4>Något helt nytt.</div>", (), Contract.UNKNOWN),
        ("<div", (), Contract.UNKNOWN),
        ("<h4>Nyrenoverad bostad</h4>Avtalet gäller längst till 2028-06-30.", (), Contract.UNKNOWN),
        ("<h4>Hiss</h4>Ja.<p>You waive your right to stay.</p>", (), Contract.UNKNOWN),
        (None, (), None),  # not readable, unlike read but not recognised
        ([1], (), None),
    ],
)
def test_odd_notes_never_cost_the_deadline(notes, flags, want):
    d = parse_detail(page(notes), STRIX, flags)
    assert (d.contract, d.deadline, d.top_days) == (want, DL, 132)


def test_a_page_without_the_notes_widget_says_nothing():
    d = parse_detail(load("2026-11-26-detail-5102-3203-028.jsonp"), STRIX)
    assert d.contract is None and d.deadline == DL


def test_the_notes_come_with_the_same_request():
    assert NOTES in detail_url(strix())


# --- history ---
def test_v7_gains_the_column_and_keeps_its_rows(tmp_path):
    p = tmp_path / "old.sqlite"
    c = sqlite3.connect(p)
    c.executescript("BEGIN;" + "".join(MIGRATIONS[:7]) + "PRAGMA user_version = 7; COMMIT;")
    c.execute("INSERT INTO listings (id, first_seen) VALUES ('x', 't')")
    c.execute(
        "INSERT INTO observations (listing_id, seen_at, area, area_code, address, type, size_m2,"
        " rent, floor, flags_json, move_in, published, applicants, detail_url)"
        " VALUES ('x', 't', 'a', 'a', 'a', 'a', 1, 1, 1, '[]', 'd', 'd', 0, 'u')"
    )
    c.commit()
    before = c.execute("SELECT * FROM observations").fetchall()
    c.close()
    new = open_db(p)
    assert SCHEMA_VERSION == 8 == new.execute("PRAGMA user_version").fetchone()[0]
    assert [tuple(r) for r in new.execute("SELECT * FROM observations")] == [(*before[0], None)]
    new.close()


def test_terms_are_kept_until_the_room_is_published_again(hist):
    t1, t2 = T0 + timedelta(minutes=30), T0 + timedelta(days=5)
    record(hist, [strix()], {STRIX: det(Contract.NO_RIGHT)}, T0)
    assert record(hist, [strix(seen_at=t1)], {}, t1).unchanged == 1
    assert latest(hist, STRIX).contract == Contract.NO_RIGHT
    # Relisted at once: SSSB's list never shows it gone, only `published` changes.
    record(hist, [strix(seen_at=t2, published=date(2026, 12, 1))], {}, t2)
    assert latest(hist, STRIX).contract is None and stored_deadline(hist, STRIX) is None


def test_terms_are_forgotten_when_a_room_comes_back(hist):
    other = replace(strix(), id="0000-0000-001")
    record(hist, [strix(), other], {STRIX: det(Contract.NO_RIGHT)}, T0)
    for n, xs in enumerate([[other], [strix(), other]], 1):
        at = T0 + timedelta(minutes=30 * n)
        record(hist, [replace(x, seen_at=at) for x in xs], {}, at)
    assert latest(hist, STRIX).contract is None


# --- which rooms are read ---
def test_a_room_with_a_deadline_but_no_terms_is_read_once(hist):
    far = T0 + timedelta(days=10)
    record(hist, [strix()], {STRIX: det(None, far)}, T0)
    hist.execute("UPDATE observations SET contract = NULL")  # as every v7 row
    assert runmod.pick_details(hist, [strix()], CFG, T0) == [strix()]
    t1 = T0 + timedelta(minutes=30)
    record(hist, [strix(seen_at=t1)], {STRIX: det(Contract.UNKNOWN, far)}, t1)
    assert runmod.pick_details(hist, [strix(seen_at=t1)], CFG, t1) == []


def test_a_republished_room_is_read_the_same_run(hist):
    record(hist, [strix()], {STRIX: det(Contract.STANDARD)}, T0)
    later = DL + timedelta(minutes=7)
    again = strix(seen_at=later, published=date(2026, 11, 30))
    assert runmod.pick_details(hist, [again], CFG, later) == [again]


def test_a_room_republished_at_its_deadline_still_alerts(hist):
    """Its old deadline used to stay, so the room counted as closed and never alerted."""
    record(hist, [strix()], {STRIX: det(Contract.STANDARD)}, T0)
    later = DL + timedelta(minutes=7)
    record(hist, [strix(seen_at=later, published=date(2026, 11, 30))], {}, later)
    (a,) = listing_alerts(hist, CFG, Q, frozenset(), later)
    assert a.kind == "winnable" and "Book by" not in a.body


def test_a_room_back_after_a_run_off_the_list_is_read_at_once(hist):
    far, other = T0 + timedelta(days=10), replace(strix(), id="0000-0000-001", type="4 rum & kök")
    record(hist, [strix(), other], {STRIX: det(Contract.NO_RIGHT, far)}, T0)
    t1, t2 = (T0 + timedelta(minutes=30 * n) for n in (1, 2))
    record(hist, [replace(other, seen_at=t1)], {}, t1)
    assert runmod.pick_details(hist, [strix(seen_at=t2)], CFG, t2) == [strix(seen_at=t2)]


def test_a_new_room_goes_before_old_ones_that_only_lack_terms(hist, monkeypatch):
    monkeypatch.setattr(runmod, "SSSB_DETAIL_CAP", 1)
    far, new = T0 + timedelta(days=10), strix(id="0000-0000-001", rent=5900)
    record(hist, [strix()], {STRIX: det(None, far)}, T0)
    hist.execute("UPDATE observations SET contract = NULL")
    assert runmod.pick_details(hist, [strix(), new], CFG, T0) == [new]


def test_an_unreadable_page_keeps_known_terms(hist):
    t1 = T0 + timedelta(minutes=30)
    record(hist, [strix()], {STRIX: det(Contract.NO_RIGHT)}, T0)
    record(hist, [strix(seen_at=t1)], {STRIX: det(None)}, t1)
    assert latest(hist, STRIX).contract == Contract.NO_RIGHT


def test_unreadable_terms_are_unknown_so_the_page_is_not_read_every_run(hist):
    record(hist, [strix()], {STRIX: det(None)}, T0)
    assert latest(hist, STRIX).contract == Contract.UNKNOWN


def test_a_detail_page_behind_the_list_is_read_again_not_believed(tmp_path):
    """Republished, but the detail page still shows the old, passed deadline."""
    sssb = FakeSSSB()
    sssb.set_items([i for i in sssb.items if i["objektNr"] == STRIX])
    go(tmp_path, sssb, T0)
    sssb.items[0]["publiceratDatum"] = "2026-11-30"
    late = sssb.deadline + timedelta(minutes=7)
    rc, phone, _ = go(tmp_path, sssb, late)
    assert rc == 0 and [a for a in phone.got if a.listing_id] == []  # quiet, not a failed run
    sssb.deadline += timedelta(days=4)
    rc, phone, _ = go(tmp_path, sssb, late + timedelta(minutes=30))
    assert [a.kind for a in phone.got] == ["winnable"] and "Book by" in phone.got[0].body


# --- the push ---
CASES = [
    (Contract.STANDARD, None),
    (Contract.LEAVE_EARLY, LEAVE),
    (Contract.NO_RIGHT, NO_RIGHT),
    (Contract.FIXED, FIXED_TERM_NOTE),
    (Contract.UNKNOWN, UNCLEAR),
    (None, UNCLEAR),  # not read yet: silence would look like a standard contract
]


def notes_in(body):
    return [n for n in (LEAVE, NO_RIGHT, FIXED_TERM_NOTE, UNCLEAR) if n in body.split("\n")]


@pytest.mark.parametrize(("kind", "line"), CASES)
def test_the_line_in_winnable_and_last_call(hist, kind, line):
    record(hist, [strix()], {STRIX: det(kind)}, T0)
    want = [line] if line else []
    (a,) = listing_alerts(hist, CFG, Q, frozenset(), T0)
    assert a.kind == "winnable" and notes_in(a.body) == want
    late = DL - timedelta(hours=3)
    (b,) = listing_alerts(hist, CFG, Q, frozenset(), late)
    assert b.kind == "last_call" and notes_in(b.body) == want
    assert max(len(f"{x.title}{x.body}{x.url}".encode()) for x in (a, b)) < PUSH_MAX


def test_the_fixed_term_flag_gives_its_line_only():
    x = strix(flags=("Tidsbestämt hyresavtal",), contract=Contract.UNKNOWN)
    b = _last_call(classify(x, CFG, 180), 180, DL, DL - timedelta(hours=3), CFG)
    assert notes_in(b.body) == [FIXED_TERM_NOTE]


def test_new_terms_alone_never_ping_again(hist, tmp_path):
    state = open_state(tmp_path / "state.db")
    keys = []
    for n, kind in enumerate([Contract.UNKNOWN, Contract.NO_RIGHT]):
        at = T0 + timedelta(minutes=30 * n)
        record(hist, [strix(seen_at=at)], {STRIX: det(kind)}, at)
        (a,) = listing_alerts(hist, CFG, Q, frozenset(), at, state=state)
        keys.append((a.kind, a.listing_id, a.state_key))
    state.close()
    assert keys[0] == keys[1]


def test_a_whole_run_puts_the_terms_in_the_push(tmp_path):
    sssb = FakeSSSB()

    def get(url):
        body = sssb(url)
        if "refid=" not in url:
            return body
        p = _unwrap(body)
        p["html"][NOTES] = f"<div><h4>Viktigt</h4>{WAIVER}</div>"
        return _wrap(p)

    rc, phone, _ = go(tmp_path, get, T0)
    assert rc == 0 and phone.got
    assert all(notes_in(a.body) == [NO_RIGHT] for a in phone.got)
