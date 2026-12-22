"""M8 history dashboard: a public page with no private data, built from made-up history."""

import base64
import csv
import hashlib
import inspect
import json
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

from housing_watch import history
from research.analysis import agg, dashboard, dashboard_tables, load
from tests.test_analysis_load import OBS_COLS, stats_listing

ROOT = Path(__file__).parent.parent
TABLES = ROOT / "docs/reports/history-analysis/tables"
BUILT = datetime(2027, 1, 18, 6, 13, tzinfo=UTC)
WF_PATH = ROOT / ".github/workflows/dashboard.yml"

CORRIDOR = "Rum i korridor"
STUDIO = "1 rum & pentry"
SECRET_ENV = {  # sentinels: none of these may ever reach the page
    "QUEUE_DAYS": "86420",
    "QUEUE_DAYS_UNTIL": "2031-01-07",
    "NTFY_TOPIC": "sentinel-topic-q7x",
    "BOOKED_IDS": "9999-8888-777",
    "BF_QUEUE_SINCE": "2019-03-14",
    "FV_POINTS_AT": "4321@2026-12-01",
}


def _obs(conn, id_, seen, type_, published, days, n, area="Testberget", rent=4100):
    row = [
        id_, seen, area, "Test", "Provvägen 1", type_, 18.0, rent, 2, "[]", "2027-01-01",
        published, days, n, "https://example.invalid/x", None,
    ]  # fmt: skip
    conn.execute(
        f"INSERT INTO observations ({', '.join(OBS_COLS)}) "
        f"VALUES ({', '.join('?' for _ in OBS_COLS)})",
        row,
    )


def _period(conn, id_, first, removed):
    conn.execute("INSERT INTO listings VALUES (?, ?, ?)", (id_, first, removed))
    conn.execute("INSERT INTO sssb_periods VALUES (?, ?, ?)", (id_, first, removed))


def make_history(path: Path, area: str = "Testberget") -> Path:
    """December 2026: five corridor rooms, one relisted corridor room (two periods) and two
    studios (too few to show). Also one corridor room closed in November 2026 (the collector's
    months, so left out), one in January 2027, and one still open."""
    conn = history.open_db(path)
    with conn:
        for i, days in enumerate((100, 110, 120, 130, 140)):
            id_ = f"1000-0000-{i:03d}"
            rent = 4000 + 100 * i
            _period(conn, id_, "2026-12-01T10:07:00+00:00", "2026-12-04T09:07:00+00:00")
            _obs(conn, id_, "2026-12-01T10:07:00+00:00", CORRIDOR, "2026-12-01", None, 0, area,
                 rent)  # fmt: skip
            _obs(conn, id_, "2026-12-04T08:37:00+00:00", CORRIDOR, "2026-12-01", days, 5, area,
                 rent)  # fmt: skip
        # relisted: a new publication date inside one presence period starts a new period
        _period(conn, "2000-0000-001", "2026-12-01T10:07:00+00:00", "2026-12-12T09:07:00+00:00")
        _obs(conn, "2000-0000-001", "2026-12-03T08:37:00+00:00", CORRIDOR, "2026-12-01", 200, 4,
             area, 4500)  # fmt: skip
        _obs(conn, "2000-0000-001", "2026-12-11T08:37:00+00:00", CORRIDOR, "2026-12-08", 210, 3,
             area, 4500)  # fmt: skip
        _period(conn, "2100-0000-001", "2026-11-26T10:07:00+00:00", "2026-11-28T09:07:00+00:00")
        _obs(conn, "2100-0000-001", "2026-11-27T08:37:00+00:00", CORRIDOR, "2026-11-26", 50, 2,
             area)  # fmt: skip
        _period(conn, "2200-0000-001", "2027-01-05T10:07:00+00:00", "2027-01-08T09:07:00+00:00")
        _obs(conn, "2200-0000-001", "2027-01-07T08:37:00+00:00", CORRIDOR, "2027-01-05", 300, 9,
             area)  # fmt: skip
        _period(conn, "3000-0000-001", "2027-01-15T10:07:00+00:00", None)  # still open
        _obs(conn, "3000-0000-001", "2027-01-15T10:07:00+00:00", CORRIDOR, "2027-01-15", 999, 2,
             area)  # fmt: skip
        # A distinct sentinel avoids matching Jerum’s published 2012 percentile (888.2).
        for id_, days in (("4000-0000-001", 777), ("4000-0000-002", 88881)):
            _period(conn, id_, "2026-12-01T10:07:00+00:00", "2026-12-04T09:07:00+00:00")
            _obs(conn, id_, "2026-12-04T08:37:00+00:00", STUDIO, "2026-12-01", days, 6, area)
    conn.close()
    return path


def write_csv(path: Path, header: str, rows: list[str]) -> None:
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")


def make_tables(d: Path) -> Path:
    d.mkdir()
    write_csv(
        d / "dashboard_sssb_ranges.csv",
        "from,to,area,type,n,median,p25,p75,rent",
        [
            "2026-06,2026-06,Provhöjden,Rum i korridor,6,150,80,300,4050",
            "2026-06,2026-11,Provhöjden,Rum i korridor,40,171,91,352,4100",
            "2026-06,2026-11,Provhöjden,1 rum & pentry,12,721,455,1029,",
            "2026-06,2026-11,Läckby,Rum i korridor,3,4444,4141,4545,4646",  # must not leak
            "2026-11,2026-11,Provhöjden,Rum i korridor,7,177,170,252,4100",
        ],
    )
    write_csv(
        d / "sssb_level_month_type.csv",
        "source,measure,month,type,n,median,p25,p75,ci_low,ci_high",
        [
            "sssb-stats,leader_before,2026-06,Rum i korridor,50,150,80,300,140,160",
            "sssb-stats,leader_before,2026-12,Rum i korridor,20,6205,6120,6400,6180,6230",
            "sssb-stats,status_after,2026-06,Rum i korridor,50,6150,6080,6300,6140,6160",
            "own,leader_before,2026-11,Rum i korridor,9,6201,6186,6318,6150,6250",
        ],
    )
    write_csv(
        d / "dashboard_bf_ranges.csv",
        "from,to,type,kommun,rooms,n,median,p25,p75,rent",
        [
            "2025,2026,Hyresrätt,Sundbyberg,1,305,2.8,1.1,5.0,",
            "2025,2026,Studentlägenhet,Stockholm,1,4642,4.2,1.9,6.5,5210",
            "2025,2026,Hyresrätt,Provkommun,2,9,7.77,7.1,7.9,7979",  # under 10: must not leak
            "2026,2026,Studentlägenhet,Stockholm,1,400,4.0,1.8,6.0,5100",
        ],
    )
    write_csv(
        d / "dashboard_fv_years.csv",
        "year,area,rooms,contracts,avg_points",
        ["2024,Provby,1,10,3000", "2025,Lillby,5,1,9191", "2025,Provby,1,30,2000"],
    )
    return d


