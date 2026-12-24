"""M9: Akademisk kvart in the scheduled run. Offline: the saved sitemap and redacted ad pages."""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from housing_watch import run as runmod
from housing_watch.ak import AD_PREFIX, SITEMAP_URL, AkRef, allowed, parse_sitemap
from housing_watch.alerts import ak_fact_key
from housing_watch.history import ak_record, open_db
from housing_watch.run import PAUSE_S, pick_ak
from tests.test_ak import PAGES, ROOM, SITEMAP, SSSB_FLAT
from tests.test_alerts_ak import CFG, make_ad
from tests.test_run import Clock, FakeSSSB, Phone, go, state_rows

T0 = datetime(2026, 12, 20, 12, 7, tzinfo=UTC)
FIX = Path(__file__).parent / "fixtures" / "ak"
REFS = sorted(parse_sitemap(SITEMAP), key=lambda r: (-r.lastmod.timestamp(), r.id))
# The SSSB flat with its move-in moved into the window: the one ad that fits.
FITS_IN = "2027-05-03T15:18:04+02:00"
FITS_OUT = "2027-09-01T00:00:00+02:00"


class FakeAK:
    """The sitemap, the five fixture pages, and any other ad as a copy of the room page
    (digest only) under its own id."""

    def __init__(self):
        self.sitemap = SITEMAP
        self.pages = {i: (FIX / n).read_text("utf-8") for i, n in PAGES.items()}
        self.pages[SSSB_FLAT] = (
            self.pages[SSSB_FLAT]
            .replace("2027-02-01T15:18:04+01:00", FITS_IN)
            .replace("2027-05-01T00:00:00+02:00", FITS_OUT)
        )
        self.calls: list[str] = []
        self.fail: dict[str, Exception] = {}

    def __call__(self, url: str) -> str:
        assert allowed(url), url
        self.calls.append(url)
        if url in self.fail:
            raise self.fail[url]
        if url == SITEMAP_URL:
            return self.sitemap
        ad = url.removeprefix(AD_PREFIX)
        return self.pages.get(ad) or self.pages[ROOM].replace(ROOM, ad)

    def ads(self) -> list[str]:
        return [u.removeprefix(AD_PREFIX) for u in self.calls if u != SITEMAP_URL]


@pytest.fixture
def ak():
    return FakeAK()


def run_ak(tmp_path, ak, now, **kw):
    return go(tmp_path, FakeSSSB(), now, ak_get=ak, **kw)


def ak_alerts(phone):
    return [a for a in phone.got if (a.listing_id or "").startswith("ak:")]


def test_first_run_reads_the_sitemap_then_the_ten_newest_ads(tmp_path, ak, capsys):
    rc, phone, sleep = run_ak(tmp_path, ak, T0)
    assert rc == 0
    assert ak.calls[0] == SITEMAP_URL
    assert ak.ads() == [r.id for r in REFS[:10]]
    assert capsys.readouterr().out.strip() == "ok: 24 listings · ak ok: 60"
    assert [a.title for a in ak_alerts(phone)] == [
        "AK · New: Stockholm, 5,300 kr, 18 m²"  # the SSSB flat, moved into the window
    ]
    assert SSSB_FLAT in ak.ads()


def test_pause_before_every_ad_page(tmp_path, ak):
    log: list = []

    def get(url):
        log.append(url)
        return ak(url)

    run_ak(tmp_path, get, T0, sleep=log.append)
    part = log[log.index(SITEMAP_URL) :]
    assert part[1] == PAUSE_S
    assert part[1::2] == [PAUSE_S] * 10 and part[2::2] == [AD_PREFIX + r.id for r in REFS[:10]]


def test_every_ad_is_read_within_six_runs_then_only_the_sitemap(tmp_path, ak):
    for n in range(6):
        run_ak(tmp_path, ak, T0 + n * timedelta(minutes=30))
    assert sorted(ak.ads()) == sorted(r.id for r in REFS)
    assert len(ak.ads()) == 60  # each once
    ak.calls.clear()
    run_ak(tmp_path, ak, T0 + 6 * timedelta(minutes=30))
    assert ak.calls == [SITEMAP_URL]


def _republish(ak, ad_id: str, when: str = "2026-12-20T13:00:00.000Z") -> None:
    old = next(r for r in REFS if r.id == ad_id).lastmod
    ak.sitemap = SITEMAP.replace(old.isoformat().replace("+00:00", "Z").replace("000Z", "Z"), when)
    assert ak.sitemap != SITEMAP


