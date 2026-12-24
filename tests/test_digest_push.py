"""The Sunday push (plan digest-push, Simon 2026-12-23): only what to apply for. Made-up data."""

from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from housing_watch import digest_md
from housing_watch.alerts import build_digest, digest_alert
from housing_watch.bf import BfDetail
from housing_watch.fv import FvDetail
from housing_watch.history import ak_record, bf_record, fv_record, hs_record, open_db, record
from housing_watch.ntfy import PUSH_MAX, _encode
from housing_watch.sssb import Detail
from tests.test_alerts import CFG, STHLM, STRIX, SUNDAY_18, T0, Q, fixture_listings
from tests.test_alerts_ak import _ref, make_ad
from tests.test_alerts_bf import CORRIDOR, bf_listings
from tests.test_alerts_bf import T0 as BF_T0
from tests.test_alerts_fv import DUVBO, PTS, fv_listings
from tests.test_alerts_hs import hs0

NONE = frozenset()
MON = datetime(2026, 11, 30, 12, 0, tzinfo=STHLM)
END = "Full list on the Mac: 2026-W48"
SINCE = date(2020, 1, 1)
EARLY = date(2027, 2, 1)


@pytest.fixture
def conn(tmp_path):
    c = open_db(tmp_path / "history.sqlite")
    yield c
    c.close()


def room(n=1, **kw):
    """A corridor room in Strix, top 132, rent 3,841: winnable with 180 days."""
    base = next(x for x in fixture_listings() if x.id == STRIX)
    return replace(base, id=f"9999-0000-{n:03d}", **kw)


def sssb(conn, rooms, deadlines=None, when=T0):
    details = {
        i: Detail(deadline=dl, applicants=3, top_days=132) for i, dl in (deadlines or {}).items()
    }
    record(conn, [replace(x, seen_at=when) for x in rooms], details, when)


def push(conn, now=SUNDAY_18, booked=NONE):
    return digest_alert(conn, CFG, Q, booked, now, bf_since=SINCE, fv_points=PTS)


def test_quiet_week(conn):
    sssb(conn, [room(top_days=999)])
    a = push(conn)
    assert a.title == "Week 48: nothing to apply for"
    assert a.body == END


def test_lists_open_rooms_by_deadline_unknown_last(conn):
    rooms = [room(1), room(2, area="Pax"), room(3, area="Forum", type="1 rum & pentry")]
    sssb(conn, rooms, {rooms[0].id: MON + timedelta(days=2), rooms[1].id: MON})
    a = push(conn)
    assert a.title == "Week 48: 3 to apply for"
    assert a.body.splitlines() == [
        "• Pax corridor, 3,841 kr · by Mon 30 Nov",
        "• Strix corridor, 3,841 kr · by Wed 2 Dec",
        "• Forum studio, 3,841 kr",
        END,
    ]


def test_at_most_five_then_a_count(conn):
    sssb(conn, [room(n) for n in range(1, 8)])
    a = push(conn)
    assert a.title == "Week 48: 7 to apply for"
    lines = a.body.splitlines()
    assert sum(x.startswith("• ") for x in lines) == 5
    assert lines[5:] == ["+2 more", END]


@pytest.mark.parametrize(
    "kw",
    [
        {"top_days": 999},
        {"rent": 9000},
        {"type": "2 rum & kök"},
        {"move_in": date(2027, 11, 1)},
    ],
)
def test_rooms_that_would_not_alert_are_left_out(conn, kw):
    sssb(conn, [room(**kw)])
    assert push(conn).body == END


def test_booked_removed_and_past_deadline_are_left_out(conn):
    rooms = [room(1), room(2), room(3), room(4, top_days=999)]
    past = SUNDAY_18 - timedelta(minutes=30)
    sssb(conn, rooms, {rooms[2].id: past})
    later = T0 + timedelta(hours=1)
    sssb(conn, [rooms[0], rooms[2], rooms[3]], when=later)  # room 2 removed
    a = push(conn, booked=frozenset({rooms[0].id}))
    assert a.title == "Week 48: nothing to apply for" and a.body == END