@pytest.fixture
def world(tmp_path):
    return make_history(tmp_path / "history.sqlite"), make_tables(tmp_path / "tables")


def _page(world, **kw) -> str:
    db, tables = world
    return dashboard.build(db, tables, BUILT, **kw)


def _embedded(page: str) -> dict:
    m = re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S)
    assert m, "the page embeds its data as JSON"
    return json.loads(m.group(1))


def _cell(cells, key, area, type_):
    return next(c for c in cells[key] if (c["area"], c["type"]) == (area, type_))


# 1. Cells for any month range: the report's definition, one period per source


def test_range_cells_cover_every_range_with_small_cells_hidden():
    rows = [
        {"month": m, "area": "A", "type": CORRIDOR, "final_days": d, "rent": r}
        for m, d, r in [("2027-01", 10, 4000), ("2027-01", 20, 4100), ("2027-01", 30, 4200),
                        ("2027-02", 40, None), ("2027-02", 50, 4400), ("2027-03", 60, 4500)]
    ]  # fmt: skip
    cells = dashboard.range_cells(rows, ["2027-01", "2027-02", "2027-03"])
    keys = sorted({(c["from"], c["to"]) for c in cells})
    months = ["2027-01", "2027-02", "2027-03"]
    assert keys == [(a, b) for a in months for b in months if a <= b]
    whole = next(c for c in cells if (c["from"], c["to"]) == ("2027-01", "2027-03"))
    assert (whole["n"], whole["median"], whole["p25"], whole["p75"]) == (6, 35, 22.5, 47.5)
    assert whole["rent"] is None  # one home has no rent: the median would mislead
    rows[3]["rent"] = 4300
    whole = next(c for c in dashboard.range_cells(rows, months) if c["from"] < c["to"] == months[2]
                 and c["from"] == months[0])  # fmt: skip
    assert whole["rent"] == 4250  # every rent known
    one = next(c for c in cells if (c["from"], c["to"]) == ("2027-03", "2027-03"))
    assert one == {"from": "2027-03", "to": "2027-03", "area": "A", "type": CORRIDOR, "n": 1,
                   "median": None, "p25": None, "p75": None, "rent": None,
                   "p10": None, "p90": None}  # fmt: skip


def test_own_cells_start_in_december_2026_and_match_the_reports_definition(world):
    db, tables = world
    sssb = dashboard.data(db, tables, BUILT)["sssb"]
    own = [m["month"] for m in sssb["months"] if m["source"] == "own"]
    assert own == ["2026-12", "2027-01"]  # November 2026 is the collector's
    dec = _cell(sssb["cells"], "2026-12..2026-12", "Testberget", CORRIDOR)
    # 100…140 plus both periods of the relisted room (200, 210); the open one (999) is out
    assert (dec["n"], dec["median"], dec["p25"], dec["p75"]) == (7, 130, 115, 170)
    assert dec["rent"] == 4300
    both = _cell(sssb["cells"], "2026-12..2027-01", "Testberget", CORRIDOR)
    assert both["n"] == 8 and both["median"] == 135
    assert all(c["n"] != 1 or c["median"] is None for c in sssb["cells"]["2027-01..2027-01"])


def test_collector_cells_come_from_the_committed_ranges(world):
    db, tables = world
    sssb = dashboard.data(db, tables, BUILT)["sssb"]
    months = sssb["months"]
    assert [m["month"] for m in months if m["source"] == "collector"] == [
        "2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11",
    ]  # fmt: skip
    cell = _cell(sssb["cells"], "2026-06..2026-11", "Provhöjden", CORRIDOR)
    assert (cell["n"], cell["p25"], cell["median"], cell["p75"], cell["rent"]) == (
        40, 91, 171, 352, 4100,
    )  # fmt: skip
    assert _cell(sssb["cells"], "2026-06..2026-11", "Provhöjden", STUDIO)["rent"] is None


def test_by_month_rows_take_each_month_from_its_own_source(world):
    db, tables = world
    rows = dashboard.data(db, tables, BUILT)["sssb"]["by_month"]
    corridor = {r["month"]: r for r in rows if r["type"] == CORRIDOR}
    assert corridor["2026-06"]["median"] == 150  # collector, leader before the deadline
    assert corridor["2026-12"]["n"] == 7 and corridor["2026-12"]["median"] == 130  # our watch
    assert "2026-11" not in corridor  # our own November closure is the collector's month


def test_default_range_is_the_collectors_until_our_watch_has_six_months(world):
    db, tables = world
    assert dashboard.data(db, tables, BUILT)["sssb"]["default"] == {
        "from": "2026-06", "to": "2026-11",
    }  # fmt: skip
    months = [f"2027-{m:02d}" for m in range(1, 9)]
    assert dashboard.default_range(["2026-06", "2026-11"], months) == {
        "from": "2027-03", "to": "2027-08",
    }  # fmt: skip


def test_types_in_a_fixed_order_corridor_first(world):
    db, tables = world
    types = dashboard.data(db, tables, BUILT)["sssb"]["types"]
    assert types[:2] == [CORRIDOR, STUDIO]


