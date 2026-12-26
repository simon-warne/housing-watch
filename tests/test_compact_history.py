"""One-off SSSB history compaction (docs/plans/history-compaction.md): made-up rows only."""

import runpy
import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from housing_watch.history import active, open_db, record
from housing_watch.sssb import Contract, load_jsonp, parse_list
from tests.test_run import T0, FakeSSSB, go

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures"
START = datetime(2026, 11, 27, 10, 7, tzinfo=UTC)
COLS = (
    "listing_id seen_at area area_code address type size_m2 rent floor flags_json move_in "
    "published top_days applicants detail_url deadline contract"
).split()


@pytest.fixture(scope="module")
def compact():
    return runpy.run_path(str(ROOT / "scripts/compact-history.py"))["compact"]


def when(n: int) -> str:
    return (START + timedelta(minutes=30 * n)).isoformat()


def add(conn, n, *, id_="A", url=None, **changes):
    """One row for run `n`, as written before 5 December: a new link every run."""
    row = {
        "listing_id": id_,
        "seen_at": when(n),
        "area": "Provet",
        "area_code": "P",
        "address": "Provvägen 1 / 1203",
        "type": "Rum i korridor",
        "size_m2": 18.0,
        "rent": 5000,
        "floor": 2,
        "flags_json": "[]",
        "move_in": "2027-01-01",
        "published": "2026-11-27",
        "top_days": 100,
        "applicants": 3,
        "detail_url": url or f"http://x/?refid={id_}{n}",
        "deadline": None,
        "contract": None,
        **changes,
    }
    marks = ", ".join("?" for _ in COLS)
    conn.execute(
        f"INSERT INTO observations ({', '.join(COLS)}) VALUES ({marks})", [row[c] for c in COLS]
    )


def period(conn, id_, first, removed=None):
    conn.execute(
        "INSERT INTO listings VALUES (?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET removed_at = excluded.removed_at",
        (id_, first, removed),
    )
    conn.execute("INSERT INTO sssb_periods VALUES (?, ?, ?)", (id_, first, removed))


@pytest.fixture
def src(tmp_path):
    path = tmp_path / "in.sqlite"
    conn = open_db(path)
    period(conn, "A", when(0))
    conn.commit()
    yield path, conn
    conn.close()


def rows(path, cols="*", table="observations"):
    conn = sqlite3.connect(path)
    try:
        return conn.execute(f"SELECT {cols} FROM {table} ORDER BY 1, 2").fetchall()
    finally:
        conn.close()


def test_link_only_rows_collapse_into_the_first_with_the_newest_link(compact, src, tmp_path):
    path, conn = src
    for n in range(5):
        add(conn, n)
    conn.commit()
    stats = compact(path, tmp_path / "out.sqlite")
    assert (stats["before"], stats["after"], stats["dropped"]) == (5, 1, 4)
    got = rows(tmp_path / "out.sqlite", "id, seen_at, detail_url")
    assert got == [(1, when(0), "http://x/?refid=A4")]


def test_every_real_change_stays_also_back_to_an_earlier_state(compact, src, tmp_path):
    path, conn = src
    for n, top in enumerate((100, 100, 120, 120, 100, 100)):
        add(conn, n, top_days=top)
    conn.commit()
    compact(path, tmp_path / "out.sqlite")
    got = rows(tmp_path / "out.sqlite", "id, seen_at, top_days, detail_url")
    assert got == [
        (1, when(0), 100, "http://x/?refid=A1"),
        (3, when(2), 120, "http://x/?refid=A3"),
        (5, when(4), 100, "http://x/?refid=A5"),
    ]


@pytest.mark.parametrize(
    "change",
    [
        {"deadline": "2026-12-01T15:00:00+00:00"},
        {"contract": str(Contract.UNKNOWN.value)},
        {"applicants": 4},
        {"published": "2026-11-28"},
        {"rent": 5001},
    ],
)
def test_a_changed_fact_is_never_dropped(compact, src, tmp_path, change):
    path, conn = src
    add(conn, 0)
    add(conn, 1, **change)
    conn.commit()
    assert compact(path, tmp_path / "out.sqlite")["dropped"] == 0


def test_a_relisting_with_the_same_facts_keeps_its_own_row(compact, src, tmp_path):
    path, conn = src
    conn.execute("UPDATE sssb_periods SET removed_at = ?", (when(2),))
    period(conn, "A", when(4))
    for n in (0, 1, 4, 5):
        add(conn, n)
    conn.commit()
    compact(path, tmp_path / "out.sqlite")
    assert rows(tmp_path / "out.sqlite", "id, seen_at") == [(1, when(0)), (3, when(4))]