def test_a_late_push_leaves_out_what_has_closed_since_sunday(conn):
    sssb(conn, [room(1)], {room(1).id: MON})
    assert push(conn).title == "Week 48: 1 to apply for"
    assert push(conn, now=MON + timedelta(hours=1)).title == "Week 48: nothing to apply for"


def test_tied_and_over_budget_are_marked(conn):
    mine = Q.on(date(2026, 11, 29))
    sssb(conn, [room(1, top_days=mine, area="Forum", rent=6500)])
    assert push(conn).body.splitlines()[0] == "• Forum corridor, 6,500 kr · tied, over budget"


def test_early_move_in_line(conn):
    rooms = [
        room(1, move_in=EARLY, rent=4500),
        room(2, move_in=EARLY, rent=4600, area="Pax"),
        room(3, move_in=EARLY, rent=4700),
        room(4, move_in=EARLY, rent=6500, area="Forum"),  # over rent.max
        room(5, move_in=EARLY, top_days=999),
        room(6, move_in=EARLY, type="2 rum & kök"),
        room(7, move_in=EARLY),  # booked
    ]
    sssb(conn, rooms)
    a = push(conn, booked=frozenset({rooms[6].id}))
    assert a.title == "Week 48: nothing to apply for"
    assert a.body.splitlines() == [
        "3 rooms you could win, but move-in is before April: Strix 2, Pax 1. From 4,500 kr.",
        END,
    ]


def test_one_early_room(conn):
    sssb(conn, [room(1, move_in=EARLY, rent=4500)])
    assert push(conn).body.splitlines()[0] == (
        "1 room you could win, but move-in is before April: Strix. 4,500 kr."
    )


def test_many_early_areas_are_cut(conn):
    sssb(conn, [room(n, move_in=EARLY, area=f"Area{n}") for n in range(1, 8)])
    line = push(conn).body.splitlines()[0]
    assert "Area1 1, Area2 1, Area3 1, Area4 1, Area5 1, 2 other areas. From" in line


def bf(conn, det, **kw):
    x = replace(next(b for b in bf_listings() if b.id == CORRIDOR), rent=5400, rooms=1.0, **kw)
    bf_record(conn, [x], {CORRIDOR: det} if det else {}, BF_T0)
    return x


def test_bf_room(conn):
    bf(conn, BfDetail(date(2027, 7, 1), (date(2021, 1, 1),)), type="Studentlägenhet")
    a = push(conn)
    assert a.body.splitlines()[0] == (
        "• Norra Djurgården student flat (BF), 5,400 kr · by Sun 29 Nov"
    )


def test_bf_without_shown_applicants_is_marked(conn):
    bf(conn, BfDetail(date(2027, 7, 1), ()), type="Studentkorridor")
    assert push(conn).body.splitlines()[0].endswith("by Sun 29 Nov · no applicants shown")


@pytest.mark.parametrize("det", [None, BfDetail(date(2027, 7, 1), (date(2015, 1, 1),))])
def test_bf_unknown_or_behind_is_left_out(conn, det):
    bf(conn, det, type="Studentlägenhet")
    assert push(conn).body == END


def test_bf_needs_my_queue_date(conn):
    bf(conn, BfDetail(date(2027, 7, 1), ()), type="Studentlägenhet", bostad_snabbt=True)
    assert push(conn).title == "Week 48: 1 to apply for"
    a = digest_alert(conn, CFG, Q, NONE, SUNDAY_18)
    assert a.title == "Week 48: nothing to apply for"


def test_bf_early_rooms_are_not_claimed(conn):
    """A detail page with a move-in outside the window is never read again: the queue is stale."""
    bf(conn, BfDetail(EARLY, (date(2021, 1, 1),)), type="Studentlägenhet")
    assert push(conn).body == END


