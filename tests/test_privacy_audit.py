"""Privacy audit: no single row of a protected source can be recovered from the published tables.

Made-up rows only. The attack: two published cells over sets that differ by 1 to k-1 rows give
those rows away (n=5 nested in n=6: the sixth value is 2·median₆ − x₃).
"""

import csv
import json
import pathlib

import pytest

from research.analysis import agg, build_report, features, privacy_audit, trace
from research.history import bf_perflat as bp
from tests.test_analysis_build import files, world  # noqa: F401  (world is a fixture)

ROOT = pathlib.Path(__file__).resolve().parents[1]
TABLES = ROOT / "docs" / "reports" / "history-analysis" / "tables"


def _rows(values, source="sssb-stats", group="g"):
    return trace.tag([{"g": group, "v": v} for v in values], source)


def _cell(n, source="sssb-stats", start=0, table="sssb_level_type", row=0):
    return privacy_audit.Cell(table, row, ("median",), source, frozenset(range(start, start + n)))


# --- tracing -----------------------------------------------------------------------------------


def test_tracing_records_the_rows_behind_each_cell():
    with trace.recording():
        rows = trace.tag([{"g": g, "v": v} for g, v in zip("aabab", range(5), strict=True)], "s")
        out = agg.summarise(rows, ["g"], "v", min_n=1)
    assert [trace.sets(r) for r in out] == [
        {None: {"s": frozenset({0, 1, 3})}},
        {None: {"s": frozenset({2, 4})}},
    ]


def test_tracing_is_off_by_default_and_leaves_no_trace():
    rows = trace.tag([{"g": "a", "v": v} for v in range(5)], "s")
    (out,) = agg.summarise(rows, ["g"], "v")
    assert trace.RID not in rows[0] and trace.SET not in out


def test_derived_rows_keep_their_sources():
    with trace.recording():
        a, b = trace.tag([{"v": 1}, {"v": 2}], "s")
        pair = trace.carry({"d": 1}, a, b)
        row = trace.mark({}, [pair, {"untagged": 1}])
        copy = trace.copy_marks(row, {"x": 1})
    assert trace.sets(copy) == {None: {"s": frozenset({0, 1})}}


def test_the_report_has_the_same_bytes_with_tracing_on_and_off(world, tmp_path):  # noqa: F811
    build_report.build(out=tmp_path / "off", figures=False, **world)
    with trace.recording():
        build_report.build(out=tmp_path / "on", figures=False, **world)
    assert files(tmp_path / "on") == files(tmp_path / "off")


# --- the checker -------------------------------------------------------------------------------


def test_checker_finds_a_nested_pair_one_row_apart():
    five, six = _cell(5), _cell(6, row=1)
    (f,) = privacy_audit.failures([five, six])
    assert f.reason == "pair" and {f.cell, f.other} == {five, six}


def test_checker_finds_a_bf_cell_under_ten_flats():
    (f,) = privacy_audit.failures([_cell(9, source="bf")])
    assert f.reason == "small"
    assert privacy_audit.failures([_cell(10, source="bf")]) == []


def test_checker_passes_identical_sets_and_sets_k_or_more_apart():
    assert privacy_audit.failures([_cell(6), _cell(6, row=1)]) == []  # the same rows: nothing new
    assert privacy_audit.failures([_cell(5), _cell(10, row=1)]) == []
    assert privacy_audit.failures([_cell(5), _cell(5, start=5, row=1)]) == []  # disjoint
    assert privacy_audit.failures([_cell(6), _cell(6, row=1, source="bf2")]) == []  # unknown: k=5


def test_checker_finds_a_one_row_difference_in_shares():
    with trace.recording():
        rows = trace.tag(
            [{"f": i < 6, "f2": i < 7, "d": 50 + 30 * i} for i in range(12)], "sssb-stats"
        )
        table = [{"feature": f, **w} for f in ("f", "f2") for w in features.win_share(rows, f, "d")]
    cells = privacy_audit.cells({"d_win_share": table})
    assert {(c.row, len(c.ids)) for c in cells} == {(0, 6), (1, 6), (2, 7), (3, 5)}
    reasons = {
        (f.cell.row, f.other.row if f.other else None) for f in privacy_audit.failures(cells)
    }
    assert (2, 0) in reasons or (0, 2) in reasons  # the 7th row's share is 6 vs 7 away


def test_checker_ignores_rows_whose_figures_are_already_blank():
    with trace.recording():
        rows = _rows(range(4))
        table = agg.summarise(rows, ["g"], "v")  # n=4: only n is published
    assert privacy_audit.cells({"sssb_level_type": table}) == []


