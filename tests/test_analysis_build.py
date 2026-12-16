"""history-analysis session A: build_report end to end, on a made-up world."""

import csv
import json
import pathlib

import pytest

from housing_watch import history
from housing_watch.digest_md import NAMES
from research.analysis import build_report
from tests.test_analysis_load import OBS_COLS

DAYS = [100, 110, 120, 130, 140, 150]  # our final leader days, six corridor rooms
REMOVED = "2026-12-04T09:07:00+00:00"  # seven minutes after a 10:00 Stockholm deadline
REMOVED_LATER = "2026-12-10T09:07:00+00:00"


def write_csv(path: pathlib.Path, header: str, rows: list[str]) -> None:
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")


def make_history(d: pathlib.Path) -> pathlib.Path:
    d.mkdir()
    write_csv(
        d / "sssb_area_kotid.csv",
        "period_from,period_to,area_code,type,avg_days,min_days,max_days,capture_ts",
        [
            "2017-03-07,2018-03-07,Kungsh,Lägenhet 1 rum & pentry,900,400,1500,20180307000000",
            "2017-09-05,2018-09-05,Kungsh,Lägenhet 1 rum & pentry,1000,500,1600,20180905000000",
            "2024-04-03,2025-04-03,Kungsh,Lägenhet 1 rum & pentry,700,300,1400,20250403000000",
        ],
    )
    head = (
        "objekt_nr,move_in,area,area_code,address,type,size_m2,rent,floor,flags,published,"
        "deadline,first_seen,last_seen,n_snapshots,last_top_days,last_applicants,max_top_days,"
        "max_applicants"
    )
    rows = [
        f"0001-0001-{i:04d},2009-04-01,Testberget,,Provvägen 1 / {i:04d},"
        f"Enkelrum, (rum i korridor),18,3000,,,,,2009-03-01,2009-03-0{i + 1},2,{200 + i},3,"
        f"{210 + 10 * i},4"
        for i in range(6)
    ]
    rows += [  # the last capture is what counts, also when an earlier one was higher
        f"0002-0001-{i:04d},2024-08-01,Testberget,,Provvägen 1 / {i:04d},Rum i korridor,18,4000,"
        f",,,,2024-07-01,2024-07-0{i + 1},2,{100 + i},3,{900 + i},4"
        for i in range(6)
    ]
    rows = [r.replace("Enkelrum, (rum i korridor)", '"Enkelrum, (rum i korridor)"') for r in rows]
    rows.append(  # a listing nobody had applied for when it was captured
        "0001-0001-0099,2009-04-01,Testberget,,Provvägen 1 / 0099,Ett rum med pentry,23,3500,,,,,"
        "2009-03-01,2009-03-01,1,,0,,0"
    )
    write_csv(d / "sssb_listings.csv", head, rows)
    write_csv(
        d / "fv_avg_points_2018_2025.csv",
        "data_year,omrade,antal_rum,antal_kontrakt,snittpoang,source_file",
        [
            "2024,Provby,1,10,4000,wb_20250301000000.html",
            "2024,Provdal,1,30,6000,wb_20250301000000.html",
            "2025,Provby,1,5,5000,wb_20260207190005.html",
            "2025,Provby,2,4,9000,wb_20260207190005.html",
            "2025,Provby,1,5,5000,live_20261212.html",  # the same page, captured again
            "2025,Provby,2,4,9000,live_20261212.html",
        ],
    )
    cells = []
    for year in range(2010, 2026):  # the fixed mix needs every year since 2010
        a, b = (5.0, 12.0) if year == 2025 else (4.0, 10.0)
        cells.append(f"{year},Stockholm,Provstaden,1,Hyresrätt,20,{a},{a - 1},{a + 1},7000")
        cells.append(f"{year},Stockholm,Provdalen,1,Hyresrätt,20,{b},{b - 1},{b + 1},7000")
    cells.append("2025,Stockholm,Nybygget,1,Hyresrätt,3,,,,")
    cells.append("2025,Stockholm,Nyast,1,Hyresrätt,90,1.0,0.5,1.5,9000")  # let in one year only
    write_csv(
        d / "bf_perflat_agg.csv",
        "let_year,kommun,stadsdel,rooms,type,n,median_years,p25_years,p75_years,median_rent",
        cells,
    )
    months = []
    for year in (2009, 2024, 2025, 2026):  # 2026 is the year still running: left out
        for month in range(1, 13 if year < 2026 else 12):
            summer = 6 <= month <= 8
            for group, base in (("Stockholm innerstad", 10.0), ("Övriga kommuner", 4.0)):
                median = base + (1.0 if summer else 0.0)
                months.append(
                    f"{year},{month},{group},Hyresrätt,{20 if summer else 10},"
                    f"{median},{median - 1},{median + 1}"
                )
        months.append(f"{year},1,Stockholm innerstad,Kollektivbostad,1,,,")
    write_csv(
        d / "bf_perflat_month_agg.csv",
        "let_year,let_month,area_group,type,n,median_years,p25_years,p75_years",
        months,
    )
    vacancies = [  # 2009: ten vacant all year, twenty in July; 2010: too few months to count
        f"2009{m:02d}01000000,2009-{m:02d}-01,{20 if m == 7 else 10}" for m in range(1, 13)
    ]
    vacancies.append("20090715000000,2009-07-15,20")  # two captures in one month: one value
    vacancies += [f"2010{m:02d}01000000,2010-{m:02d}-01,50" for m in (1, 2, 3)]
    write_csv(d / "sssb_vacancies.csv", "capture_ts,capture_date,vacant", vacancies)
    return d


