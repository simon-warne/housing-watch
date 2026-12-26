"""M9: Akademisk kvart in the public history.sqlite: facts only, never the street or a name."""

import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from housing_watch.ak import parse_ad, parse_sitemap
from housing_watch.history import (
    SCHEMA_VERSION,
    ak_active,
    ak_lastmods,
    ak_record,
    ak_seen_since,
    open_db,
)
from tests.test_ak import PAGES, SITEMAP
from tests.test_alerts_ak import _ref, make_ad

NOW = datetime(2026, 12, 20, 12, 7, tzinfo=UTC)
FIX = Path(__file__).parent / "fixtures" / "ak"


@pytest.fixture
def hist(tmp_path):
    conn = open_db(tmp_path / "history.sqlite")
    yield conn
    conn.close()


def rows(conn, sql):
    return conn.execute(sql).fetchall()


def test_sitemap_ads_are_listed_and_fetched_ads_observed(hist):
    refs = parse_sitemap(SITEMAP)
    ads = [
        parse_ad((FIX / name).read_text("utf-8"), _find(refs, i), NOW) for i, name in PAGES.items()
    ]
    ak_record(hist, refs, ads, NOW)
    assert rows(hist, "SELECT COUNT(*) FROM ak_listings WHERE removed_at IS NULL")[0][0] == 60
    assert rows(hist, "SELECT COUNT(*) FROM ak_observations")[0][0] == 5
    lm = ak_lastmods(hist)
    assert set(lm) == set(PAGES) and all(lm[a.id] == a.lastmod.isoformat() for a in ads)
    got = {a.id: a for a in ak_active(hist)}
    assert set(got) == set(PAGES)
    assert all(a.street == "" for a in got.values())  # the street is never stored
    first = next(a for a in ads if a.housing == "rental-part")
    push_only = {k: getattr(first, k) for k in ("street", "toilet", "kitchen")}
    assert replace(got[first.id], **push_only) == first


def _find(refs, i):
    return next(r for r in refs if r.id == i)


def test_no_street_name_or_contact_reaches_history(hist, tmp_path):
    refs = parse_sitemap(SITEMAP)
    ads = [
        parse_ad((FIX / name).read_text("utf-8"), _find(refs, i), NOW) for i, name in PAGES.items()
    ]
    ak_record(hist, refs, ads, NOW)
    hist.commit()
    blob = (tmp_path / "history.sqlite").read_bytes().decode("utf-8", "replace").casefold()
    for s in ("testgatan", "test testsson", "test@example.com", "0700000000", "beskrivning"):
        assert s not in blob
    cols = {r[1] for r in rows(hist, "PRAGMA table_info(ak_observations)")}
    assert cols == {
        "id",
        "listing_id",
        "seen_at",
        "lastmod",
        "town",
        "area",
        "housing",
        "contract",
        "rooms",
        "size_m2",
        "rent",
        "move_in",
        "move_out",
        "union_required",
        "status",
    }


def test_a_row_only_on_change(hist):
    ad = make_ad()
    ak_record(hist, [_ref(ad)], [ad], NOW)
    later = NOW + timedelta(minutes=30)
    ak_record(hist, [_ref(ad)], [replace(ad, seen_at=later)], later)
    assert rows(hist, "SELECT COUNT(*) FROM ak_observations")[0][0] == 1
    changed = replace(
        ad,
        seen_at=later + timedelta(minutes=30),
        rent=5000,
        lastmod=ad.lastmod + timedelta(hours=1),
    )
    ak_record(hist, [_ref(changed)], [changed], changed.seen_at)
    assert rows(hist, "SELECT COUNT(*) FROM ak_observations")[0][0] == 2
    assert ak_lastmods(hist)[ad.id] == changed.lastmod.isoformat()


def test_an_ad_gone_from_the_sitemap_is_removed_and_can_come_back(hist):
    a, b = make_ad("a1"), make_ad("a2")
    ak_record(hist, [_ref(a), _ref(b)], [a, b], NOW)
    t1 = NOW + timedelta(minutes=30)
    ak_record(hist, [_ref(a)], [], t1)
    assert [x.id for x in ak_active(hist)] == [a.id]
    t2 = t1 + timedelta(minutes=30)
    ak_record(hist, [_ref(a), _ref(b)], [], t2)
    assert {x.id for x in ak_active(hist)} == {a.id, b.id}
    row = rows(hist, f"SELECT first_seen, removed_at FROM ak_listings WHERE id = '{b.id}'")[0]
    assert row[0] == t2.isoformat() and row[1] is None


def test_seen_since_has_first_seen_and_removal(hist):
    a, b = make_ad("a1"), make_ad("a2")
    ak_record(hist, [_ref(a), _ref(b)], [a, b], NOW)
    t1 = NOW + timedelta(hours=1)
    ak_record(hist, [_ref(a)], [], t1)
    got = {x.id: (f, r) for x, f, r in ak_seen_since(hist, NOW - timedelta(days=1))}
    assert got == {a.id: (NOW, None), b.id: (NOW, t1)}


def test_a_past_week_shows_ads_as_read_by_its_end(hist):
    a, b = make_ad("a1"), make_ad("a2")
    ak_record(hist, [_ref(a), _ref(b)], [a], NOW)
    end, later = NOW + timedelta(days=1), NOW + timedelta(days=2)
    changed = [replace(x, seen_at=later, rent=1) for x in (a, b)]
    ak_record(hist, [_ref(a), _ref(b)], changed, later)
    since = NOW - timedelta(days=1)
    # b was listed that week, but its page was first read after it: nothing known to show
    assert [(x.id, x.rent) for x, _, _ in ak_seen_since(hist, since, end)] == [(a.id, a.rent)]
    assert {x.rent for x, _, _ in ak_seen_since(hist, since)} == {1}


def test_listed_but_not_yet_fetched_is_not_in_the_digest_rows(hist):
    a, b = make_ad("a1"), make_ad("a2")
    ak_record(hist, [_ref(a), _ref(b)], [a], NOW)
    assert [x.id for x, _, _ in ak_seen_since(hist, NOW - timedelta(days=1))] == [a.id]


@pytest.mark.parametrize(
    "case",
    ["empty sitemap", "ad not in sitemap", "duplicate ref", "naive time", "seen_at differs"],
)
def test_bad_input_raises(hist, case):
    a = make_ad()
    refs, ads, now = [_ref(a)], [a], NOW
    if case == "empty sitemap":
        refs = []
    elif case == "ad not in sitemap":
        refs = [_ref(make_ad("a2"))]
    elif case == "duplicate ref":
        refs = [_ref(a), _ref(a)]
    elif case == "naive time":
        now = NOW.replace(tzinfo=None)
    else:
        ads = [replace(a, seen_at=NOW + timedelta(seconds=1))]
    with pytest.raises(ValueError):
        ak_record(hist, refs, ads, now)


def test_v6_db_gains_the_ak_tables_and_keeps_its_rows(tmp_path):
    p = tmp_path / "old.sqlite"
    conn = sqlite3.connect(p)
    from housing_watch.history import MIGRATIONS

    conn.executescript("BEGIN;" + "".join(MIGRATIONS[:6]) + "PRAGMA user_version = 6; COMMIT;")
    conn.execute("INSERT INTO listings (id, first_seen) VALUES ('x', '2026-12-01T00:00:00+00:00')")
    conn.commit()
    conn.close()
    new = open_db(p)
    assert new.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    assert new.execute("SELECT COUNT(*) FROM listings").fetchone()[0] == 1
    assert new.execute("SELECT COUNT(*) FROM ak_listings").fetchone()[0] == 0
    new.close()