def fv(conn, det, **kw):
    x = replace(next(f for f in fv_listings() if f.id == DUVBO), **kw)
    fv_record(conn, [x], {DUVBO: det}, BF_T0)


def test_fv_room(conn):
    fv(conn, FvDetail(date(2027, 5, 1), 3000, 8))
    assert push(conn).body.splitlines()[0] == "• Duvbo studio (FV), 4,290 kr · by Mon 30 Nov"
    assert digest_alert(conn, CFG, Q, NONE, SUNDAY_18).body == END  # no points: no claim


def test_fv_early_rooms_are_not_claimed(conn):
    fv(conn, FvDetail(EARLY, 3000, 8))
    assert push(conn).body == END


def test_a_queue_not_read_in_the_last_48_hours_is_marked(conn):
    """BF and FV pages are read once, then only close to the deadline."""
    later = date(2026, 12, 10)
    fv(conn, FvDetail(date(2027, 5, 1), 3000, 8), deadline=later)
    det = BfDetail(date(2027, 7, 1), (date(2021, 1, 1),))
    bf(conn, det, type="Studentlägenhet", deadline=later)
    lines = push(conn).body.splitlines()[:2]
    assert all(x.endswith("by Thu 10 Dec · check queue") for x in lines)


def test_a_bf_or_fv_tie_may_be_my_own_application(conn):
    bf(conn, BfDetail(date(2027, 7, 1), (SINCE,)), type="Studentlägenhet")
    fv(conn, FvDetail(date(2027, 5, 1), PTS.on(date(2026, 11, 29)), 8))
    lines = push(conn).body.splitlines()[:2]
    assert all(x.endswith("tied (maybe you)") for x in lines)


@pytest.mark.parametrize("change", ["removed", "overtaken"])
def test_the_push_uses_the_sssb_list_as_it_is_now(conn, change):
    """Review: not the 17:00 cutoff, which the weekly counts keep."""
    sssb(conn, [room(1), room(2, top_days=999)])
    now = SUNDAY_18
    left = [room(2, top_days=999)] + ([room(1, top_days=999)] if change == "overtaken" else [])
    sssb(conn, left, when=now)
    assert push(conn, now=now).title == "Week 48: nothing to apply for"
    d = build_digest(conn, CFG, Q, NONE, now)
    assert "2 seen, 1 winnable" in d.title  # the counts still end at 17:00


def test_a_room_first_seen_in_this_run_is_in_the_push(conn):
    sssb(conn, [room(1)], when=SUNDAY_18)
    assert push(conn).title == "Week 48: 1 to apply for"


def test_a_deadline_learnt_after_the_cutoff_counts(conn):
    sssb(conn, [room(1)])
    sssb(conn, [room(1)], {room(1).id: MON}, when=SUNDAY_18)
    assert "by Mon 30 Nov" in push(conn).body
    assert push(conn, now=MON + timedelta(hours=1)).body == END


def test_ak_ad_never_shows_the_street(conn):
    old, new = SUNDAY_18 - timedelta(days=9), SUNDAY_18 - timedelta(days=2)
    a1 = make_ad("a1", seen_at=old)
    ak_record(conn, [_ref(a1)], [a1], old)
    a2 = make_ad("a2", seen_at=new, rent=6500, town="Solna")
    ak_record(conn, [_ref(a1), _ref(a2)], [a2], new)
    a = push(conn)
    assert a.body.splitlines()[:2] == [
        "• Stockholm flat (AK), 5,500 kr · fits",
        "• Solna flat (AK), 6,500 kr · new, fits, over budget",
    ]
    assert "Testgatan" not in a.title + a.body