def test_a_republished_ad_is_read_again_but_pings_only_if_a_fact_changed(tmp_path, ak):
    """Simon, 2026-12-20: a new lastmod alone stays quiet; a new rent pings "Changed"."""
    for n in range(6):
        run_ak(tmp_path, ak, T0 + n * timedelta(minutes=30))
    _republish(ak, SSSB_FLAT)
    ak.calls.clear()
    _, phone, _ = run_ak(tmp_path, ak, T0 + 6 * timedelta(minutes=30))
    assert ak.ads() == [SSSB_FLAT]
    assert ak_alerts(phone) == []
    _republish(ak, SSSB_FLAT, "2026-12-20T16:00:00.000Z")
    ak.pages[SSSB_FLAT] = (
        ak.pages[SSSB_FLAT]
        .replace('\\"rent\\":5300', '\\"rent\\":5100')
        .replace("5300 kr/mån", "5100 kr/mån")
    )
    ak.calls.clear()
    _, phone, _ = run_ak(tmp_path, ak, T0 + 7 * timedelta(minutes=30))
    assert ak.ads() == [SSSB_FLAT]
    assert [a.title for a in ak_alerts(phone)] == ["AK · Changed: Stockholm, 5,100 kr, 18 m²"]


def test_an_unchanged_ad_never_pings_twice(tmp_path, ak):
    sent = []
    for n in range(7):
        _, phone, _ = run_ak(tmp_path, ak, T0 + n * timedelta(minutes=30))
        sent += ak_alerts(phone)
    assert len(sent) == 1


def test_a_failed_send_is_retried_by_reading_the_ad_again(tmp_path, ak, capsys):
    class AkDown(Phone):
        def __call__(self, alert):
            if (alert.listing_id or "").startswith("ak:"):
                raise OSError("ntfy down")
            super().__call__(alert)

    rc, _, _ = run_ak(tmp_path, ak, T0, phone=AkDown())
    assert rc == 1
    assert capsys.readouterr().out.strip().endswith("send failed")
    ak.calls.clear()
    rc, phone, _ = run_ak(tmp_path, ak, T0 + timedelta(minutes=30))
    assert rc == 0
    assert ak.ads()[0] == SSSB_FLAT  # the pending alert's ad first
    assert len(ak.ads()) == 10
    assert len(ak_alerts(phone)) == 1


def test_the_street_reaches_only_the_private_state(tmp_path, ak):
    _, phone, _ = run_ak(tmp_path, ak, T0)
    assert "Testgatan 1" in ak_alerts(phone)[0].body
    assert b"testgatan" not in (tmp_path / "history.sqlite").read_bytes().lower()
    assert b"Testgatan" not in (tmp_path / "state.db.enc").read_bytes()  # encrypted
    msgs = state_rows(tmp_path, "SELECT message FROM alerts WHERE listing_id LIKE 'ak:%'")
    assert len(msgs) == 1


@pytest.mark.parametrize(
    "error, label",
    [(OSError("down"), "OSError"), (TimeoutError(), "TimeoutError")],
)
def test_a_sitemap_failure_fails_only_ak(tmp_path, ak, capsys, error, label):
    ak.fail[SITEMAP_URL] = error
    rc, phone, _ = run_ak(tmp_path, ak, T0)
    assert rc == 1  # AK alerts, so it fails the run like SSSB, BF and FV
    assert capsys.readouterr().out.strip() == f"ok: 24 listings · ak failed: {label}"
    assert ak_alerts(phone) == []
    assert ak.ads() == []


def test_an_empty_sitemap_is_a_failed_run(tmp_path, ak, capsys):
    ak.sitemap = (
        '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"></urlset>'
    )
    rc, _, _ = run_ak(tmp_path, ak, T0)
    assert rc == 1
    assert capsys.readouterr().out.strip() == "ok: 24 listings · ak failed: EmptyRun"


def test_three_failed_runs_send_the_ak_heartbeat(tmp_path, ak):
    ak.fail[SITEMAP_URL] = OSError("down")
    beats = []
    for n in range(3):
        _, phone, _ = run_ak(tmp_path, ak, T0 + n * timedelta(minutes=30))
        beats += [a for a in phone.got if a.kind == "heartbeat"]
    assert [a.title.split(":")[0] for a in beats] == ["AK"]


def test_one_bad_ad_page_does_not_block_the_others(tmp_path, ak, capsys):
    bad = REFS[0].id
    ak.pages[bad] = "<html>layout changed</html>"
    rc, phone, _ = run_ak(tmp_path, ak, T0)
    assert rc == 1
    assert capsys.readouterr().out.strip() == "ok: 24 listings · ak failed: ParseError(ad)"
    assert len(ak_alerts(phone)) == 1  # the fitting ad still alerts
    import sqlite3

    conn = sqlite3.connect(tmp_path / "history.sqlite")
    assert conn.execute("SELECT COUNT(*) FROM ak_observations").fetchone()[0] == 9
    conn.close()


