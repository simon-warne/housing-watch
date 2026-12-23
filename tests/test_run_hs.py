"""M6: Heimstaden in the scheduled run (digest only, own 6 h guard). Offline: the saved page."""

import gzip
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from housing_watch import run as runmod
from housing_watch.heimstaden import LIST_URL, allowed
from housing_watch.run import run
from tests.test_run import ENV, Clock, FakeSSSB, Phone, state_rows
from tests.test_run_bf import FakeBF
from tests.test_run_fv import FakeFV
from tests.test_run_sbs import FakeSBS

FIX = Path(__file__).parent / "fixtures" / "heimstaden"
STHLM = ZoneInfo("Europe/Stockholm")
T0 = datetime(2026, 11, 26, 19, 37, tzinfo=UTC)
SIX_H = timedelta(hours=6)
PAGE = gzip.decompress((FIX / "2026-11-26-sok-lagenhet.html.gz").read_bytes()).decode()


class FakeHS:
    def __init__(self):
        self.page = PAGE
        self.calls: list[str] = []
        self.fail: Exception | None = None

    def __call__(self, url: str) -> str:
        self.calls.append(url)
        if self.fail:
            raise self.fail
        return self.page


@pytest.fixture
def sssb():
    return FakeSSSB()


@pytest.fixture
def hs():
    return FakeHS()


def go(tmp_path, sssb, hs, now, *, env=ENV, bf=None, fv=None, sbs=None):
    phone = Phone()
    init = not (tmp_path / "state.db.enc").exists()
    rc = run(
        tmp_path,
        env,
        get=sssb,
        bf_get=bf,
        fv_get=fv,
        sbs_get=sbs,
        hs_get=hs,
        send=phone,
        sleep=Clock(),
        now=now,
        init=init,
    )
    return rc, phone


def count(tmp_path, sql):
    conn = sqlite3.connect(tmp_path / "history.sqlite")
    try:
        return conn.execute(sql).fetchone()[0]
    finally:
        conn.close()


def test_first_run_reads_the_page_once_and_alerts_nothing(tmp_path, sssb, hs, capsys):
    rc, phone = go(tmp_path, sssb, hs, T0)
    assert rc == 0
    assert hs.calls == [LIST_URL] and allowed(LIST_URL)
    assert capsys.readouterr().out.strip() == "ok: 24 listings · hs ok: 20"
    assert len(phone.got) == 8  # SSSB's own alerts only: Heimstaden is digest only
    assert count(tmp_path, "SELECT COUNT(*) FROM hs_observations") == 20


def test_six_hour_guard(tmp_path, sssb, hs, capsys):
    go(tmp_path, sssb, hs, T0)
    capsys.readouterr()
    hs.calls.clear()
    go(tmp_path, sssb, hs, T0 + timedelta(minutes=30))
    assert hs.calls == []
    assert capsys.readouterr().out.strip() == "ok: 24 listings · hs skipped: recent fetch"
    go(tmp_path, sssb, hs, T0 + SIX_H - timedelta(minutes=10))
    assert hs.calls == []
    capsys.readouterr()
    go(tmp_path, sssb, hs, T0 + SIX_H)
    assert hs.calls == [LIST_URL]
    assert capsys.readouterr().out.strip().endswith("hs ok: 20")


def test_hs_failure_does_not_stop_the_others(tmp_path, sssb, hs, capsys):
    hs.fail = OSError("down")
    rc, phone = go(tmp_path, sssb, hs, T0, sbs=FakeSBS())
    assert rc == 0 and len(phone.got) == 8  # digest only: green (Simon, 2026-11-28)
    assert capsys.readouterr().out.strip() == ("ok: 24 listings · sbs ok: 16 · hs failed: OSError")
    # Retried next run; the heartbeat comes after three failures.
    for i in (1, 2):
        _, phone = go(tmp_path, sssb, hs, T0 + timedelta(minutes=30 * i))
    assert [a.title.split(" failed")[0] for a in phone.got if a.kind == "heartbeat"] == ["HS: 3"]
    assert state_rows(tmp_path, "SELECT value FROM meta WHERE key = 'fail_count'") == []


