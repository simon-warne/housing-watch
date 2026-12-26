"""A rebuilt past week shows each listing as it was at the week's end."""

from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from housing_watch.bf import BfDetail
from housing_watch.fv import FvDetail
from housing_watch.history import (
    bf_record,
    bf_seen_since,
    fv_record,
    fv_seen_since,
    hs_record,
    hs_seen_since,
    sbs_record,
    sbs_seen_since,
)
from tests.test_alerts_bf import bf_listings
from tests.test_alerts_fv import fv_listings
from tests.test_alerts_hs import hs0
from tests.test_alerts_sbs import sbs0
from tests.test_digest_md import STHLM, T0, all_sources, cli

SINCE = T0 - timedelta(days=1)
END = T0 + timedelta(days=1)  # the week's end
LATER = END + timedelta(days=2)
NEW_BF = BfDetail(date(2027, 8, 1), (date(2015, 2, 3),))
NEW_FV = FvDetail(date(2027, 6, 1), 4321, 9)


@pytest.fixture
def conn(tmp_path):
    c = all_sources(tmp_path / "history.sqlite")
    yield c
    c.close()


def change_everything(conn) -> None:
    """After the week's end: higher rents, later deadlines, longer queues."""
    bf = [replace(x, rent=1, deadline=x.deadline + timedelta(days=9)) for x in bf_listings(LATER)]
    bf_record(conn, bf, {x.id: NEW_BF for x in bf}, LATER)
    fv = [replace(x, rent=1, deadline=x.deadline + timedelta(days=9)) for x in fv_listings(LATER)]
    fv_record(conn, fv, {x.id: NEW_FV for x in fv}, LATER)
    sbs_record(conn, [replace(x, rent=1) for x in sbs0(LATER)], LATER)
    hs_record(conn, [replace(x, rent=1) for x in hs0(LATER)], LATER)


READERS = [bf_seen_since, fv_seen_since, sbs_seen_since, hs_seen_since]


@pytest.mark.parametrize("seen_since", READERS)
def test_later_changes_do_not_reach_a_past_week(conn, seen_since):
    before = seen_since(conn, SINCE, END)
    assert before
    change_everything(conn)
    assert seen_since(conn, SINCE, END) == before


@pytest.mark.parametrize("seen_since", READERS)
def test_the_current_week_still_uses_the_latest_state(conn, seen_since):
    change_everything(conn)
    assert {r[0].rent for r in seen_since(conn, SINCE)} == {1}


def test_a_row_seen_exactly_at_the_end_counts(conn):
    bf = [replace(x, rent=1) for x in bf_listings(END)]
    bf_record(conn, bf, {}, END)
    assert {x.rent for x, _, _ in bf_seen_since(conn, SINCE, END)} == {1}


@pytest.mark.parametrize("days", [20, 6])  # 6: week 48 is still the latest finished week
def test_a_rebuilt_digest_file_does_not_change_later(tmp_path, conn, days):
    args = ["--history", str(tmp_path / "history.sqlite"), "--week", "2026-W48"]
    now = T0 + timedelta(days=days)
    path = tmp_path / "digests" / "2026-W48.md"
    assert cli(tmp_path, args, now=now)[0] == 0
    before = path.read_text()
    late = T0 + timedelta(days=5)  # after Sunday 29 November 17:00
    fv = [replace(x, rent=1) for x in fv_listings(late)]
    fv_record(conn, fv, {x.id: NEW_FV for x in fv}, late)
    bf = bf_listings(late)
    bf_record(conn, bf, {x.id: NEW_BF for x in bf}, late)
    assert cli(tmp_path, args, now=now)[0] == 0
    assert path.read_text() == before


@pytest.mark.parametrize(("hours", "current"), [(1, True), (23, True), (25, False)])
def test_a_late_digest_uses_current_data_only_while_the_push_would(tmp_path, conn, hours, current):
    """Up to 24 h late (a sleeping Mac) the file matches the push, which uses its own run's data."""
    moment = datetime(2026, 11, 29, 17, 0, tzinfo=STHLM)
    late = moment + timedelta(minutes=30)
    fv_record(conn, [replace(x, rent=1) for x in fv_listings(late)], {}, late)
    args = ["--history", str(tmp_path / "history.sqlite")]
    assert cli(tmp_path, args, now=moment + timedelta(hours=hours))[0] == 0
    text = (tmp_path / "digests" / "2026-W48.md").read_text()
    assert (", 1 kr" in text) == current