def make_db(path: pathlib.Path) -> pathlib.Path:
    conn = history.open_db(path)
    marks = ", ".join("?" for _ in OBS_COLS)
    with conn:
        listings = [(f"1000-0000-{i:03d}", "Testberget", "Rum i korridor", d)
                    for i, d in enumerate(DAYS)]  # fmt: skip
        listings += [(f"2000-0000-{i:03d}", "Provdalen", "1 rum & kök", 700 + i) for i in range(2)]
        for id_, area, type_, days in listings:
            first = "2026-12-01T10:07:00+00:00"
            conn.execute("INSERT INTO listings VALUES (?, ?, ?)", (id_, first, REMOVED))
            conn.execute("INSERT INTO sssb_periods VALUES (?, ?, ?)", (id_, first, REMOVED))
            for seen, top, n in ((first, days - 60, 1), ("2026-12-04T08:37:00+00:00", days, 4)):
                row = [id_, seen, area, "X", f"Provvägen 1 / {id_[-3:]}", type_, 18.0, 4100, 2,
                       "[]", "2027-01-01", "2026-12-01", top, n, "https://x.invalid", None]  # fmt: skip  # noqa: E501
                conn.execute(
                    f"INSERT INTO observations ({', '.join(OBS_COLS)}) VALUES ({marks})", row
                )
        # one flat relisted with no removal recorded in between: two listing periods
        id_, first = "3000-0000-000", "2026-11-26T10:07:00+00:00"
        conn.execute("INSERT INTO listings VALUES (?, ?, ?)", (id_, first, REMOVED_LATER))
        conn.execute("INSERT INTO sssb_periods VALUES (?, ?, ?)", (id_, first, REMOVED_LATER))
        for seen, published, top in (
            (first, "2026-11-26", 880),
            ("2026-11-30T08:37:00+00:00", "2026-11-26", 900),
            ("2026-12-07T10:07:00+00:00", "2026-12-07", 300),
        ):
            row = [id_, seen, "Relistan", "X", "Omvägen 2 / 000", "1 rum & pentry", 23.0, 5200,
                   2, "[]", "2027-01-01", published, top, 3, "https://x.invalid", None]  # fmt: skip
            conn.execute(f"INSERT INTO observations ({', '.join(OBS_COLS)}) VALUES ({marks})", row)
        for i in range(5):
            conn.execute(
                "INSERT INTO bf_listings VALUES (?, '2026-12-01T10:07:00+00:00', "
                "'2026-12-05T23:07:00+00:00')",
                (f"90000{i}",),
            )
            conn.execute(
                "INSERT INTO bf_observations (listing_id, seen_at, district, municipality, address,"
                " type, rooms, units, bostad_snabbt, advertised_from, deadline, url, move_in,"
                " top_dates_json) VALUES (?, '2026-12-05T20:07:00+00:00', 'Provstaden',"
                " 'Stockholm', 'Provgatan 2', 'Studentlägenhet', 1.0, 1, 0, '2026-12-01',"
                " '2026-12-05', '/x', '2027-01-01', ?)",
                (f"90000{i}", json.dumps([f"{2020 + i}-12-05", "2026-01-01"])),
            )
            conn.execute(
                "INSERT INTO fv_listings VALUES (?, '2026-12-01T10:07:00+00:00', "
                "'2026-12-06T23:07:00+00:00')",
                (f"11-22-3-{i}",),
            )
            conn.execute(
                "INSERT INTO fv_observations (listing_id, seen_at, area, address, municipality,"
                " type, rooms, size_m2, rent, floor, applicants, deadline, special, move_in,"
                " top_points, detail_applicants) VALUES (?, '2026-12-05T20:07:00+00:00', 'Provby',"
                " 'Provgatan 3', 'Sundbyberg', '1 rum o kök', 1, 30, 5000, 2, 40, '2026-12-06', '',"
                " '2027-01-01', ?, 40)",
                (f"11-22-3-{i}", 5000 + 100 * i),
            )
    conn.close()
    return path