def test_sources_that_never_alert_get_one_line(conn):
    base = hs0(T0)[0]
    fit = dict(rooms="1 rum och kök", rent=5000)
    hs_record(
        conn,
        [
            replace(base, id="1", move_in=date(2027, 5, 1), **fit),
            replace(base, id="2", move_in=None, **fit),
            replace(base, id="3", move_in=EARLY, **fit),
            replace(base, id="4", move_in=date(2027, 5, 1), **{**fit, "rent": 9000}),
        ],
        T0,
    )
    bf(conn, None, type="Kollektivbostad")
    a = push(conn)
    assert a.title == "Week 48: nothing to apply for"
    assert a.body.splitlines() == [
        "Also in the full list: Heimstaden 2, BF collective houses 1.",
        END,
    ]


def test_the_worst_case_fits_the_phone(conn):
    long = "Lappkärrsbergetåäö"
    sssb(
        conn,
        [room(n, area=long) for n in range(1, 30)]
        + [room(n, area=f"{long}{n}", move_in=EARLY) for n in range(30, 60)],
    )
    a = push(conn)
    msg = {"topic": "t" * 64, "title": a.title, "message": a.body, "priority": 2}
    assert len(_encode(msg)) < PUSH_MAX / 2
    assert a.body.endswith(END)


def test_the_mac_file_opens_with_the_push(conn):
    sssb(conn, [room(1), room(2, move_in=EARLY, area="Pax")], {room(1).id: MON})
    a = push(conn)
    d = build_digest(conn, CFG, Q, NONE, SUNDAY_18)
    text = digest_md.render(d, built=SUNDAY_18)
    top, rest = text.split("## Summary")
    assert f"**{a.title}**" in top
    assert "- [Strix corridor, 3,841 kr · by Mon 30 Nov](https://minasidor.sssb.se/" in top
    assert "\n1 room you could win, but move-in is before April: Pax. 3,841 kr.\n" in top
    assert "Full list on the Mac" not in text
    assert "Weekly digest, week 48: 2 seen, 1 winnable" in rest  # the counts stay in the file


def test_a_rebuilt_week_uses_that_weeks_deadline(conn):
    """A deadline learnt after the week (a re-listing) doesn't change the rebuilt file."""
    sssb(conn, [room(1)], {room(1).id: MON})
    after = SUNDAY_18 + timedelta(days=2)
    sssb(conn, [room(1)], {room(1).id: MON + timedelta(days=7)}, when=after)
    sunday = datetime(2026, 11, 29, 17, 0, tzinfo=STHLM)
    d = build_digest(conn, CFG, Q, NONE, after + timedelta(days=6), moment=sunday)
    assert [p.text for p in d.picks] == ["Strix corridor, 3,841 kr · by Mon 30 Nov"]


def test_a_fixed_term_room_is_listed_once_not_as_early(conn):
    sssb(conn, [room(1, move_in=EARLY, flags=("Tidsbestämt hyresavtal",))])
    a = push(conn)
    assert a.title == "Week 48: 1 to apply for"
    assert a.body.splitlines() == ["• Strix corridor, 3,841 kr · fixed term", END]


def test_an_ak_sublet_room_is_called_a_room(conn):
    ad = make_ad(housing="room", move_in=EARLY, seen_at=T0)
    ak_record(conn, [_ref(ad)], [ad], T0)
    assert "Stockholm room (AK), 5,500 kr" in push(conn).body


def test_the_mac_list_does_not_call_a_fixed_term_room_too_early(conn):
    fixed = ("Tidsbestämt hyresavtal",)
    sssb(conn, [room(1, move_in=EARLY, flags=fixed), room(2, move_in=EARLY, flags=())])
    d = build_digest(conn, CFG, Q, NONE, SUNDAY_18, bf_since=SINCE, fv_points=PTS)
    rows = [r.text for r in next(s for s in d.sections if s.name == "SSSB").rows]
    assert rows[0].endswith("winnable, fixed term, move-in 2027-02-01")
    assert rows[1].endswith("winnable, early move-in 2027-02-01")
