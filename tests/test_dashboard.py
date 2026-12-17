"""M8 history dashboard: a public page with no private data, built from made-up history."""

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
from research.analysis import agg, dashboard, load
from tests.test_analysis_load import OBS_COLS

ROOT = Path(__file__).parent.parent
TABLES = ROOT / "docs/reports/history-analysis/tables"
BUILT = datetime(2026, 12, 21, 6, 13, tzinfo=UTC)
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


def _obs(conn, id_, seen, type_, published, days, n, area="Testberget"):
    row = [
        id_, seen, area, "Test", "Provvägen 1", type_, 18.0, 4100, 2, "[]", "2027-01-01",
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
    """Five corridor rooms closed in December, one relisted corridor room (two periods), one
    still open, and two studios (too few to show)."""
    conn = history.open_db(path)
    with conn:
        for i, days in enumerate((100, 110, 120, 130, 140)):
            id_ = f"1000-0000-{i:03d}"
            _period(conn, id_, "2026-12-01T10:07:00+00:00", "2026-12-04T09:07:00+00:00")
            _obs(conn, id_, "2026-12-01T10:07:00+00:00", CORRIDOR, "2026-12-01", None, 0, area)
            _obs(conn, id_, "2026-12-04T08:37:00+00:00", CORRIDOR, "2026-12-01", days, 5, area)
        # relisted: a new publication date inside one presence period starts a new period
        _period(conn, "2000-0000-001", "2026-12-01T10:07:00+00:00", "2026-12-12T09:07:00+00:00")
        _obs(conn, "2000-0000-001", "2026-12-03T08:37:00+00:00", CORRIDOR, "2026-12-01", 200, 4)
        _obs(conn, "2000-0000-001", "2026-12-11T08:37:00+00:00", CORRIDOR, "2026-12-08", 210, 3)
        # still open: not a winning value yet
        _period(conn, "3000-0000-001", "2026-12-15T10:07:00+00:00", None)
        _obs(conn, "3000-0000-001", "2026-12-15T10:07:00+00:00", CORRIDOR, "2026-12-15", 999, 2)
        for id_, days in (("4000-0000-001", 777), ("4000-0000-002", 888)):
            _period(conn, id_, "2026-12-01T10:07:00+00:00", "2026-12-04T09:07:00+00:00")
            _obs(conn, id_, "2026-12-04T08:37:00+00:00", STUDIO, "2026-12-01", days, 6)
    conn.close()
    return path


def write_csv(path: Path, header: str, rows: list[str]) -> None:
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")


def make_tables(d: Path) -> Path:
    d.mkdir()
    write_csv(
        d / "sssb_level_area_type.csv",
        "source,measure,area,type,n,median,p25,p75",
        [
            "own,leader_before,Frozenberg,Rum i korridor,9,5555,5000,6000",  # replaced by live
            "sssb-stats,leader_before,Provhöjden,Rum i korridor,40,171,91,352",
            "sssb-stats,leader_before,Provhöjden,1 rum & pentry,12,721,455,1029",
            "sssb-stats,leader_before_1h,Provhöjden,Rum i korridor,30,6666,6000,7000",
            "sssb-stats,status_after,Provhöjden,Rum i korridor,40,6767,6000,7000",
            "sssb-stats,leader_before,Litenby,Rum i korridor,3,,,",
            "sssb-stats,leader_before,Läckby,Rum i korridor,3,4444,4141,4545",  # must not leak
        ],
    )
    write_csv(
        d / "sssb_level_month_type.csv",
        "source,measure,month,type,n,median,p25,p75,ci_low,ci_high",
        [
            "sssb-stats,leader_before,2026-06,Rum i korridor,50,150,80,300,140,160",
            "sssb-stats,leader_before,2026-12,Rum i korridor,20,205,120,400,180,230",
        ],
    )
    write_csv(
        d / "bf_level_area.csv",
        "type,kommun,rooms,n,median,p25,p75",
        [
            "Studentlägenhet,Stockholm,1,4642,4.2,1.9,6.5",
            "Hyresrätt,Sundbyberg,1,305,2.8,1.1,5.0",
            "Hyresrätt,Provkommun,2,2,,,",
        ],
    )
    write_csv(
        d / "fv_level.csv",
        "year,area,rooms,contracts,avg_points",
        ["2025,Provby,1,39,2243", "2025,Lillby,5,1,", "2024,Gammelby,1,20,3000"],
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


# 1. Own cells: the report's definition, live


def test_own_cells_match_the_reports_definition(world):
    db, tables = world
    sssb = dashboard.data(db, tables, BUILT)["sssb"]
    corridor = [r for r in sssb["area"]["own"] if r["type"] == CORRIDOR]
    # 100…140 plus both periods of the relisted room (200, 210); the open one (999) is out
    assert corridor == [
        {"key": "Testberget", "type": CORRIDOR, "n": 7, "median": 130, "p25": 115, "p75": 170}
    ]
    periods, observations = load.own_sssb(db)
    closed = [
        {**p, "month": agg.stockholm_month(p["ended_at"] or p["final_seen_at"])}
        for p in agg.listing_periods(periods, observations)
        if p["closed"]
    ]
    expected = agg.summarise(closed, ["month", "type"], "final_days")
    got = sssb["month"]["own"]
    assert [(r["key"], r["type"], r["n"], r["median"]) for r in got] == [
        (e["month"], e["type"], e["n"], e["median"]) for e in expected
    ]
    assert {r["key"] for r in got} == {"2026-12"}


def test_frozen_rows_are_sssb_stats_leader_before_only(world):
    db, tables = world
    sssb = dashboard.data(db, tables, BUILT)["sssb"]
    keys = {(r["key"], r["type"]) for r in sssb["area"]["stats"]}
    assert ("Provhöjden", CORRIDOR) in keys and ("Frozenberg", CORRIDOR) not in keys
    row = next(
        r for r in sssb["area"]["stats"] if (r["key"], r["type"]) == ("Provhöjden", CORRIDOR)
    )
    assert (row["n"], row["p25"], row["median"], row["p75"]) == (40, 91, 171, 352)
    assert [r["key"] for r in sssb["month"]["stats"]] == ["2026-06", "2026-12"]
    assert sssb["stats_months"] == ["2026-06", "2026-12"]


def test_types_in_a_fixed_order_corridor_first(world):
    db, tables = world
    types = dashboard.data(db, tables, BUILT)["sssb"]["types"]
    assert types[:2] == [CORRIDOR, STUDIO]


def test_bf_and_fv_cells(world):
    db, tables = world
    d = dashboard.data(db, tables, BUILT)
    assert {"type": "Hyresrätt", "kommun": "Sundbyberg", "rooms": "1", "n": 305,
            "median": 2.8, "p25": 1.1, "p75": 5.0} in d["bf"]["rows"]  # fmt: skip
    assert d["fv"]["year"] == 2025  # the latest year only
    assert d["fv"]["rows"] == [
        {"area": "Lillby", "rooms": "5", "contracts": 1, "avg": None},
        {"area": "Provby", "rooms": "1", "contracts": 39, "avg": 2243},
    ]


def test_own_range_is_the_observed_span(world):
    db, tables = world
    assert dashboard.data(db, tables, BUILT)["sssb"]["own_range"] == {
        "from": "2026-12-01",
        "to": "2026-12-15",
    }


# 2. Small cells: only n


def test_small_cells_show_only_n(world):
    page = _page(world)
    d = _embedded(page)
    studio = next(r for r in d["sssb"]["area"]["own"] if r["type"] == STUDIO)
    assert studio == {"key": "Testberget", "type": STUDIO, "n": 2, "median": None, "p25": None,
                      "p75": None}  # fmt: skip
    leak = next(r for r in d["sssb"]["area"]["stats"] if r["key"] == "Läckby")
    assert leak["n"] == 3 and leak["median"] is leak["p25"] is leak["p75"] is None
    assert next(r for r in d["fv"]["rows"] if r["area"] == "Lillby")["avg"] is None
    for value in ("777", "888", "4444", "4141", "4545"):
        assert value not in page


def test_real_tables_build_with_no_cell_under_five(tmp_path):
    d = dashboard.data(make_history(tmp_path / "h.sqlite"), TABLES, BUILT)
    rows = [*d["sssb"]["area"]["stats"], *d["sssb"]["month"]["stats"], *d["bf"]["rows"]]
    assert rows and all(r["median"] is None for r in rows if r["n"] < agg.MIN_CELL)
    assert all(r["avg"] is None for r in d["fv"]["rows"] if r["contracts"] < agg.MIN_CELL)
    assert d["sssb"]["types"][0] == CORRIDOR


# 3. Privacy: nothing private can reach the page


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
    src = inspect.getsource(dashboard)
    for banned in ("os.environ", "getenv", "keychain", "read_keychain", "QUEUE_DAYS"):
        assert banned not in src


def test_page_stores_typed_values_only_in_the_browser(world):
    page = _page(world)
    assert "localStorage" in page
    for banned in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "EventSource",
                   "navigator.", "document.cookie", "<form", "<iframe"):  # fmt: skip
        assert banned not in page, banned


# 4. No network: nothing loads from anywhere


def test_page_loads_nothing_from_outside(world):
    page = _page(world, repo_url="https://github.com/example/housing-watch")
    assert not re.search(r"<(script|img|link|iframe|source|video|audio)\b[^>]*\bsrc=", page)
    assert "<link" not in page and "@import" not in page and "url(" not in page
    urls = re.findall(r"https?://[^\s\"'<>)]+", page)
    assert urls and all(u.startswith("https://github.com/example/housing-watch") for u in urls)


def test_without_a_repo_url_the_page_has_no_urls(world):
    assert not re.search(r"https?://", _page(world))


def test_names_cannot_break_out_of_the_data_block(tmp_path):
    db = make_history(tmp_path / "h.sqlite", area="</script><b>x</b>")
    page = dashboard.build(db, make_tables(tmp_path / "t"), BUILT)
    assert "</script><b>" not in page
    own = _embedded(page)["sssb"]["area"]["own"]
    assert own[0]["key"] == "</script><b>x</b>"


# 5. Stable output, honest header


def test_same_input_same_bytes(world):
    assert _page(world) == _page(world)


def test_header_says_what_it_is(world):
    page = _page(world, repo_url="https://github.com/example/housing-watch")
    text = re.sub(r"\s+", " ", page)
    assert "2026-12-21" in text  # built date (Stockholm)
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


# 6. The verdict logic, run in node


NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_verdicts_in_node():
    script = f"""
    const d = require({json.dumps(str(dashboard.JS))});
    const cell = {{n: 40, p25: 91, median: 171, p75: 352}};
    const out = {{
      none: d.verdict(null, cell),
      small: d.verdict(500, {{n: 3, p25: null, median: null, p75: null}}),
      top: d.verdict(352, cell),
      half: d.verdict(171, cell),
      quarter: d.verdict(91, cell),
      low: d.verdict(90, cell),
      fvAbove: d.fvVerdict(2243, 2243),
      fvBelow: d.fvVerdict(2242, 2243),
      fvNone: d.fvVerdict(5000, null),
      years: Math.round(d.bfYears("2020-01-01", "2026-12-17") * 100) / 100,
      badDate: d.bfYears("not a date", "2026-12-17"),
    }};
    console.log(JSON.stringify(out));
    """
    got = json.loads(subprocess.run([NODE, "-e", script], capture_output=True, text=True,
                                    check=True).stdout)  # fmt: skip
    assert got["none"] is None and got["small"] is None
    assert got["top"]["text"] == "won ≥ 3 in 4"
    assert got["half"]["text"] == "won ≥ 1 in 2"
    assert got["quarter"]["text"] == "won ≥ 1 in 4"
    assert got["low"]["text"] == "won < 1 in 4"
    assert [got[k]["level"] for k in ("top", "half", "quarter", "low")] == [3, 2, 1, 0]
    assert got["fvAbove"]["text"] == "at or above the average"
    assert got["fvBelow"]["text"] == "below the average"
    assert got["fvNone"] is None
    assert got["years"] == 6.96  # 2,542 days / 365.2425, as BF counts
    assert got["badDate"] is None


# 7. The workflow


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