def make_stats(root: pathlib.Path) -> pathlib.Path:
    d = root / "data" / "listings"
    d.mkdir(parents=True)

    def listing(key, deadline, days, sample_ts, status_days, typ="Rum i korridor"):
        objekt_nr, published = key.split("__")
        booked = (
            "Detta objekt har ännu inte bokats."
            if status_days is None
            else "Denna bostad har bokats av 4 personer, varav den med flest ködagar just nu "
            f"har {status_days} ködagar."
        )
        doc = {
            "key": key, "objektNr": objekt_nr, "publiceratDatum": published,
            "omrade": "Testberget", "typ": typ, "typOvergripande": "Studentrum",
            "adress": f"Provvägen 1 / {objekt_nr[-3:]}", "deadline": deadline,
            "slutresultat": {"antal_sokande": 4 if days else 0, "kodagar": days, "ts": sample_ts},
            "bokadStatus": booked,
        }  # fmt: skip
        (d / f"{key}.json").write_text(json.dumps(doc), encoding="utf-8")

    # both periods of the relisted flat, and one listing it last sampled before anyone applied
    listing("3000-0000-000__2026-11-26", "2026-11-30T10:00", 900, "2026-11-30T09:59:00+01:00",
            900, "1 rum & pentry")  # fmt: skip
    listing("3000-0000-000__2026-12-07", "2026-12-10T10:00", 300, "2026-12-10T09:59:00+01:00",
            300, "1 rum & pentry")  # fmt: skip
    listing("2000-0000-000__2026-12-01", "2026-12-04T10:00", 0, "2026-12-03T12:00:00+01:00",
            None, "1 rum & kök")  # fmt: skip

    for i, days in enumerate(DAYS):  # the same six listings as ours; two sampled a day early
        early = i < 2
        listing(
            f"1000-0000-{i:03d}__2026-12-01", "2026-12-04T10:00", days - 1 if early else days,
            "2026-12-03T09:00:00+01:00" if early else "2026-12-04T09:58:00+01:00",
            days if i else 31,
        )  # fmt: skip
    for i in range(5):  # five summer listings we never saw
        listing(
            f"1000-0000-{i:03d}__2026-07-01", "2026-07-06T10:00", 300 + 10 * i,
            "2026-07-06T09:59:00+02:00", 300 + 10 * i,
        )  # fmt: skip
    return root