def test_greedy_fix_keeps_the_bigger_cell_and_blanks_the_smaller():
    five, six, far = _cell(5), _cell(6, row=1), _cell(20, start=100, row=2)
    assert privacy_audit.choose([five, six, far]) == {five}
    assert privacy_audit.failures([six, far]) == []


def test_blanking_empties_only_the_cells_figure_columns():
    with trace.recording():
        rows = _rows(range(5)) + _rows(range(6), group="h")
        table = agg.summarise(rows, ["g"], "v", ci=True)
    tables = {"sssb_level_type": table}
    (cell,) = [c for c in privacy_audit.cells(tables) if c.row == 0]
    privacy_audit.blank(tables, {cell})
    assert table[0]["n"] == 5 and table[0]["median"] is None and table[0]["ci_low"] is None
    assert table[1]["median"] is not None


def test_three_way_sample_counts_a_row_left_by_two_nested_cells():
    a = _cell(11)
    b = privacy_audit.Cell("t", 1, ("median",), "sssb-stats", frozenset(range(5)))
    c = privacy_audit.Cell("t", 2, ("median",), "sssb-stats", frozenset(range(5, 10)))
    found = privacy_audit.three_way([a, b, c], budget=100)
    assert found["sssb-stats"]["hits"] == 1


# --- registry ----------------------------------------------------------------------------------


def test_every_report_table_is_classified(world, tmp_path):  # noqa: F811
    seen = {}

    def capture(tables):
        seen.update(tables)

    with trace.recording():
        build_report.build(out=tmp_path / "out", figures=False, audit=capture, **world)
    classified = privacy_audit.FIGURES.keys() | privacy_audit.NOT_FIGURES.keys()
    classified |= privacy_audit.PUBLIC.keys()
    assert set(seen) <= classified
    traced = {name for name, rows in seen.items() if any(trace.sets(r) for r in rows)}
    assert {"sssb_level_type", "bf_level", "validity_sssb", "routes"} <= traced
    assert traced <= privacy_audit.FIGURES.keys()
    for name, cols in privacy_audit.FIGURES.items():
        for r in seen.get(name, []):
            assert set(cols) <= set(r), name


def test_bf_aggregates_show_quartiles_only_from_ten_flats(tmp_path):
    assert bp.MIN_CELL == 10 == privacy_audit.K["bf"]
    head = "let_year,kommun,stadsdel,rooms,type,queue_years,rent,let_date\n"
    lines = [f"2020,Stockholm,Kista,1,Hyresrätt,{i / 2},5000,2020-03-01" for i in range(9)]
    src = tmp_path / "flats.csv"
    src.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
    bp.aggregate(src, tmp_path / "agg.csv")
    with open(tmp_path / "agg.csv", encoding="utf-8", newline="") as f:
        (row,) = list(csv.DictReader(f))
    assert row["n"] == "9" and row["median_years"] == "" and row["median_rent"] == ""


# --- the whole rebuild -------------------------------------------------------------------------


def test_rebuild_leaves_no_failure_and_writes_every_public_table(world, tmp_path):  # noqa: F811
    result = privacy_audit.rebuild(out=tmp_path / "out", figures=False, **world)
    assert result.after == []
    names = {p.name for p in (tmp_path / "out" / "tables").iterdir()}
    assert {"dashboard_sssb_ranges.csv", "dashboard_bf_ranges.csv", "sssb_level_type.csv"} <= names
    agg_file = world["history_dir"] / "bf_perflat_agg.csv"
    assert agg_file.read_bytes().startswith(b"let_year,kommun,stadsdel,rooms,type,n,")
    manifest = json.loads((tmp_path / "out" / "privacy_audit.json").read_text(encoding="utf-8"))
    assert manifest["k"] == privacy_audit.K
    assert "bf_perflat_agg" in manifest["tables"]


def test_check_only_changes_nothing_outside_its_out_folder(world, tmp_path):  # noqa: F811
    before = files(world["history_dir"])
    result = privacy_audit.rebuild(out=tmp_path / "out", figures=False, check_only=True, **world)
    assert files(world["history_dir"]) == before
    assert result.check_only and result.blanked == set()


def test_the_audit_never_prints_a_value(world, tmp_path, capsys):  # noqa: F811
    result = privacy_audit.rebuild(out=tmp_path / "out", figures=False, **world)
    text = privacy_audit.render(result)
    assert text and capsys.readouterr().out == ""
    # only table names, row numbers, sizes and counts: never a decimal, never a key's value
    for line in text.splitlines():
        assert privacy_audit.LINE.fullmatch(line), line


