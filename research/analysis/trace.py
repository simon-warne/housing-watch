"""Privacy audit: which source rows lie behind every published figure (off by default).

While `recording()` is on, `tag` gives every row of a protected source a hidden `_rid`
(source, index), copies like `{**s, …}` keep it, and the builders `mark` each output row with
the rows its figures come from (hidden `_set`: column group → source → row indices; the group
None stands for all of the row's figure columns not named by another group). The table writers
pick their columns by name, so the hidden keys never reach a file, and with recording off no
key is added at all: the report's bytes are the same either way (tests/test_privacy_audit.py).
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, MutableMapping
from contextlib import contextmanager
from contextvars import ContextVar

RID = "_rid"
RIDS = "_rids"  # a derived row that stands for several source rows (a relisting pair)
SET = "_set"

_ON: ContextVar[bool] = ContextVar("privacy_trace", default=False)

Sets = dict[str, frozenset[int]]


@contextmanager
def recording() -> Iterator[None]:
    token = _ON.set(True)
    try:
        yield
    finally:
        _ON.reset(token)


def on() -> bool:
    return _ON.get()


def tag[T: MutableMapping](rows: list[T], source: str) -> list[T]:
    """Number a protected source's rows in load order (a no-op while recording is off)."""
    if on():
        for i, r in enumerate(rows):
            r[RID] = (source, i)
    return rows


def _rids(row: object) -> list[tuple[str, int]]:
    if not isinstance(row, Mapping):
        return []
    out = list(row.get(RIDS, ()))
    if RID in row:
        out.append(row[RID])
    return out


def ids(rows: Iterable) -> Sets:
    """The tagged rows among `rows`, by source."""
    out: dict[str, set[int]] = defaultdict(set)
    for r in rows:
        for source, i in _rids(r):
            out[source].add(i)
    return {s: frozenset(v) for s, v in sorted(out.items())}


def mark[T: MutableMapping](out_row: T, rows: Iterable, cols: tuple[str, ...] | None = None) -> T:
    """Record that `out_row`'s figures (or only `cols`) come from `rows`."""
    if on() and (found := ids(rows)):
        out_row[SET] = {**out_row.get(SET, {}), cols: found}
    return out_row


def carry[T: MutableMapping](new: T, *sources: Mapping) -> T:
    """Let a derived row (`{"y": …}`) stand for the tagged rows it was made from."""
    if on():
        rids = [rid for s in sources for rid in _rids(s)]
        if rids:
            new[RIDS] = rids
    return new


def copy_marks[T: MutableMapping](src: Mapping, new: T) -> T:
    """Move the marks of an output row onto a rebuilt copy of it."""
    if on() and SET in src:
        new[SET] = src[SET]
    return new


def rid_of(row: Mapping) -> tuple[str, int] | None:
    """The one source row a row stands for, if it is traced and stands for exactly one."""
    rids = _rids(row)
    return rids[0] if len(rids) == 1 else None


def sets(row: Mapping) -> dict[tuple[str, ...] | None, Sets]:
    return row.get(SET, {})