def make_nastet(root: pathlib.Path) -> pathlib.Path:
    d = root / "history" / "stockholm"
    d.mkdir(parents=True)
    units = {
        f"sssb-Testberget-Provvägen 1-{i:03d}": [
            {"closed_at": "2026-12-04T09:19:00+00:00", "final_days": days,
             "first_seen": "2026-12-01T10:19:00+00:00", "id": "x"}
        ]
        for i, days in enumerate(DAYS)
    }  # fmt: skip
    units["sssb-Relistan-Omvägen 2-000"] = [
        {"closed_at": "2026-11-30T09:19:00+00:00", "final_days": 900,
         "first_seen": "2026-11-26T10:19:00+00:00", "id": "x"},
        {"closed_at": "2026-12-10T09:19:00+00:00", "final_days": 300,
         "first_seen": "2026-12-07T10:19:00+00:00", "id": "x"},
    ]  # fmt: skip
    (d / "units.json").write_text(json.dumps(units), encoding="utf-8")
    return root


def make_perflat(path: pathlib.Path) -> pathlib.Path:
    rows = []
    for year in (2024, 2025, 2026):
        for i in range(6):
            rows.append(
                f"{year},0,1,{i},Stockholm,Provstaden,Hemliga gatan {i},1,25,2,5000,"
                f"Studentlägenhet,{year - i - 1}-06-01,{i + 1 + (year - 2024) * 0.5},{year}-06-01"
            )
        rows.append(  # one flat of a rare type: its queue time must not be published
            f"{year},20,1,99,Stockholm,Provstaden,Hemliga gatan 99,5,140,2,19000,Kollektivbostad,"
            f"1949-01-01,77.123456,{year}-06-01"
        )
    write_csv(
        path,
        "let_year,queue_group,annons_id,lagenhet_id,kommun,stadsdel,adress,rooms,m2,floor,rent,"
        "type,queue_start,queue_years,let_date",
        rows,
    )
    return path


@pytest.fixture
def world(tmp_path):
    return {
        "history_dir": make_history(tmp_path / "history"),
        "db": make_db(tmp_path / "history.sqlite"),
        "sssb_stats": make_stats(tmp_path / "sssb-stats"),
        "nastet": make_nastet(tmp_path / "nastet"),
        "bf_perflat": make_perflat(tmp_path / "bf_perflat.csv"),
        "data_commit": "0123abc",
    }