def test_other_failures_do_not_stop_hs(tmp_path, sssb, hs, capsys):
    sssb.fail = OSError("down")
    bf, fv, sbs = FakeBF(), FakeFV(), FakeSBS()
    bf.fail = fv.fail = sbs.fail = OSError("down")
    rc, _ = go(tmp_path, sssb, hs, T0, bf=bf, fv=fv, sbs=sbs)
    assert rc == 1
    assert capsys.readouterr().out.strip() == (
        "failed: OSError · bf failed: OSError · fv failed: OSError · sbs failed: OSError"
        " · hs ok: 20"
    )
    assert count(tmp_path, "SELECT COUNT(*) FROM hs_observations") == 20


def test_a_bad_page_records_nothing(tmp_path, sssb, hs, capsys):
    hs.page = PAGE.replace('"total_nr_of_objects":423', '"total_nr_of_objects":424')
    assert hs.page != PAGE
    rc, _ = go(tmp_path, sssb, hs, T0)
    assert rc == 0
    assert (
        capsys.readouterr().out.strip()
        == "ok: 24 listings · hs failed: ParseError(total_nr_of_objects)"
    )
    assert count(tmp_path, "SELECT COUNT(*) FROM hs_observations") == 0


def test_digest_has_this_runs_hs(tmp_path, sssb, hs, built):
    sunday = datetime(2026, 11, 29, 18, 7, tzinfo=STHLM)
    _, phone = go(tmp_path, sssb, hs, sunday)
    assert [a.kind for a in phone.got].count("digest") == 1
    [d] = built
    assert " · HS 20 seen, 1 within rent" in d.title and "Heimstaden: 20 seen" in d.body


def test_without_hs_get_hs_is_left_out(tmp_path, sssb, capsys):
    rc = run(tmp_path, ENV, get=sssb, send=Phone(), sleep=Clock(), now=T0, init=True)
    assert rc == 0 and capsys.readouterr().out.strip() == "ok: 24 listings"


def test_hs_requests_do_not_depend_on_queue_days(tmp_path):
    def trace(path, env):
        hs, calls = FakeHS(), []
        for t in (T0, T0 + timedelta(minutes=30), T0 + SIX_H):
            hs.calls.clear()
            go(path, FakeSSSB(), hs, t, env=env)
            calls.append(list(hs.calls))
        conn = sqlite3.connect(path / "history.sqlite")
        rows = conn.execute("SELECT * FROM hs_observations ORDER BY id").fetchall()
        conn.close()
        return calls, rows

    a = trace(tmp_path / "a", {**ENV, "QUEUE_DAYS": "5@2026-11-01"})
    b = trace(tmp_path / "b", {**ENV, "QUEUE_DAYS": "900@2026-11-01"})
    assert a == b