def test_bf_cells_by_month_range_and_fv_points_by_year(world):
    db, tables = world
    d = dashboard.data(db, tables, BUILT)
    bf = d["bf"]
    assert bf["years"] == ["2025", "2026"]
    assert bf["default"] == {"from": "2025", "to": "2026"}
    assert bf["cols"] == [
        "type",
        "kommun",
        "rooms",
        "n",
        "median",
        "p25",
        "p75",
        "rent",
        "p10",
        "p90",
    ]
    assert bf["cells"]["2025..2026"] == [
        ["Hyresrätt", "Sundbyberg", "1", 305, 2.8, 1.1, 5, None, None, None],
        ["Studentlägenhet", "Stockholm", "1", 4642, 4.2, 1.9, 6.5, 5210, None, None],
    ]  # Provkommun (n 9) is left out
    assert bf["cells"]["2026..2026"][0][3] == 400
    fv = d["fv"]
    assert fv["years"] == [2024, 2025] and fv["default"] == {"from": 2025, "to": 2025}
    assert fv["rows"] == [[2024, "Provby", "1", 10, 3000], [2025, "Lillby", "5", 1, 9191],
                          [2025, "Provby", "1", 30, 2000]]  # fmt: skip


def test_own_range_is_the_observed_span(world):
    db, tables = world
    assert dashboard.data(db, tables, BUILT)["sssb"]["own_range"] == {
        "from": "2026-11-27",
        "to": "2027-01-15",
    }


def test_payload_lists_every_area_each_source_shows(world):
    """The data note names every area: all that a source publishes, none picked by us."""
    db, tables = world
    d = dashboard.data(db, tables, BUILT)
    # collector ranges (Läckby only as a count) and our own watch
    assert d["sssb"]["areas"] == ["Läckby", "Provhöjden", "Testberget"]
    assert d["bf"]["kommuner"] == ["Stockholm", "Sundbyberg"]  # Provkommun (n 9) never shown
    assert d["fv"]["areas"] == ["Lillby", "Provby"]


def test_type_pickers_are_checklists(world):
    page = _page(world)
    for id_ in ("sssb-type", "bf-type", "bf-rooms", "fv-rooms"):
        assert f'<details class="pick" id="{id_}">' in page, id_
        assert f'<select id="{id_}"' not in page, id_


def test_page_says_which_areas_and_why_the_spans_start_where_they_do(world):
    text = re.sub(r"\s+", " ", _page(world))
    assert "No area is picked by us" in text
    assert "Older figures stay out of your comparison" in text  # SSSB from June 2026
    assert "doubled 2010–2017" in text  # BF from 2017
    assert "all it publishes" in text  # Förvaltaren 2018–2025
    assert "§4.2" in text  # the long SSSB trend lives in the report


def test_an_empty_history_still_builds(tmp_path):
    db = history.open_db(tmp_path / "empty.sqlite")
    db.close()
    d = dashboard.data(tmp_path / "empty.sqlite", make_tables(tmp_path / "t"), BUILT)
    assert d["sssb"]["own_range"] is None
    assert [m["source"] for m in d["sssb"]["months"]] == ["collector"] * 6


# 2. Small cells: only n


def test_small_cells_show_only_n(world):
    page = _page(world)
    d = _embedded(page)
    studio = _cell(d["sssb"]["cells"], "2026-12..2026-12", "Testberget", STUDIO)
    assert studio["n"] == 2 and studio["median"] is studio["p25"] is studio["p75"] is None
    leak = _cell(d["sssb"]["cells"], "2026-06..2026-11", "Läckby", CORRIDOR)
    assert leak["n"] == 3 and leak["median"] is leak["rent"] is None
    for value in ("777", "88881", "4444", "4141", "4545", "4646", "Provkommun", "7979"):
        assert value not in page


def test_real_tables_build_with_no_cell_under_five(tmp_path):
    d = dashboard.data(make_history(tmp_path / "h.sqlite"), TABLES, BUILT)
    cells = [c for cs in d["sssb"]["cells"].values() for c in cs]
    rows = [*cells, *d["sssb"]["by_month"]]
    assert cells and all(r["median"] is None for r in rows if r["n"] < agg.MIN_CELL)
    bf = [dict(zip(d["bf"]["cols"], c, strict=True)) for cs in d["bf"]["cells"].values()
          for c in cs]  # fmt: skip
    assert bf and all(c["n"] >= 10 for c in bf)
    assert d["sssb"]["types"][0] == CORRIDOR
    assert any(c["rent"] for c in bf) and any(c["rent"] for c in cells)
    assert d["fv"]["years"] == list(range(2018, 2026))
    keys = [tuple(r[:3]) for r in d["fv"]["rows"]]
    assert len(keys) == len(set(keys))  # 2025 was captured twice; counted once


# 3. The offline tables: the collector and BF's per-flat lettings, aggregates only


def _rows(spec):
    return [{"key": "A", "p": p, "v": v, "rent": 4000 + v} for p, v in spec]


def test_guard_hides_a_cell_one_listing_away_from_another_published_one():
    # p1 holds five values, p2 one: p1 alone vs p1..p2 would give away p2's value
    rows = _rows([("p1", v) for v in (1, 2, 3, 4, 5)] + [("p2", 100)])
    args = dict(periods=["p1", "p2"], period=lambda r: r["p"], keys=("key",), value="v", k=5)
    cells = {(c["from"], c["to"]): c for c in dashboard_tables.guarded_ranges(rows, **args)}
    assert cells[("p1", "p2")]["median"] == 3.5  # the biggest set goes first
    assert cells[("p1", "p1")]["median"] is None and cells[("p1", "p1")]["n"] == 5
    assert cells[("p2", "p2")]["median"] is None
    # with p1 already published elsewhere (a report table), the bigger set is the one held back
    published = [frozenset(("", i) for i in range(5))]  # p1's rows, by position (untraced)
    cells = {(c["from"], c["to"]): c for c in
             dashboard_tables.guarded_ranges(rows, published=published, **args)}  # fmt: skip
    assert cells[("p1", "p2")]["median"] is None
    assert cells[("p1", "p1")]["median"] == 3 and cells[("p1", "p1")]["rent"] == 4003


