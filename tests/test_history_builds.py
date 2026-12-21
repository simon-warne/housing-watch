"""history-research: the build scripts that turn parsed captures into CSVs."""

import csv
import pathlib
import shutil

from research.history import build_fv, build_sssb

FIX = pathlib.Path(__file__).parent / "fixtures"
FEED = FIX / "history" / "sssb-2015-12-25-objektlista.jsonp"
DETAIL = FIX / "2026-11-26-detail-5102-3203-028.jsonp"  # deadline 2026-11-30 16:00 Stockholm


def raw_dir(root: pathlib.Path, name: str, captures: list[tuple[pathlib.Path, str]]):
    d = root / name
    d.mkdir()
    with open(d / "index.tsv", "w", encoding="utf-8") as f:
        for i, (src, ts) in enumerate(captures):
            shutil.copy(src, d / f"{i}.txt")
            f.write(f"{i}.txt\t{ts}\thttps://www.sssb.se/widgets/?x={i}\t200\n")
    return d


def rows(path: pathlib.Path) -> list[dict]:
    return list(csv.DictReader(open(path, encoding="utf-8")))


def test_sssb_same_capture_in_two_raw_dirs_is_counted_once(tmp_path):
    a = raw_dir(tmp_path, "a", [(FEED, "20151225120000")])
    b = raw_dir(tmp_path, "b", [(FEED, "20151225120000")])
    build_sssb.build([a, b], tmp_path / "out")
    snaps = rows(tmp_path / "out" / "sssb_snapshots.csv")
    assert len(snaps) == 49
    listing = next(r for r in rows(tmp_path / "out" / "sssb_listings.csv")
                   if r["objekt_nr"] == "8303-010060664")  # fmt: skip
    assert listing["n_snapshots"] == "1"


def test_sssb_hours_to_deadline_reads_wayback_utc_against_stockholm_time(tmp_path):
    # 14:00 UTC on 30 Nov = 15:00 in Stockholm (CET), one hour before the 16:00 deadline
    a = raw_dir(tmp_path, "a", [(DETAIL, "20261130140000"), (FEED, "20151225120000")])
    build_sssb.build([a], tmp_path / "out")
    snaps = rows(tmp_path / "out" / "sssb_snapshots.csv")
    detail = next(r for r in snaps if r["kind"] == "detail")
    assert float(detail["hours_to_deadline"]) == 1.0
    assert all(r["hours_to_deadline"] == "" for r in snaps if r["kind"] == "feed")


def test_sssb_hours_to_deadline_uses_summer_time():
    # 16:00 CEST = 14:00 UTC; captured 12:30 UTC
    assert build_sssb.hours_to_deadline("2026-06-15 16:00", "20260615123000") == 1.5
    assert build_sssb.hours_to_deadline("2026-06-15 16:00", "20260615150000") == -1.0
    assert build_sssb.hours_to_deadline(None, "20260615150000") is None


def fv_snap(date: str, deadline: str | None, applicants: int) -> dict:
    return {
        "capture_ts": date.replace("-", "") + "120000", "capture_date": date, "scope": "lagenhet",
        "fv_id": "21-56-2-002", "address": "Testgatan 1", "area": "Rissne", "rooms": 1,
        "size_m2": 30, "floor": 2, "rent": 5000, "move_in": "2019-09-01", "move_in_now": False,
        "deadline": deadline, "deadline_now": deadline is None, "applicants": applicants,
        "tags": "", "days_to_deadline": 0 if deadline is None else 2,
    }  # fmt: skip


def test_fv_deadline_turning_into_nu_stays_one_listing():
    snaps = [fv_snap("2019-07-19", "2019-07-21", 809), fv_snap("2019-07-21", None, 938)]
    (row,) = build_fv.listings(snaps)
    assert row["deadline"] == "2019-07-21"
    assert (row["first_seen"], row["last_seen"], row["n_snapshots"]) == (
        "2019-07-19", "2019-07-21", 2)  # fmt: skip
    assert (row["applicants_first"], row["applicants_max"], row["applicants_last"]) == (
        809, 938, 938)  # fmt: skip


def test_fv_nu_without_an_earlier_dated_row_stays_its_own_listing():
    snaps = [fv_snap("2019-07-19", "2019-07-19", 5), fv_snap("2019-08-30", None, 7)]
    assert len(build_fv.listings(snaps)) == 2


def test_fv_history_has_one_row_per_year_area_and_room_count():
    history = pathlib.Path(build_fv.__file__).parent / "fv_avg_points_2018_2025.csv"
    keys = [(r["data_year"], r["omrade"], r["antal_rum"]) for r in rows(history)]
    assert len(keys) == len(set(keys))