def test_rooms_are_compared_with_themselves_only(compact, src, tmp_path):
    path, conn = src
    period(conn, "B", when(0))
    for n in range(3):
        add(conn, n)
        add(conn, n, id_="B")
    conn.commit()
    compact(path, tmp_path / "out.sqlite")
    got = rows(tmp_path / "out.sqlite", "listing_id, detail_url")
    assert got == [("A", "http://x/?refid=A2"), ("B", "http://x/?refid=B2")]


def test_other_tables_and_the_input_file_are_untouched(compact, src, tmp_path):
    path, conn = src
    for n in range(3):
        add(conn, n)
    conn.execute("INSERT INTO hs_listings VALUES ('H', ?, NULL)", (when(0),))
    hs = "INSERT INTO hs_observations VALUES (?, 'H', ?, 'L', 'G 1', '1', 5000, 20, NULL, 0, '[]')"
    conn.executemany(hs, [(7, when(0)), (9, when(1))])  # the same facts twice: not SSSB's
    conn.commit()
    before = path.read_bytes()
    out = tmp_path / "out.sqlite"
    compact(path, out)
    assert path.read_bytes() == before
    for t in ("listings", "sssb_periods", "hs_listings", "hs_observations"):
        assert rows(out, table=t) == rows(path, table=t)
    assert rows(out, "type, name, sql", "sqlite_master") == rows(
        path, "type, name, sql", "sqlite_master"
    )


@pytest.mark.parametrize("day", ["2026-11-25", "2026-12-06"])
def test_a_duplicate_outside_the_known_days_stops_it(compact, src, tmp_path, day):
    path, conn = src
    add(conn, 0, seen_at="2026-11-25T01:00:00+00:00")
    add(conn, 1, seen_at=f"{day}T10:07:00+00:00")
    conn.commit()
    with pytest.raises(ValueError, match="outside"):
        compact(path, tmp_path / "out.sqlite")
    assert [p.name for p in tmp_path.iterdir()] == ["in.sqlite"]


def test_it_never_overwrites_a_file(compact, src, tmp_path):
    path, conn = src
    add(conn, 0)
    conn.commit()
    with pytest.raises(FileExistsError):
        compact(path, path)
    assert len(rows(path)) == 1


def test_a_second_pass_finds_nothing(compact, src, tmp_path):
    path, conn = src
    for n in range(4):
        add(conn, n)
    conn.commit()
    compact(path, tmp_path / "one.sqlite")
    assert compact(tmp_path / "one.sqlite", tmp_path / "two.sqlite")["dropped"] == 0


def test_the_readers_see_the_same_rooms_and_a_later_record_continues(compact, tmp_path):
    rooms = parse_list(load_jsonp((FIX / "2026-11-26-list.jsonp").read_text("utf-8")), T0)
    path, out = tmp_path / "in.sqlite", tmp_path / "out.sqlite"
    conn = open_db(path)
    record(conn, rooms, {}, T0)
    pad(conn, 3)
    before = active(conn)
    conn.close()
    assert compact(path, out)["dropped"] == 3 * len(rooms)
    new = open_db(out)
    # `seen_at` is again when the state was first seen, as for every row since 5 December.
    assert active(new) == [(replace(x, seen_at=T0), dl) for x, dl in before]
    ch = record(new, [replace(x, seen_at=T0 + timedelta(hours=3)) for x in rooms], {},
                T0 + timedelta(hours=3))  # fmt: skip
    assert ch.unchanged == len(rooms) and not ch.new and not ch.changed
    new.close()


def pad(conn, times: int) -> None:
    """Repeat every room's latest row `times` times with a new link, as the old code did."""
    cols = ", ".join(COLS[2:-3])
    for n in range(1, times + 1):
        conn.execute(
            f"INSERT INTO observations (listing_id, seen_at, {cols}, detail_url, deadline, "
            f"contract) SELECT listing_id, ?, {cols}, detail_url || ?, deadline, contract "
            "FROM observations WHERE id IN (SELECT MAX(id) FROM observations GROUP BY listing_id)",
            ((T0 + timedelta(minutes=30 * n)).isoformat(), f"{n}"),
        )
    conn.commit()


def test_the_next_watch_run_passes_the_shrink_guard(compact, tmp_path):
    sssb = FakeSSSB()
    sssb.new_refids = True
    rc, _, _ = go(tmp_path, sssb, T0)
    assert rc == 0
    live, out = tmp_path / "history.sqlite", tmp_path / "out.sqlite"
    n = len(rows(live))
    conn = open_db(live)
    pad(conn, 3)
    conn.close()
    assert len(rows(live)) == 4 * n
    compact(live, out)
    out.replace(live)
    rc, phone, _ = go(tmp_path, sssb, T0 + timedelta(hours=3))
    assert rc == 0 and phone.got == []
    assert len(rows(live)) == n