def test_guard_within_25_minutes(tmp_path, ak, capsys):
    run_ak(tmp_path, ak, T0)
    capsys.readouterr()
    ak.calls.clear()
    run_ak(tmp_path, ak, T0 + timedelta(minutes=10))
    assert ak.calls == []
    assert capsys.readouterr().out.strip().endswith("ak skipped: recent fetch")


def test_detail_cap_comes_from_config(tmp_path, ak, monkeypatch):
    cfg = runmod.load_config(runmod.CONFIG)
    assert cfg.ak.detail_cap == 10


def test_main_wires_the_ak_fetcher(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setenv("NTFY_TOPIC", "made-up-topic")
    monkeypatch.setattr(runmod, "run", lambda *a, **k: seen.update(k) or 0)
    assert runmod.main(["--data", str(tmp_path)]) == 0
    assert seen["ak_get"] is runmod.ak_get


def test_the_public_log_line_has_no_ad_facts(tmp_path, ak, capsys):
    run_ak(tmp_path, ak, T0)
    out = capsys.readouterr().out
    for s in ("Stockholm", "5300", "5,300", SSSB_FLAT, "Testgatan"):
        assert s not in out
    assert json.dumps(out)  # one plain line
    _ = Clock  # same fakes as the other run tests


# --- review fixes (20 Dec) ---
def test_a_bad_ad_page_is_skipped_for_a_day_or_until_it_changes(tmp_path, ak, capsys):
    """Review: AK ads live for months; one page that never parses kept every run red."""
    bad = REFS[0].id
    ak.pages[bad] = "<html>layout changed</html>"
    rc, _, _ = run_ak(tmp_path, ak, T0)
    assert rc == 1
    ak.calls.clear()
    rc, _, _ = run_ak(tmp_path, ak, T0 + timedelta(minutes=30))
    assert rc == 0 and bad not in ak.ads()
    capsys.readouterr()
    ak.calls.clear()
    rc, _, _ = run_ak(tmp_path, ak, T0 + timedelta(hours=24, minutes=30))  # a day later: again
    assert rc == 1 and ak.ads()[0] == bad
    ak.calls.clear()
    old = REFS[0].lastmod.isoformat().replace("+00:00", "Z").replace("000Z", "Z")
    ak.sitemap = SITEMAP.replace(old, "2026-12-22T09:00:00.000Z")
    assert ak.sitemap != SITEMAP
    run_ak(tmp_path, ak, T0 + timedelta(hours=25, minutes=30))  # changed: read again at once
    assert ak.ads()[0] == bad


@pytest.mark.parametrize(
    "error",
    [
        __import__("http.client").client.IncompleteRead(b"x"),
        UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad"),
        LookupError("unknown charset"),
    ],
    ids=["incomplete-read", "decode", "charset"],
)
def test_any_fetch_error_on_one_ad_keeps_the_others(tmp_path, ak, error):
    ak.fail[AD_PREFIX + REFS[4].id] = error  # not the fitting ad (REFS[3])
    rc, phone, _ = run_ak(tmp_path, ak, T0)
    assert rc == 1
    assert len(ak_alerts(phone)) == 1
    import sqlite3

    conn = sqlite3.connect(tmp_path / "history.sqlite")
    assert conn.execute("SELECT COUNT(*) FROM ak_observations").fetchone()[0] == 9
    assert conn.execute("SELECT COUNT(*) FROM ak_listings").fetchone()[0] == 60
    conn.close()


def test_an_ad_already_in_history_that_now_fits_is_read_once_more(tmp_path):
    """New criteria reach ads that are already online (Simon, 2026-12-25)."""
    ad = make_ad(housing="room", move_in=date(2027, 2, 1))
    ref = AkRef(ad.id, ad.url, ad.lastmod)
    conn = open_db(tmp_path / "h.sqlite")
    ak_record(conn, [ref], [ad], T0)
    assert pick_ak(conn, [ref], CFG, frozenset(), 10) == [ref]
    sent = frozenset({(f"ak:{ad.id}", ak_fact_key(ad))})
    assert pick_ak(conn, [ref], CFG, sent, 10) == []
    conn.close()


def test_a_newly_fitting_ad_with_a_broken_page_waits_too(tmp_path):
    """Review 2026-12-25: it was read again, and failed the run, every 30 minutes."""
    ad = make_ad(move_in=date(2027, 2, 1))
    ref = AkRef(ad.id, ad.url, ad.lastmod)
    conn = open_db(tmp_path / "h.sqlite")
    ak_record(conn, [ref], [ad], T0)
    assert pick_ak(conn, [ref], CFG, frozenset(), 10, {ad.id: ad.lastmod.isoformat()}) == []
    assert pick_ak(conn, [ref], CFG, frozenset(), 10, {ad.id: T0.isoformat()}) == [ref]
    conn.close()
