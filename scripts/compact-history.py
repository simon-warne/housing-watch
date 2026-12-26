"""One-off: compact the SSSB rows from 26 November-5 December 2026 that differ only by link.

Until 5 December every new `refid` in SSSB's `detaljUrl` added a row per room and run (see
docs/plans/history-compaction.md). This applies `history.record`'s present rule to those rows:
the first row of a state stays, with the state's newest link. No network, never edits IN, and
writes OUT only if every check passes.

    uv run python scripts/compact-history.py IN OUT
"""

import argparse
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

from housing_watch.history import SCHEMA_VERSION, STATE_COLS

FIRST_DAY, LAST_DAY = "2026-11-26", "2026-12-05"  # UTC days, as `seen_at` is stored


def _open(path: Path, mode: str) -> sqlite3.Connection:
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode={mode}", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _plan(conn: sqlite3.Connection) -> tuple[list[sqlite3.Row], dict[int, str]]:
    """Rows to drop, and the newest link for each kept row that had some dropped."""
    starts = {tuple(r) for r in conn.execute("SELECT listing_id, first_seen FROM sssb_periods")}
    drop: list[sqlite3.Row] = []
    links: dict[int, str] = {}
    kept: sqlite3.Row | None = None
    for r in conn.execute("SELECT * FROM observations ORDER BY listing_id, id"):
        if (
            kept is not None
            and kept["listing_id"] == r["listing_id"]
            and all(kept[c] == r[c] for c in STATE_COLS)
            and (r["listing_id"], r["seen_at"]) not in starts
        ):
            drop.append(r)
            links[kept["id"]] = r["detail_url"]
        else:
            kept = r
    return drop, links


def _dump(conn: sqlite3.Connection, table: str) -> list[tuple]:
    return sorted((tuple(r) for r in conn.execute(f'SELECT * FROM "{table}"')), key=repr)


def _check(old: sqlite3.Connection, new: sqlite3.Connection, dropped: set[int], links) -> None:
    def fail(why: str):
        raise ValueError(f"check failed: {why}")

    schema = "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
    if [tuple(r) for r in old.execute(schema)] != [tuple(r) for r in new.execute(schema)]:
        fail("schema")
    if new.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
        fail("schema version")
    if [r[0] for r in new.execute("PRAGMA integrity_check")] != ["ok"]:
        fail("integrity")
    if new.execute("PRAGMA foreign_key_check").fetchall():
        fail("foreign keys")
    for (table,) in old.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
        if table != "observations" and _dump(old, table) != _dump(new, table):
            fail(f"table {table}")
    want = [
        {**dict(r), "detail_url": links.get(r["id"], r["detail_url"])}
        for r in old.execute("SELECT * FROM observations ORDER BY id")
        if r["id"] not in dropped
    ]
    if want != [dict(r) for r in new.execute("SELECT * FROM observations ORDER BY id")]:
        fail("kept rows")
    if _plan(new)[0]:
        fail("a second pass still finds rows")


def compact(src: str | Path, out: str | Path) -> dict[str, int]:
    """Write the compacted copy of `src` to the new file `out`; returns the row counts."""
    src, out = Path(src), Path(out)
    if out.exists():
        raise FileExistsError(out)
    old = _open(src, "ro")
    try:
        version = old.execute("PRAGMA user_version").fetchone()[0]
        if version != SCHEMA_VERSION:
            raise ValueError(f"expected schema v{SCHEMA_VERSION}, got v{version}")
        drop, links = _plan(old)
        days = sorted({r["seen_at"][:10] for r in drop})
        if days and not (FIRST_DAY <= days[0] and days[-1] <= LAST_DAY):
            raise ValueError(f"duplicate rows outside {FIRST_DAY}..{LAST_DAY}: {days}")
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            work = Path(tmp) / "work.sqlite"
            shutil.copyfile(src, work)
            new = _open(work, "rw")
            try:
                with new:
                    new.executemany(
                        "DELETE FROM observations WHERE id = ?", [(r["id"],) for r in drop]
                    )
                    new.executemany(
                        "UPDATE observations SET detail_url = ? WHERE id = ?",
                        [(url, id_) for id_, url in links.items()],
                    )
                new.execute("VACUUM")
                _check(old, new, {r["id"] for r in drop}, links)
                after = new.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
            finally:
                new.close()
            os.link(work, out)  # unlike a rename, fails if `out` has appeared meanwhile
        return {"before": after + len(drop), "after": after, "dropped": len(drop)}
    finally:
        old.close()


def main() -> int:
    ap = argparse.ArgumentParser(prog="compact-history", description=__doc__.split("\n")[0])
    ap.add_argument("src", type=Path, metavar="IN")
    ap.add_argument("out", type=Path, metavar="OUT")
    args = ap.parse_args()
    stats = compact(args.src, args.out)
    print(
        f"rows {stats['before']} -> {stats['after']} ({stats['dropped']} dropped) · "
        f"bytes {args.src.stat().st_size} -> {args.out.stat().st_size}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