# --- the committed tables ----------------------------------------------------------------------


def _committed(name):
    path = TABLES / f"{name}.csv"
    if name.startswith("bf_perflat"):
        path = ROOT / "research" / "history" / f"{name}.csv"
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@pytest.mark.skipif(not (TABLES.parent / "privacy_audit.json").exists(), reason="not audited yet")
def test_committed_tables_match_the_audit():
    manifest = json.loads((TABLES.parent / "privacy_audit.json").read_text(encoding="utf-8"))
    for name, info in manifest["tables"].items():
        rows = _committed(name)
        assert len(rows) == info["rows"], name
        for row, cols, source, n, shown in info["cells"]:
            values = [rows[row][c] for c in cols]
            if shown:
                assert n >= manifest["k"][source], (name, row)
            else:
                assert values == [""] * len(cols), (name, row)


def test_figures_draw_when_every_audited_cell_is_blanked(world, tmp_path):  # noqa: F811
    pytest.importorskip("matplotlib")

    def blank_all(tables):
        privacy_audit.blank(tables, privacy_audit.cells(tables))

    with trace.recording():
        done = build_report.build(out=tmp_path / "out", audit=blank_all, **world)
    assert done["figures"]


# The report's headline numbers: each must still be a published figure, and still quoted.
REPORT = ROOT / "docs" / "reports" / "history-analysis.md"
QUOTED = [
    # (table, key columns, column, table value, as the report quotes it)
    ("sssb_level_type", {"source": "sssb-stats", "measure": "leader_before",
                         "type": "Rum i korridor"}, "median", "171", "171 days in the queue"),
    ("sssb_level_type", {"source": "sssb-stats", "measure": "leader_before",
                         "type": "1 rum & pentry"}, "median", "721", "721 days"),
    ("sssb_level_type", {"source": "sssb-stats", "measure": "status_after",
                         "type": "Rum i korridor"}, "median", "152", "152 (1,181)"),
    ("sssb_level_month_type", {"source": "sssb-stats", "measure": "leader_before",
                               "month": "2026-11", "type": "Rum i korridor"}, "median", "177",
     "(177 and 205 days)"),
    ("sssb_level_month_type", {"source": "sssb-stats", "measure": "leader_before",
                               "month": "2026-12", "type": "Rum i korridor"}, "median", "205",
     "(177 and 205 days)"),
    ("sssb_within_listing", {"set": "all", "type": "Alla", "hours_before": "24"}, "overtaken",
     "516", "516 (42%)"),
    ("sssb_within_listing", {"set": "all", "type": "Alla", "hours_before": "1"}, "overtaken",
     "175", "175 (13%)"),
    ("validity_sssb", {"other": "Nästet", "lag": "all"}, "identical", "129", "129 of 133"),
    ("validity_sssb", {"other": "sssb-stats status after deadline", "lag": "all"}, "identical",
     "94", "94 of 134"),
    ("bf_trend_fixed_mix", {"type": "Hyresrätt", "rooms": "all", "year": "2010"}, "index",
     "5.58", "5.6 years in 2010"),
    ("bf_trend_fixed_mix", {"type": "Hyresrätt", "rooms": "all", "year": "2017"}, "index",
     "11.37", "11.4 in 2017"),
    ("bf_trend_fixed_mix", {"type": "Hyresrätt", "rooms": "all", "year": "2025"}, "index",
     "11.71", "11.7 in 2025"),
    ("bf_trend_fixed_mix", {"type": "Studentlägenhet", "rooms": "all", "year": "2021"}, "index",
     "4.32", "6.7 to 4.3 years"),
    ("d_confirm", {"id": "S2"}, "effect", "-0.39", "−0.39 years"),
]  # fmt: skip


@pytest.mark.parametrize("name,key,col,value,quote", QUOTED)
def test_the_reports_headline_numbers_are_still_published_and_quoted(name, key, col, value, quote):
    (row,) = [r for r in _committed(name) if all(r[k] == v for k, v in key.items())]
    assert row[col] == value
    assert quote in REPORT.read_text(encoding="utf-8")


def test_no_blanked_status_line_median_is_quoted_in_the_report():
    text = REPORT.read_text(encoding="utf-8")
    for row in _committed("sssb_level_type"):
        if row["source"] == "sssb-stats" and row["measure"] == "status_after" and not row["median"]:
            assert (
                f"| – ({int(row['n']):,}) |" in text
                or row["type"] not in text.split("| Type")[1][:2000]
            )