def test_guard_shows_rent_only_when_every_home_has_one():
    rows = _rows([("p1", v) for v in (1, 2, 3, 4, 5)])
    rows[0]["rent"] = None
    (cell,) = dashboard_tables.guarded_ranges(
        rows, periods=["p1"], period=lambda r: r["p"], keys=("key",), value="v", k=5
    )
    assert cell["median"] == 3 and cell["rent"] is None


def _close_pairs(path, keys, k, extra=()):
    """No two cells of one key with figures differ by 1..k-1 rows: the difference attack."""
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    n = {(tuple(r[x] for x in keys), r["from"], r["to"]): int(r["n"]) for r in rows}
    shown = [r for r in rows if r["median"]]
    bad = []
    for r in shown:
        key = tuple(r[x] for x in keys)
        others = [(o["from"], o["to"], int(o["n"])) for o in shown
                  if tuple(o[x] for x in keys) == key] + [(a, b, m) for kk, a, b, m in extra
                                                           if kk == key]  # fmt: skip
        for a, b, m in others:
            lo, hi = max(r["from"], a), min(r["to"], b)
            both = n.get((key, lo, hi), 0) if lo <= hi else 0
            d = int(r["n"]) + m - 2 * both
            if 0 < d < k:
                bad.append((key, r["from"], r["to"], a, b, d))
    return bad


def test_committed_tables_resist_the_difference_attack():
    assert not _close_pairs(TABLES / "dashboard_sssb_ranges.csv", ("area", "type"), 5)
    with open(TABLES / "bf_level_area.csv", encoding="utf-8") as f:
        level = [((r["type"], r["kommun"], r["rooms"]), "2025", "2026", int(r["n"]))
                 for r in csv.DictReader(f) if r["median"]]  # fmt: skip
    bf_keys = ("type", "kommun", "rooms")
    assert not _close_pairs(TABLES / "dashboard_bf_ranges.csv", bf_keys, 10, level)
    with open(TABLES / "dashboard_bf_ranges.csv", encoding="utf-8") as f:
        assert all(int(r["n"]) >= 10 for r in csv.DictReader(f) if r["median"])


def test_offline_tables_from_raw_sources(tmp_path):
    raw = tmp_path / "raw"
    stats = raw / "github" / "sssb-stats"
    for i, (deadline, days, rent) in enumerate(
        [("2026-06-10T10:00", 100, "4 000 kr"), ("2026-06-12T10:00", 110, "4 100 kr"),
         ("2026-07-01T10:00", 120, "4 200 kr"), ("2026-07-02T10:00", 130, "4 300 kr"),
         ("2026-11-30T10:00", 140, "4 400 kr")]
        + [(f"2026-12-0{d}T10:00", 900 + d, "9 999 kr") for d in range(1, 7)]
    ):  # fmt: skip
        stats_listing(
            stats, f"1111-2222-{i:03d}__2026-06-01", deadline=deadline, hyra=rent,
            slutresultat={"antal_sokande": 4, "kodagar": days, "ts": deadline + ":00+01:00"},
        )  # fmt: skip
    stats_listing(stats, "1111-2222-900__2026-06-01", deadline="2026-06-20T10:00")  # open
    bf = raw / "bf_perflat"
    bf.mkdir(parents=True)
    head = "let_year,queue_group,annons_id,lagenhet_id,kommun,stadsdel,adress,rooms,m2,floor,rent,type,queue_start,queue_years,let_date"  # noqa: E501
    spec = [(2026, "Mitt")] * 12 + [(2026, "Kant")] + [(2025, "Mitt")] * 10
    flats = [
        f"{y},g,{i},{i},Provstad,{sd},Gatan {i},1,30,2,{5000 + 10 * i},Studentlägenhet,"
        f"2020-01-01,{4 + i / 100},{y}-03-{1 + i % 28:02d}"
        for i, (y, sd) in enumerate(spec)
    ]
    write_csv(bf / "bf_perflat.csv", head, flats)
    fv = tmp_path / "fv.csv"
    write_csv(
        fv,
        "data_year,omrade,antal_rum,antal_kontrakt,snittpoang,source_file",
        ["2025,Provby,1,30,2000,a.html", "2025,Provby,1,30,2000,b.html", "2024,Provby,1,10,3000,c"],
    )
    out = tmp_path / "out"
    # what the privacy audit passes in: the report's kept BF cells (Mitt 2026: 12 lettings, all
    # 2025: 10, all of 2025–2026: 23), by position in the per-flat file (untraced here)
    ids = lambda rows: frozenset(("", i) for i in rows)  # noqa: E731
    published = [ids(range(12)), ids(range(13, 23)), ids(range(23))]
    stats_rows = load.sssb_stats(stats)
    flat_rows = load.bf_perflat(bf / "bf_perflat.csv")
    dashboard_tables.write(out / "dashboard_sssb_ranges.csv", dashboard_tables.RANGE_FIELDS,
                           dashboard_tables.sssb_ranges(stats_rows))  # fmt: skip
    dashboard_tables.write(out / "dashboard_bf_ranges.csv", dashboard_tables.BF_FIELDS,
                           dashboard_tables.bf_ranges(flat_rows, published))  # fmt: skip
    dashboard_tables.write(out / "dashboard_fv_years.csv", dashboard_tables.FV_FIELDS,
                           dashboard_tables.fv_years(fv))  # fmt: skip
    with open(out / "dashboard_sssb_ranges.csv", encoding="utf-8") as f:
        ranges = {(r["from"], r["to"]): r for r in csv.DictReader(f)}
    assert ("2026-06", "2026-12") not in ranges  # December belongs to our watch
    whole = ranges[("2026-06", "2026-11")]  # no report cell given here: nothing to guard against
    assert (whole["n"], whole["median"], whole["rent"]) == ("5", "120", "4200")
    assert ranges[("2026-06", "2026-07")]["median"] == ""  # four listings: only n
    months = dashboard_tables.COLLECTOR
    assert all(a in months and b in months and a <= b for a, b in ranges)
    with open(out / "dashboard_bf_ranges.csv", encoding="utf-8") as f:
        bf_cells = {(r["from"], r["to"]): r for r in csv.DictReader(f)}
    years = dashboard_tables.BF_YEARS
    assert set(bf_cells) == {(a, b) for a in years for b in years if a <= b and b >= "2025"}
    both = bf_cells[("2025", "2026")]
    assert (both["n"], both["median"], both["rent"]) == ("23", "4.11", "5110")
    assert bf_cells[("2017", "2025")]["median"] == "4.17"  # 2025 alone, ten lettings
    # 2026 alone is 13 lettings, one more than the report's Mitt-2026 cell (12): held back,
    # or comparing the two would give away the single Kant letting
    assert bf_cells[("2026", "2026")]["n"] == "13" and bf_cells[("2026", "2026")]["median"] == ""
    with open(out / "dashboard_fv_years.csv", encoding="utf-8") as f:
        assert [tuple(r.values()) for r in csv.DictReader(f)] == [
            ("2024", "Provby", "1", "10", "3000"), ("2025", "Provby", "1", "30", "2000"),
        ]  # fmt: skip
    text = (out / "dashboard_sssb_ranges.csv").read_text() + (
        out / "dashboard_bf_ranges.csv"
    ).read_text()
    assert "1111-2222" not in text and "Gatan" not in text and "2020-01-01" not in text
    assert "Mitt" not in text and "Kant" not in text  # no district


