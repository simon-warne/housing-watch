"""When only one detail slot is available, all sources prefer a flat above ground."""

from dataclasses import replace

import pytest

from housing_watch import run
from housing_watch.bf import LIST_URL as BF_LIST
from housing_watch.bf import parse_bf_list
from housing_watch.config import load_config
from housing_watch.fv import LIST_URL as FV_LIST
from housing_watch.fv import parse_fv_list
from housing_watch.history import open_db
from housing_watch.sssb import parse_list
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
    hist = open_db(":memory:")
    try:
        assert pick(hist, flats, load_config("config.yaml"), T0) == [flats[2]]
    finally:
        hist.close()