def test_main_wires_the_hs_fetcher(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setenv("NTFY_TOPIC", "made-up-topic")
    monkeypatch.setattr(runmod, "run", lambda *a, **k: seen.update(k) or 0)
    assert runmod.main(["--data", str(tmp_path)]) == 0
    assert seen["hs_get"] is runmod.hs_get


def test_shrinking_hs_history_aborts(tmp_path, sssb, hs, monkeypatch):
    go(tmp_path, sssb, hs, T0)
    real = runmod.hs_record

    def shrink(hist, *a, **k):
        out = real(hist, *a, **k)
        hist.execute("DELETE FROM hs_observations WHERE id = 1")
        hist.commit()
        return out

    monkeypatch.setattr(runmod, "hs_record", shrink)
    (tmp_path / "ready").unlink()
    with pytest.raises(RuntimeError, match="shrank"):
        go(tmp_path, sssb, hs, T0 + SIX_H)
    assert not (tmp_path / "ready").exists()


def test_a_failed_fetch_is_retried_next_run_but_not_sooner(tmp_path, sssb, hs):
    hs.fail = OSError("down")
    go(tmp_path, sssb, hs, T0)
    hs.calls.clear()
    go(tmp_path, sssb, hs, T0 + timedelta(minutes=10))  # the 25-min guard still holds
    assert hs.calls == []
    hs.fail = None
    go(tmp_path, sssb, hs, T0 + timedelta(minutes=30))
    assert hs.calls == [LIST_URL]
    hs.calls.clear()
    for m in (60, 90, 300):
        go(tmp_path, sssb, hs, T0 + timedelta(minutes=m))
    assert hs.calls == []
    go(tmp_path, sssb, hs, T0 + timedelta(minutes=30) + SIX_H)
    assert hs.calls == [LIST_URL]


def test_a_source_that_keeps_failing_backs_off_to_its_interval(tmp_path, sssb, hs):
    # 7–10 Dec 2026: a broken page was fetched every 30 min. After the 3rd failure in a row
    # (the heartbeat) it waits the normal interval (Simon, 2026-12-10).
    hs.fail = OSError("down")
    beats = []
    times = [T0 + timedelta(minutes=30 * i) for i in range(16)]  # 7.5 h of runs
    for t in times:
        _, phone = go(tmp_path, sssb, hs, t)
        beats += [a.title for a in phone.got if a.kind == "heartbeat"]
    assert len(hs.calls) == 4  # T0, +30, +60, then +60 + 6 h
    assert beats == ["HS: 3 failed runs since 20:37"]
    hs.fail = None
    hs.calls.clear()
    go(tmp_path, sssb, hs, times[-1] + SIX_H)
    assert hs.calls == [LIST_URL]
    hs.calls.clear()
    go(tmp_path, sssb, hs, times[-1] + SIX_H + timedelta(minutes=30))  # back to ok_guard
    assert hs.calls == []


def test_a_config_error_backs_off_too(tmp_path, sssb, hs, monkeypatch):
    # Review 2026-12-10: a district the page can't scope raises ConfigError every run.
    monkeypatch.setattr(runmod, "load_config", _district(runmod.load_config, "Stor-Göteborg"))
    hs.page = gzip.decompress((FIX / "2026-12-10-sok-lagenhet.html.gz").read_bytes()).decode()
    notes = []
    for i in range(8):
        _, phone = go(tmp_path, sssb, hs, T0 + timedelta(minutes=30 * i))
        notes.extend(a for a in phone.got if a.kind == "setup")
    (note,) = notes
    assert "config.yaml" in note.body and "GitHub secret" not in note.body
    assert len(hs.calls) == 3


def _district(load, name):
    import dataclasses

    def wrapped(*a, **k):
        cfg = load(*a, **k)
        return dataclasses.replace(
            cfg, heimstaden=dataclasses.replace(cfg.heimstaden, district=name)
        )

    return wrapped


def test_a_success_resets_the_back_off(tmp_path, sssb, hs):
    hs.fail = OSError("down")
    go(tmp_path, sssb, hs, T0)
    go(tmp_path, sssb, hs, T0 + timedelta(minutes=30))
    hs.fail = None
    go(tmp_path, sssb, hs, T0 + timedelta(minutes=60))
    hs.fail = OSError("down")
    hs.calls.clear()
    for m in (60, 90, 120):  # minutes after the success: the 6 h guard holds
        go(tmp_path, sssb, hs, T0 + timedelta(minutes=60 + m))
    assert hs.calls == []
    for h in (6, 6.5, 7):  # failures again: 1st and 2nd are retried, the count started over
        go(tmp_path, sssb, hs, T0 + timedelta(minutes=60) + timedelta(hours=h))
    assert len(hs.calls) == 3


def test_new_page_runs_green(tmp_path, sssb, hs, capsys):
    hs.page = gzip.decompress((FIX / "2026-12-10-sok-lagenhet.html.gz").read_bytes()).decode()
    rc, _ = go(tmp_path, sssb, hs, T0)
    assert rc == 0
    assert capsys.readouterr().out.strip() == "ok: 24 listings · hs ok: 22"


def test_a_listing_gone_from_the_page_is_closed(tmp_path, sssb, hs):
    go(tmp_path, sssb, hs, T0)
    hs.page = PAGE.replace('"district_name":"Stor-Stockholm"', '"district_name":"Stor-Malmö"', 1)
    assert hs.page != PAGE
    go(tmp_path, sssb, hs, T0 + SIX_H)
    assert count(tmp_path, "SELECT COUNT(*) FROM hs_listings WHERE removed_at IS NULL") == 19