# 4. Privacy: nothing private can reach the page


def test_no_private_value_reaches_the_page(world, monkeypatch):
    for k, v in SECRET_ENV.items():
        monkeypatch.setenv(k, v)
    page = _page(world)
    for v in SECRET_ENV.values():
        assert v not in page


def test_builder_takes_no_private_input():
    assert list(inspect.signature(dashboard.build).parameters) == [
        "history", "tables", "built_at", "repo_url",
    ]  # fmt: skip
    for mod in (dashboard, dashboard_tables):
        src = inspect.getsource(mod)
        for banned in ("os.environ", "getenv", "keychain", "QUEUE_DAYS"):
            assert banned not in src


def test_page_stores_typed_values_only_in_the_browser(world):
    page = _page(world)
    assert "localStorage" in page
    for banned in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "EventSource",
                   "navigator.", "document.cookie", "<form", "<iframe", "innerHTML",
                   "outerHTML", "insertAdjacentHTML", "eval(", "new Function"):  # fmt: skip
        assert banned not in page, banned


# 5. No network: nothing loads from anywhere, and the browser enforces it


def test_page_loads_nothing_from_outside(world):
    page = _page(world, repo_url="https://github.com/example/housing-watch")
    assert not re.search(r"<(script|img|link|iframe|source|video|audio)\b[^>]*\bsrc=", page)
    assert "<link" not in page and "@import" not in page and "url(" not in page
    urls = re.findall(r"https?://[^\s\"'<>)]+", page)
    assert urls and all(u.startswith("https://github.com/example/housing-watch") for u in urls)


def test_without_a_repo_url_the_page_has_no_urls(world):
    assert not re.search(r"https?://", _page(world))


def test_content_security_policy_allows_only_the_pages_own_code(world):
    page = _page(world)
    m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', page)
    assert m, "the page carries a CSP"
    policy = dict(
        (d.split()[0], d.split()[1:]) for d in (x.strip() for x in m.group(1).split(";")) if d
    )
    assert policy["default-src"] == ["'none'"]
    for d in ("connect-src", "img-src", "form-action", "base-uri", "frame-src", "object-src"):
        assert policy[d] == ["'none'"], d

    def digest(text: str) -> str:
        return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() + "'"

    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    styles = re.findall(r"<style>(.*?)</style>", page, re.S)
    assert len(scripts) == 1 and len(styles) == 1
    assert policy["script-src"] == [digest(scripts[0])]
    assert policy["style-src"] == [digest(styles[0])]


def test_names_cannot_break_out_of_the_data_block(tmp_path):
    db = make_history(tmp_path / "h.sqlite", area="</script><b>x</b>")
    page = dashboard.build(db, make_tables(tmp_path / "t"), BUILT)
    assert "</script><b>" not in page
    cell = _cell(_embedded(page)["sssb"]["cells"], "2026-12..2026-12", "</script><b>x</b>",
                 CORRIDOR)  # fmt: skip
    assert cell["n"] == 7


# 6. Stable output, honest header


def test_same_input_same_bytes(world):
    assert _page(world) == _page(world)


def test_header_says_what_it_is(world):
    page = _page(world, repo_url="https://github.com/example/housing-watch")
    text = re.sub(r"\s+", " ", page)
    assert "2027-01-18" in text  # built date (Stockholm)
    assert "Unofficial" in text and "not affiliated with SSSB" in text
    assert "sssb-stats" in text and "Svadola" in text
    assert "Bostadsförmedlingen" in text and "Förvaltaren" in text
    assert "never sent" in text
    assert "docs/reports/history-analysis.md" in text


def test_cli_writes_the_page(world, tmp_path):
    db, tables = world
    out = tmp_path / "site" / "index.html"
    rc = dashboard.main(
        ["--history", str(db), "--tables", str(tables), "--out", str(out),
         "--built", BUILT.isoformat()]
    )  # fmt: skip
    assert rc == 0 and out.read_text(encoding="utf-8") == _page(world)


# 7. The page's own logic, run in node


NODE = shutil.which("node")