def table(out: pathlib.Path, name: str) -> list[dict]:
    with open(out / "tables" / f"{name}.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def pick(rows: list[dict], **want) -> dict:
    (row,) = [r for r in rows if all(r[k] == v for k, v in want.items())]
    return row


def files(out: pathlib.Path) -> dict[str, bytes]:
    return {str(p.relative_to(out)): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}


def test_sssb_level_from_our_own_closed_periods(world, tmp_path):
    build_report.build(out=tmp_path / "out", figures=False, **world)
    rows = table(tmp_path / "out", "sssb_level_area_type")
    own = pick(rows, source="own", measure="leader_before", area="Testberget")
    assert (own["type"], own["n"], own["median"], own["p25"], own["p75"]) == (
        "Rum i korridor", "6", "125", "112.5", "137.5",
    )  # fmt: skip
    small = pick(rows, source="own", measure="leader_before", area="Provdalen")
    assert (small["n"], small["median"], small["p25"], small["p75"]) == ("2", "", "", "")


def test_sssb_level_from_sssb_stats_with_both_measures(world, tmp_path):
    build_report.build(out=tmp_path / "out", figures=False, **world)
    rows = table(tmp_path / "out", "sssb_level_type")
    # 99, 109, 120, 130, 140, 150 in December and 300 … 340 in July
    before = pick(rows, source="sssb-stats", measure="leader_before", type="Rum i korridor")
    assert (before["n"], before["median"]) == ("11", "150")
    # only the samples within an hour of the deadline: the two early December ones drop out
    close = pick(rows, source="sssb-stats", measure="leader_before_1h", type="Rum i korridor")
    assert (close["n"], close["median"]) == ("9", "300")
    after = pick(rows, source="sssb-stats", measure="status_after", type="Rum i korridor")
    assert (after["n"], after["median"]) == ("11", "150")  # 31 replaces 100


def test_sssb_trend_tables(world, tmp_path):
    build_report.build(out=tmp_path / "out", figures=False, **world)
    avg = table(tmp_path / "out", "sssb_trend_area_avg")
    y2018 = pick(avg, area="Kungshamra", type="1 rum & pentry", year="2018")
    assert (y2018["captures"], y2018["avg_days"]) == ("2", "950")
    assert pick(avg, area="Kungshamra", year="2025")["avg_days"] == "700"
    cap = table(tmp_path / "out", "sssb_trend_capture")
    row = pick(cap, year="2009", type="Rum i korridor")
    # the last capture's 200 … 205, not the highest ever seen; archived in March
    assert (row["n"], row["median"], row["summer_share"]) == ("6", "202.5", "0")
    assert pick(cap, year="2024", type="Rum i korridor")["summer_share"] == "1"
    assert not [r for r in cap if r["type"] == "1 rum & pentry"]  # nobody had applied yet
    fixed = table(tmp_path / "out", "sssb_trend_capture_fixed_mix")
    fixed = [r for r in fixed if r["variant"] == "2007–2026"]  # also "2007–2025": session C
    assert [(r["type"], r["period"], r["index"], r["cells"], r["n"]) for r in fixed] == [
        ("Rum i korridor", "2007–2010", "202.5", "1", "6"),
        ("Rum i korridor", "2023–2026", "102.5", "1", "6"),
    ]


def test_sssb_level_by_month(world, tmp_path):
    build_report.build(out=tmp_path / "out", figures=False, **world)
    rows = table(tmp_path / "out", "sssb_level_month_type")
    own = pick(rows, source="own", month="2026-12", type="Rum i korridor")
    assert (own["n"], own["median"]) == ("6", "125")
    july = pick(rows, source="sssb-stats", measure="leader_before", month="2026-07")
    assert (july["type"], july["n"], july["median"]) == ("Rum i korridor", "5", "320")
    # the relisted flat's first period has no recorded removal: counted where we last saw it
    assert pick(rows, source="own", month="2026-11")["n"] == "1"


def test_bf_tables_from_per_flat_rows_and_the_committed_cells(world, tmp_path):
    build_report.build(out=tmp_path / "out", figures=False, **world)
    trend = table(tmp_path / "out", "bf_trend_year_type")
    row = pick(trend, let_year="2025", type="Studentlägenhet")
    assert (row["n"], row["median"]) == ("6", "4")  # 1.5 … 6.5
    rare = pick(trend, let_year="2025", type="Kollektivbostad")
    assert (rare["n"], rare["median"]) == ("1", "")
    level = table(tmp_path / "out", "bf_level")
    row = pick(level, type="Studentlägenhet", rooms="1")  # 2025 and 2026 pooled
    assert (row["n"], row["median"]) == ("12", "4.25")
    mix = table(tmp_path / "out", "bf_trend_fixed_mix")
    series = [r for r in mix if (r["type"], r["rooms"]) == ("Hyresrätt", "all")]
    assert [r["year"] for r in series] == [str(y) for y in range(2010, 2026)]
    assert [(r["year"], r["index"], r["cells"], r["n"]) for r in series[-2:]] == [
        ("2024", "7", "2", "40"),
        ("2025", "8.5", "2", "40"),
    ]
    assert series[-1]["n_all"] == "133"  # with the small cell and the area let in one year only


def test_own_bf_and_fv_levels(world, tmp_path):
    build_report.build(out=tmp_path / "out", figures=False, **world)
    bf = pick(table(tmp_path / "out", "bf_level_own"), type="Studentlägenhet")
    # leaders queued since 5 Dec 2020 … 2024, deadline 5 Dec 2026: 6, 5, 4, 3, 2 years
    assert (bf["n"], float(bf["median"])) == ("5", pytest.approx(4.0, abs=0.01))
    fv = pick(table(tmp_path / "out", "fv_own_applicants"), rooms="1")
    assert (fv["n"], fv["median"]) == ("5", "40")
    trend = table(tmp_path / "out", "fv_trend")
    row = pick(trend, year="2024", rooms="1")
    assert (row["contracts"], row["avg_points"], row["areas"]) == ("40", "5500", "2")
    # a page captured twice counts once; four contracts are too few to show an average
    assert pick(trend, year="2025", rooms="1")["contracts"] == "5"
    assert pick(trend, year="2025", rooms="2")["avg_points"] == ""
    level = table(tmp_path / "out", "fv_level")
    assert [(r["year"], r["area"], r["rooms"], r["contracts"], r["avg_points"]) for r in level] == [
        ("2025", "Provby", "1", "5", "5000"),
        ("2025", "Provby", "2", "4", ""),
    ]


def test_validity_compares_our_finals_with_both_collectors(world, tmp_path):
    build_report.build(out=tmp_path / "out", figures=False, **world)
    rows = table(tmp_path / "out", "validity_sssb")
    # six corridor rooms (two sampled a day early) and both periods of the relisted flat
    last = pick(rows, other="sssb-stats last sample", lag="all")
    assert (last["n"], last["identical"], last["within_1"], last["median_diff"]) == (
        "8", "6", "8", "0",
    )  # fmt: skip
    # the ninth pair: they last looked before anyone had applied
    assert (last["only_we_saw_a_leader"], last["only_they_saw_a_leader"]) == ("1", "0")
    near = pick(rows, other="sssb-stats last sample", lag="≤ 1 h")
    assert (near["n"], near["identical"]) == ("6", "6")
    assert pick(rows, other="sssb-stats last sample", lag="1–12 h")["n"] == "0"
    late = pick(rows, other="sssb-stats last sample", lag="> 12 h")
    assert (late["n"], late["identical"], late["only_we_saw_a_leader"]) == ("2", "", "1")
    status = pick(rows, other="sssb-stats status after deadline", lag="all")
    assert (status["n"], status["identical"], status["only_we_saw_a_leader"]) == ("8", "7", "1")
    nastet = pick(rows, other="Nästet", lag="all")
    assert (nastet["n"], nastet["identical"]) == ("8", "8")


def test_validity_histogram_and_timing(world, tmp_path):
    build_report.build(out=tmp_path / "out", figures=False, **world)
    hist = table(tmp_path / "out", "validity_diff_hist")
    last = {r["bin"]: r["n"] for r in hist if r["other"] == "sssb-stats last sample"}
    assert (last["0"], last["+1"], sum(int(n) for n in last.values())) == ("6", "2", 8)
    status = {r["bin"]: r["n"] for r in hist if r["other"] == "sssb-stats status after deadline"}
    assert (status["0"], status["≥ +31"]) == ("7", "1")  # 100 against 31
    timing = table(tmp_path / "out", "validity_timing")
    # seven minutes after the deadline; the period closed by a relisting has no removal time
    removal = pick(timing, measure="our removal detected after the deadline (h)")
    assert (removal["n"], removal["median"]) == ("8", "0.1167")
    sample = pick(timing, measure="sssb-stats last sample before the deadline (h)")
    assert (sample["n"], sample["median"]) == ("9", "0.0333")  # two minutes before


def test_inputs_record_the_data_commit_and_file_hashes(world, tmp_path):
    build_report.build(out=tmp_path / "out", figures=False, **world)
    with open(tmp_path / "out" / "inputs.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    own = pick(rows, source="own history.sqlite")
    assert own["version"] == "data commit 0123abc"
    assert len(own["sha256"]) == 64
    assert pick(rows, source="research/history/bf_perflat_agg.csv")["rows"] == "34"


def test_optional_sources_can_be_missing(world, tmp_path):
    world.update(sssb_stats=None, nastet=None, bf_perflat=None)
    build_report.build(out=tmp_path / "out", figures=False, **world)
    names = {p.stem for p in (tmp_path / "out" / "tables").iterdir()}
    assert "sssb_level_type" in names  # our own data still gives a level
    assert "bf_trend_fixed_mix" in names
    assert not {"bf_trend_year_type", "bf_level", "validity_sssb"} & names


def test_no_per_listing_value_of_an_unlicensed_or_private_source_is_published(world, tmp_path):
    pytest.importorskip("matplotlib")
    build_report.build(out=tmp_path / "out", **world)
    text = b"\n".join(files(tmp_path / "out").values()).decode("utf-8")
    assert "Hemliga gatan" not in text  # BF per-flat address
    assert "77.123456" not in text  # the single Kollektivbostad winner's queue years
    assert "1949-01-01" not in text
    assert "Provvägen" not in text
    assert "1000-0000" not in text  # objektNr
    assert "Omvägen" not in text


def test_public_output_is_the_same_whatever_my_queue_days_are(world, tmp_path, monkeypatch):
    pytest.importorskip("matplotlib")
    made_up = [
        {"QUEUE_DAYS": "111", "QUEUE_DAYS_UNTIL": "2026-01-01", "BF_QUEUE_SINCE": "2020-01-01",
         "FV_POINTS_AT": "1111@2026-01-01", "BOOKED_IDS": "1000-0000-001"},
        {"QUEUE_DAYS": "2222", "QUEUE_DAYS_UNTIL": "2026-12-01", "BF_QUEUE_SINCE": "2026-11-01",
         "FV_POINTS_AT": "9@2026-12-01", "BOOKED_IDS": "2000-0000-000,1000-0000-005"},
    ]  # fmt: skip
    assert set(made_up[0]) == set(NAMES)
    outs = []
    for i, env in enumerate(made_up):
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        build_report.build(out=tmp_path / f"out{i}", **world)
        outs.append(files(tmp_path / f"out{i}"))
    assert outs[0] == outs[1]
    assert any(name.endswith(".svg") for name in outs[0])


def test_the_build_never_reads_the_keychain_or_the_network(world, tmp_path, monkeypatch):
    import socket
    import subprocess

    pytest.importorskip("matplotlib")
    from research.analysis import figures  # noqa: F401  (matplotlib lists fonts on first import)

    def refuse(*a, **k):
        raise AssertionError("the public build must not start a process or open a socket")

    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(socket, "socket", refuse)
    done = build_report.build(out=tmp_path / "out", **world)
    assert done["figures"]


def test_the_analysis_code_has_no_way_to_private_values():
    # byte-identical output is only worth something if nothing private can be read at all
    private = ("environ", "getenv", "keychain", "security", "state.db", "housing_watch.config",
               "digest_md", "crypto", "subprocess", "urllib", "socket", "http")  # fmt: skip
    for path in sorted(pathlib.Path(build_report.__file__).parent.glob("*.py")):
        text = path.read_text(encoding="utf-8").lower()
        assert not [word for word in private if word in text], path.name


def test_figures_are_svg_with_text_kept_as_text(world, tmp_path):
    pytest.importorskip("matplotlib")
    build_report.build(out=tmp_path / "out", **world)
    figs = sorted(p.name for p in (tmp_path / "out" / "figures").iterdir())
    assert "sssb_level_type.svg" in figs
    assert "bf_trend.svg" in figs
    svg = (tmp_path / "out" / "figures" / "sssb_level_type.svg").read_text(encoding="utf-8")
    assert "Rum i korridor" in svg  # labels stay searchable text, not glyph outlines
    assert "n = " in svg  # every figure states n
