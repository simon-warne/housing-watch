"""When only one detail slot is available, all sources prefer a flat above ground."""

from dataclasses import replace
from datetime import timedelta

import pytest

from housing_watch import run
from housing_watch.bf import LIST_URL as BF_LIST
from housing_watch.bf import parse_bf_list
from housing_watch.config import load_config
from housing_watch.fv import LIST_URL as FV_LIST
from housing_watch.fv import parse_fv_list
from housing_watch.history import open_db, record
from housing_watch.sssb import Detail, parse_list
from tests.test_run import STRIX, T0, FakeSSSB
from tests.test_run_bf import CORRIDOR, FakeBF
from tests.test_run_fv import DUVBO, FakeFV


@pytest.mark.parametrize("source", ["sssb", "bf", "fv"])
def test_one_remaining_detail_slot(source, monkeypatch):
    if source == "sssb":
        seed = next(x for x in parse_list(FakeSSSB().list, T0) if x.id == STRIX)
        pick = run.pick_details
    elif source == "bf":
        seed = parse_bf_list(FakeBF([CORRIDOR])(BF_LIST), T0)[0]
        pick = run.pick_bf_details
    else:
        seed = parse_fv_list(FakeFV([DUVBO])(FV_LIST), T0)[0]
        pick = run.pick_fv_details
    flats = [replace(seed, id=str(i), floor=floor) for i, floor in enumerate([-1, 0, 1])]
    monkeypatch.setattr(run, "DETAIL_CAP", 1)
    monkeypatch.setattr(run, "SSSB_DETAIL_CAP", 1)
    hist = open_db(":memory:")
    try:
        assert pick(hist, flats, load_config("config.yaml"), T0) == [flats[2]]
    finally:
        hist.close()


def test_23_sssb_listings_closing_within_48h_all_get_a_detail():
    """July 2026's peak (plan watch-hardening): one run fetches all 23 under the SSSB cap."""
    seed = next(x for x in parse_list(FakeSSSB().list, T0) if x.id == STRIX)
    xs = [replace(seed, id=f"0000-0000-{i:03d}") for i in range(23)]
    hist = open_db(":memory:")
    try:
        dl = T0 + timedelta(hours=40)
        record(hist, xs, {x.id: Detail(deadline=dl, applicants=3, top_days=100) for x in xs}, T0)
        later = T0 + timedelta(minutes=30)
        xs = [replace(x, seen_at=later) for x in xs]
        assert len(run.pick_details(hist, xs, load_config("config.yaml"), later)) == 23
    finally:
        hist.close()