def _node(body: str) -> dict:
    script = f"const d = require({json.dumps(str(dashboard.JS))});\n{body}"
    out = subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_verdicts_in_node():
    got = _node("""
    const cell = {n: 40, p25: 91, median: 171, p75: 352};
    console.log(JSON.stringify({
      none: d.verdict(null, cell),
      small: d.verdict(500, {n: 3, p25: null, median: null, p75: null}),
      top: d.verdict(352, cell), half: d.verdict(171, cell),
      quarter: d.verdict(91, cell), low: d.verdict(90, cell),
      fvAbove: d.fvVerdict(2243, 2243), fvBelow: d.fvVerdict(2242, 2243),
      fvNone: d.fvVerdict(5000, null),
      years: Math.round(d.daysToYears(2542) * 100) / 100,
      noYears: d.daysToYears(null),
    }));
    """)
    assert got["none"] is None and got["small"] is None
    assert [got[k]["text"] for k in ("top", "half", "quarter", "low")] == [
        "won ≥ 3 in 4", "won ≥ 1 in 2", "won ≥ 1 in 4", "won < 1 in 4",
    ]  # fmt: skip
    assert [got[k]["level"] for k in ("top", "half", "quarter", "low")] == [3, 2, 1, 0]
    assert got["fvAbove"]["text"] == "at or above the average"
    assert got["fvBelow"]["text"] == "below the average"
    assert got["fvNone"] is None
    assert got["years"] == 6.96 and got["noYears"] is None  # 2,542 days / 365.2425, as BF counts


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_typed_numbers_are_parsed_strictly_in_node():
    cases = {
        "300": 300, " 3 000 ": 3000, "3 000": 3000, "3 000": 3000, "4500 kr": 4500,
        "4 500kr": 4500, "0": 0, "-50": None, "1e5": None, "0.5": None, "3,5": None,
        "abc": None, "<img src=x onerror=alert(1)>": None, "99999999": None, "": None,
        "   ": None, "１２３": None, "0x10": None, "Infinity": None, "NaN": None,
    }  # fmt: skip
    got = _node(f"""
    const cases = {json.dumps(list(cases))};
    console.log(JSON.stringify(cases.map((c) => d.parseWhole(c, 100000))));
    """)
    for (text, want), res in zip(cases.items(), got, strict=True):
        assert res["value"] == want, text
        assert (res["error"] is None) == (want is not None or not text.strip()), text
    big = _node("console.log(JSON.stringify(d.parseWhole('9'.repeat(100000), 100000)))")
    assert big["value"] is None and big["error"]
    odd = _node("console.log(JSON.stringify([d.parseWhole(null, 9), d.parseWhole(42, 99)]))")
    assert odd[0]["value"] is None and odd[1]["value"] is None


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_month_ranges_stay_inside_one_source_in_node():
    months = [{"month": m, "source": s} for m, s in [
        ("2026-10", "collector"), ("2026-11", "collector"), ("2026-12", "own"), ("2027-01", "own"),
    ]]  # fmt: skip
    got = _node(f"""
    const m = {json.dumps(months)};
    console.log(JSON.stringify([
      d.clampRange(m, "2026-10", "2027-01", "to"),
      d.clampRange(m, "2026-10", "2027-01", "from"),
      d.clampRange(m, "2026-11", "2026-10", "to"),
      d.clampRange(m, "2026-12", "2027-01", "to"),
      d.clampRange(m, "2031-01", "2027-01", "from"),
      d.clampRange(m, "<x>", null, "to"),
      d.clampRange(m, "2026-12", "2026-11", "to"),
      d.clampRange(m, "2027-01", "2026-10", "from"),
    ]));
    """)
    assert got[0] == {"from": "2026-12", "to": "2027-01", "snapped": True}
    assert got[1] == {"from": "2026-10", "to": "2026-11", "snapped": True}
    assert got[2] == {"from": "2026-10", "to": "2026-11", "snapped": False}  # swapped
    assert got[3] == {"from": "2026-12", "to": "2027-01", "snapped": False}
    assert got[4] is None and got[5] is None  # unknown months: the caller uses the default
    # the picked month stays even when the ends swap (red team, 17 Dec)
    assert got[6] == {"from": "2026-11", "to": "2026-11", "snapped": True}
    assert got[7] == {"from": "2026-12", "to": "2027-01", "snapped": True}


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_fv_points_over_years_weighted_by_contracts_in_node():
    rows = [[2024, "Provby", "1", 10, 3000], [2025, "Lillby", "5", 1, 9191],
            [2025, "Provby", "1", 30, 2000], [2023, "Provby", "1", 5, 1000],
            [2024, "Mittby", "2", 3, 4000], [2025, "Mittby", "2", 9, None]]  # fmt: skip
    got = _node(f"""
    const rows = {json.dumps(rows)};
    console.log(JSON.stringify([d.fvRange(rows, 2024, 2025), d.fvRange(rows, 2025, 2025),
                                d.fvRange(rows, 2025, 2024)]));
    """)
    both, last, swapped = got
    assert both == [{"area": "Lillby", "rooms": "5", "contracts": 1, "avg": None},
                    {"area": "Mittby", "rooms": "2", "contracts": 12, "avg": None},  # avg of 3
                    {"area": "Provby", "rooms": "1", "contracts": 40, "avg": 2250}]  # fmt: skip
    assert last[2] == {"area": "Provby", "rooms": "1", "contracts": 30, "avg": 2000}
    assert swapped == both


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_saved_type_picks_are_checked_in_node():
    allowed = [CORRIDOR, STUDIO, "1 rum & kök"]
    cases = [
        STUDIO,  # the old format: one value
        json.dumps(["1 rum & kök", CORRIDOR, "Okänd"]),  # unknown dropped, allowed order
        json.dumps([CORRIDOR, CORRIDOR]),
        "[]", None, json.dumps(["Okänd"]), '{"a": 1}', "[1, 2]", "x" * 5000, "[", "__proto__",
    ]  # fmt: skip
    got = _node(f"""
    const allowed = {json.dumps(allowed)};
    const cases = {json.dumps(cases)};
    console.log(JSON.stringify({{
      cases: cases.map((c) => d.parsePick(c, allowed, ["{CORRIDOR}"])),
      notString: d.parsePick(42, allowed, ["{CORRIDOR}"]),
      badFallback: d.parsePick(null, allowed, ["Okänd"]),
      nothing: d.parsePick(null, [], ["{CORRIDOR}"]),
    }}));
    """)
    assert got["cases"] == [
        [STUDIO], [CORRIDOR, "1 rum & kök"], [CORRIDOR],
        *[[CORRIDOR]] * 8,  # anything else: the fallback
    ]  # fmt: skip
    assert got["notString"] == [CORRIDOR]
    assert got["badFallback"] == [CORRIDOR]  # never empty while anything is allowed
    assert got["nothing"] == []


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_at_most_four_picked_and_never_none_in_node():
    """Uncluttered (Simon, 17 Dec): at most MAX_PICK ticks per picker, and never zero."""
    many = [f"T{i}" for i in range(10)]
    got = _node(f"""
    const many = {json.dumps(many)};
    console.log(JSON.stringify({{
      max: d.MAX_PICK,
      saved: d.parsePick(JSON.stringify(many), many, ["T0"]),
      add: d.nextPick(["T0"], "T3", true, many),
      addOrdered: d.nextPick(["T3"], "T0", true, many),
      full: d.nextPick(["T0", "T1", "T2", "T3"], "T4", true, many),
      remove: d.nextPick(["T0", "T1"], "T0", false, many),
      last: d.nextPick(["T0"], "T0", false, many),
      unknown: d.nextPick(["T0"], "Okänd", true, many),
    }}));
    """)
    assert got["max"] == 4
    assert got["saved"] == ["T0", "T1", "T2", "T3"]  # a longer saved pick is cut to four
    assert got["add"] == ["T0", "T3"] and got["addOrdered"] == ["T0", "T3"]
    assert got["full"] is None  # a fifth is refused
    assert got["remove"] == ["T1"]
    assert got["last"] is None  # the last one stays ticked
    assert got["unknown"] is None


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_picked_types_side_by_side_on_one_axis_in_node():
    rows = [
        {"group": STUDIO, "label": "Domus", "median": 300, "p75": 410, "n": 5},
        {"group": CORRIDOR, "label": "Pax", "median": 200, "p75": 250, "n": 5},
        {"group": CORRIDOR, "label": "Idun", "median": 100, "p75": 120, "n": 9},
        {"group": "Not picked", "label": "Strix", "median": 900, "p75": 9000, "n": 9},
    ]
    got = _node(f"""
    const rows = {json.dumps(rows)};
    const g = d.groupRows(rows, ["{CORRIDOR}", "{STUDIO}", "Empty"]);
    console.log(JSON.stringify({{
      groups: g.map((x) => [x.group, x.rows.map((r) => r.label)]),
      max: d.axisMax(g.flatMap((x) => x.rows)),
      noP75: d.axisMax([{{median: 7}}]),
      none: d.axisMax([]),
    }}));
    """)
    # the given type order; within a type by median; empty or unpicked groups left out
    assert got["groups"] == [[CORRIDOR, ["Idun", "Pax"]], [STUDIO, ["Domus"]]]
    assert got["max"] == 500  # one shared axis over every group (410 → 500)
    assert got["noP75"] == 8 and got["none"] == 1


# 8. The workflow


WF = yaml.safe_load(WF_PATH.read_text(encoding="utf-8")) if WF_PATH.exists() else None


def _wf():
    assert WF is not None, "dashboard.yml exists"
    return WF


def test_workflow_weekly_and_by_hand():
    on = _wf().get("on", _wf().get(True))
    assert on["schedule"] == [{"cron": "13 6 * * 1"}]
    assert "workflow_dispatch" in on
    assert on["push"]["branches"] == ["main"]


def test_workflow_uses_no_secrets_and_minimal_permissions():
    text = WF_PATH.read_text(encoding="utf-8")
    assert "secrets." not in text
    wf = _wf()
    assert wf["permissions"] == {"contents": "read"}
    assert wf["jobs"]["deploy"]["permissions"] == {"pages": "write", "id-token": "write"}
    assert "permissions" not in wf["jobs"]["build"]
    on = wf.get("on", wf.get(True))
    assert "pull_request" not in on and "pull_request_target" not in on  # forks can't deploy


def test_workflow_publishes_only_the_page():
    steps = _wf()["jobs"]["build"]["steps"]
    upload = next(s for s in steps if str(s.get("uses", "")).startswith("actions/upload-pages"))
    assert upload["with"]["path"] == "site"
    build = next(s for s in steps if "research.analysis.dashboard" in str(s.get("run", "")))
    assert "--out site/index.html" in build["run"]
    runs = " ".join(str(s.get("run", "")) for s in steps)
    assert "curl" not in runs and "wget" not in runs  # no requests to any landlord


def test_workflow_actions_run_on_node_24():
    uses = [s["uses"] for j in _wf()["jobs"].values() for s in j["steps"] if "uses" in s]
    assert set(uses) == {
        "actions/checkout@v7",
        "astral-sh/setup-uv@v10.4.0",
        "actions/upload-pages-artifact@v5",
        "actions/deploy-pages@v5",
    }


def test_watch_keep_alive_also_renews_the_dashboard_schedule():
    watch = yaml.safe_load((ROOT / ".github/workflows/watch.yml").read_text(encoding="utf-8"))
    step = next(
        s for s in watch["jobs"]["watch"]["steps"] if s.get("name") == "Keep the schedule alive"
    )
    assert "workflows/dashboard.yml/enable" in step["run"]


def test_whiskers_in_watch_ranges_and_months(world, monkeypatch):
    db, tables = world
    rows = [
        {"month": "2027-01", "area": "A", "type": CORRIDOR, "final_days": i, "rent": 4000}
        for i in range(100)
    ]
    monkeypatch.setattr(dashboard, "_own", lambda _: (rows, None))
    sssb = dashboard.data(db, tables, BUILT)["sssb"]
    area = sssb["cells"]["2027-01..2027-01"][0]
    month = next(r for r in sssb["by_month"] if r["month"] == "2027-01")
    for cell in (area, month):
        assert (cell["p10"], cell["p90"]) == (9.9, 89.1)


def test_published_whiskers_need_allowed_count_and_complete_cell():
    for n, median, low, high in [
        (29, 50, 10, 90),
        (101, 50, 10, 90),
        (100, None, 10, 90),
        (100, 50, None, 90),
        (100, 50, 10, None),
    ]:
        cell = dashboard._cell(n, median, 25, 75, low, high)
        assert cell["p10"] is cell["p90"] is None
    cell = dashboard._cell(30, 50, 25, 75, 10, 90)
    assert (cell["p10"], cell["p90"]) == (10, 90)


def test_audited_percentiles_reach_each_offline_chart(world):
    db, tables = world
    write_csv(
        tables / "dashboard_sssb_ranges.csv",
        "from,to,area,type,n,median,p25,p75,rent,p10,p90",
        ["2026-06,2026-06,A,T,100,50,25,75,,12,88"],
    )
    write_csv(
        tables / "sssb_level_month_type.csv",
        "source,measure,month,type,n,median,p25,p75,p10,p90",
        ["sssb-stats,leader_before,2026-06,T,100,50,25,75,11,89"],
    )
    write_csv(
        tables / "dashboard_bf_ranges.csv",
        "from,to,type,kommun,rooms,n,median,p25,p75,rent,p10,p90",
        ["2026,2026,T,K,1,100,5,3,7,,2,8"],
    )
    data = dashboard.data(db, tables, BUILT)
    sssb = data["sssb"]
    area = sssb["cells"]["2026-06..2026-06"][0]
    month = next(c for c in sssb["by_month"] if c["month"] == "2026-06")
    bf = data["bf"]
    cell = dict(zip(bf["cols"], bf["cells"]["2026..2026"][0], strict=True))
    assert [(c["p10"], c["p90"]) for c in (area, month, cell)] == [(12, 88), (11, 89), (2, 8)]


def test_older_leaders_cutoff_and_report_difference():
    may = dict(
        first_seen="2026-05-31",
        last_seen="2026-05-31",
        type=CORRIDOR,
        area="Test",
        last_top_days="0",
        objekt_nr="SECRET",
    )
    june = dict(may, first_seen="2026-06-01", last_seen="2026-06-01", last_top_days="999")
    spanning = dict(may, last_seen="2026-06-01", last_top_days="999")
    rows = [may] * 5 + [dict(may, last_top_days="")]
    cell = dict(
        year="2026", area="Test", type=CORRIDOR, n=5, median=0, p25=0, p75=0, p10=None, p90=None
    )
    assert dashboard.older_leaders(rows) == [cell]
    assert dashboard.older_leaders(rows + [june] * 4 + [spanning]) == [cell]
    assert dashboard.older_leaders(rows + [spanning]) == [
        dict(cell, median=None, p25=None, p75=None)
    ]
    assert dashboard.older_leaders([may] * 4) == [dict(cell, n=4, median=None, p25=None, p75=None)]
    assert dashboard.older_leaders([june, spanning]) == []


def test_official_dates_overlap_and_conflicts():
    row = dict(
        area_code="Lappis",
        type="Ett rum med pentry",
        avg_days="0",
        period_from="2018-05-23",
        period_to="2019-05-23",
        capture_ts="SECRET",
    )
    later = dict(row, period_from="2018-06-01", period_to="2019-06-01", avg_days="124")
    point = dict(area="Lappkärrsberget", type=STUDIO, start="2018-05-23", end="2019-05-23", avg=0)
    assert dashboard.official_periods([later, row, row]) == [
        point,
        dict(point, start="2018-06-01", end="2019-06-01", avg=124),
    ]
    assert dashboard.official_periods([row, dict(row, avg_days="1")]) == [dict(point, avg=None)]


def test_older_series_match_report_and_keep_separate_choices(world):
    data = _embedded(_page(world))["older"]

    def key(r):
        return r["year"], r["area"], r["type"]

    report = {key(r): r for r in load.csv_rows(TABLES / "sssb_trend_capture_area.csv")}
    totals = {
        (r["year"], r["type"]): int(r["n"])
        for r in load.csv_rows(TABLES / "sssb_trend_capture.csv")
    }
    for r in data["leaders"]:
        if r["year"] < "2026":
            ref = report[key(r)]
            assert r["n"] == int(ref["n"])
            diff = totals[r["year"], r["type"]] - r["n"]
            for stat in ("p25", "median", "p75"):
                expected = None if 0 < diff < 5 else dashboard._num(ref[stat])
                assert r[stat] == expected
    pairs = [{(r["area"], r["type"]) for r in data[k]} for k in ("leaders", "official")]
    assert pairs[0] - pairs[1] and pairs[1] - pairs[0]
    assert len(data["official"]) == 495


def test_older_leaders_guard_against_all_area_annual_total():
    row = dict(
        first_seen="2016-01-01",
        last_seen="2016-01-02",
        type=CORRIDOR,
        area="West",
        last_top_days="234",
    )
    cells = dashboard.older_leaders([row] * 7 + [dict(row, area="East")])
    assert [r["median"] for r in cells] == [None, None]


def test_older_bundle_contains_only_summary_fields(world):
    page = _page(world)
    older = _embedded(page)["older"]
    assert all(
        set(r) == {"area", "type", "year", "median", "n", "p10", "p25", "p75", "p90"}
        for r in older["leaders"]
    )
    official = older["official"]
    assert all(set(r) == {"area", "type", "start", "end", "avg"} for r in official)
    source = ROOT / "research/history"
    for r in load.csv_rows(source / "sssb_area_kotid.csv"):
        assert (
            dict(
                area=agg.sssb_area(r["area_code"]),
                type=agg.sssb_type(r["type"]),
                start=r["period_from"],
                end=r["period_to"],
                avg=int(r["avg_days"]),
            )
            in official
        )
    ids = {r["objekt_nr"] for r in load.csv_rows(source / "sssb_listings.csv") if r["objekt_nr"]}
    assert not any(i in page for i in ids)


def test_older_whiskers_and_overlap():
    r = dict(area="West", type=CORRIDOR, first_seen="2019-01-01", last_seen="2019-01-02")
    rows = [dict(r, last_top_days=str(i)) for i in range(31)]
    (point,) = dashboard.older_leaders(rows[:30])
    assert [point[k] for k in ("p10", "p25", "median", "p75", "p90")] == [
        2.9,
        7.25,
        14.5,
        21.75,
        26.1,
    ]
    (exact,) = dashboard.older_leaders(rows)
    assert exact["p10"] is exact["p90"] is None
    assert exact["median"] == 15
    for cell in dashboard.older_leaders(rows[:30] + [dict(rows[0], area="East")]):
        assert all(cell[k] is None for k in ("p10", "p25", "median", "p75", "p90"))
