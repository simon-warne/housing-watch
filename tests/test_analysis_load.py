"""history-analysis session A: loaders, against tiny made-up copies of each source's layout."""

import json
import pathlib

from housing_watch import history
from research.analysis import load

OBS_COLS = (
    "listing_id seen_at area area_code address type size_m2 rent floor flags_json move_in "
    "published top_days applicants detail_url deadline"
).split()


def make_db(path: pathlib.Path) -> pathlib.Path:
    conn = history.open_db(path)
    with conn:
        conn.execute(
            "INSERT INTO listings VALUES ('1111-2222-333', '2026-12-01T10:07:00+00:00', NULL)"
        )
        conn.execute(  # open_db seeds sssb_periods only when migrating; add the period by hand
            "INSERT INTO sssb_periods VALUES "
            "('1111-2222-333', '2026-12-01T10:07:00+00:00', '2026-12-04T09:07:00+00:00')"
        )
        for seen, days, n in (
            ("2026-12-01T10:07:00+00:00", None, 0),
            ("2026-12-04T08:37:00+00:00", 431, 6),
        ):
            row = [
                "1111-2222-333", seen, "Testberget", "Test", "Provvägen 1 / 1203",
                "Rum i korridor", 18.0, 4100, 2, "[]", "2027-01-01", "2026-12-01", days, n,
                "https://example.invalid/x", None,
            ]  # fmt: skip
            conn.execute(
                f"INSERT INTO observations ({', '.join(OBS_COLS)}) "
                f"VALUES ({', '.join('?' for _ in OBS_COLS)})",
                row,
            )
        conn.execute(
            "INSERT INTO bf_listings VALUES ('900001', '2026-12-01T10:07:00+00:00', "
            "'2026-12-05T23:07:00+00:00')"
        )
        conn.execute(
            "INSERT INTO bf_observations (listing_id, seen_at, district, municipality, address,"
            " type, rooms, units, bostad_snabbt, advertised_from, deadline, url, move_in,"
            " top_dates_json) VALUES ('900001', '2026-12-05T20:07:00+00:00', 'Provstaden',"
            " 'Stockholm', 'Provgatan 2', 'Studentlägenhet', 1.0, 1, 0, '2026-12-01',"
            " '2026-12-05', '/x', '2027-01-01', '[\"2021-12-05\", \"2023-01-01\"]')"
        )
        conn.execute(
            "INSERT INTO fv_listings VALUES ('11-22-3-444', '2026-12-01T10:07:00+00:00', "
            "'2026-12-06T23:07:00+00:00')"
        )
        conn.execute(
            "INSERT INTO fv_observations (listing_id, seen_at, area, address, municipality, type,"
            " rooms, size_m2, rent, floor, applicants, deadline, special, move_in, top_points,"
            " detail_applicants) VALUES ('11-22-3-444', '2026-12-05T20:07:00+00:00', 'Provby',"
            " 'Provgatan 3', 'Sundbyberg', '1 rum o kök', 1, 30, 5000, 2, 40, '2026-12-06', '',"
            " '2027-01-01', 5123, 40)"
        )
    conn.close()
    return path


def test_own_sssb_gives_periods_and_observations_as_plain_rows(tmp_path):
    periods, observations = load.own_sssb(make_db(tmp_path / "h.sqlite"))
    assert periods == [
        {
            "listing_id": "1111-2222-333",
            "first_seen": "2026-12-01T10:07:00+00:00",
            "removed_at": "2026-12-04T09:07:00+00:00",
        }
    ]
    assert [o["top_days"] for o in observations] == [None, 431]
    assert observations[1]["address"] == "Provvägen 1 / 1203"
    assert observations[1]["published"] == "2026-12-01"


def test_own_db_is_opened_read_only(tmp_path):
    db = make_db(tmp_path / "h.sqlite")
    before = db.read_bytes()
    load.own_sssb(db)
    load.own_bf(db)
    load.own_fv(db)
    assert db.read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["h.sqlite"]  # no journal left behind


def test_own_bf_gives_each_listings_last_state_with_its_top_queue_dates(tmp_path):
    (row,) = load.own_bf(make_db(tmp_path / "h.sqlite"))
    assert row["listing_id"] == "900001"
    assert row["type"] == "Studentlägenhet"
    assert row["deadline"] == "2026-12-05"
    assert row["top_dates"] == ["2021-12-05", "2023-01-01"]
    assert row["removed_at"] == "2026-12-05T23:07:00+00:00"


def test_own_fv_gives_each_listings_last_state(tmp_path):
    (row,) = load.own_fv(make_db(tmp_path / "h.sqlite"))
    assert (row["listing_id"], row["rooms"], row["top_points"]) == ("11-22-3-444", 1, 5123)
    assert row["area"] == "Provby"


def stats_listing(root: pathlib.Path, key: str, **fields) -> None:
    d = root / "data" / "listings"
    d.mkdir(parents=True, exist_ok=True)
    objekt_nr, published = key.split("__")
    base = {
        "key": key, "objektNr": objekt_nr, "publiceratDatum": published, "omrade": "Testberget",
        "typ": "Rum i korridor", "typOvergripande": "Studentrum", "adress": "Provvägen 1 / 1203",
        "deadline": "2026-12-04T10:00",
    }  # fmt: skip
    (d / f"{key}.json").write_text(json.dumps({**base, **fields}), encoding="utf-8")


def test_sssb_stats_reads_the_last_sample_and_the_status_after_the_deadline(tmp_path):
    stats_listing(
        tmp_path,
        "1111-2222-333__2026-12-01",
        slutresultat={"antal_sokande": 6, "kodagar": 431, "ts": "2026-12-04T09:58:00+01:00"},
        bokadStatus="Denna bostad har bokats av 5 personer, varav den med flest ködagar "
        "just nu har 212 ködagar.",
    )
    (row,) = load.sssb_stats(tmp_path)
    assert row["objekt_nr"] == "1111-2222-333"
    assert row["published"] == "2026-12-01"
    assert row["deadline"] == "2026-12-04T10:00"
    assert (row["area"], row["type"]) == ("Testberget", "Rum i korridor")
    assert (row["final_days"], row["final_applicants"]) == (431, 6)
    assert row["final_ts"] == "2026-12-04T09:58:00+01:00"
    assert (row["status_days"], row["status_applicants"]) == (212, 5)
    assert row["closed"] is True


def test_sssb_stats_not_booked_and_still_open(tmp_path):
    stats_listing(
        tmp_path,
        "1111-2222-334__2026-12-01",
        slutresultat={"antal_sokande": 0, "kodagar": 0, "ts": "2026-12-04T09:58:00+01:00"},
        bokadStatus="Detta objekt har ännu inte bokats.",
    )
    stats_listing(tmp_path, "1111-2222-335__2026-12-08")
    nobody, still_open = load.sssb_stats(tmp_path)
    assert (nobody["final_days"], nobody["final_applicants"]) == (None, 0)  # 0 (0st) = nobody
    assert (nobody["status_days"], nobody["status_applicants"]) == (None, 0)
    assert still_open["closed"] is False
    assert still_open["final_days"] is None


def test_sssb_stats_one_person_and_zero_days(tmp_path):
    stats_listing(
        tmp_path,
        "1111-2222-336__2026-12-01",
        slutresultat={"antal_sokande": 1, "kodagar": 0, "ts": "2026-12-04T09:58:00+01:00"},
        bokadStatus="Denna bostad har bokats av 1 person, varav den med flest ködagar "
        "just nu har 0 ködagar.",
    )
    (row,) = load.sssb_stats(tmp_path)
    assert (row["final_days"], row["final_applicants"]) == (0, 1)
    assert (row["status_days"], row["status_applicants"]) == (0, 1)


def test_nastet_reads_every_closing_of_an_sssb_unit(tmp_path):
    d = tmp_path / "history" / "stockholm"
    d.mkdir(parents=True)
    units = {
        "sssb-Testberget-Provvägen 1-1203": [
            {"closed_at": "2026-12-04T09:19:00+00:00", "final_days": 430,
             "first_seen": "2026-12-01T10:19:00+00:00", "id": "sssb-Testberget-Provvägen 1-1203"},
            {"closed_at": "2026-12-11T09:19:00+00:00", "final_days": None,
             "first_seen": "2026-12-08T10:19:00+00:00", "id": "sssb-Testberget-Provvägen 1-1203"},
            {"first_seen": "2026-12-12T10:19:00+00:00", "id": "sssb-Testberget-Provvägen 1-1203"},
        ],
        "Bostadsförmedlingen:apt:1": [
            {"closed_at": "2026-12-04T09:19:00+00:00", "final_days": None,
             "first_seen": "2026-12-01T10:19:00+00:00", "id": "bf-1"}
        ],
    }  # fmt: skip
    (d / "units.json").write_text(json.dumps(units), encoding="utf-8")
    rows = load.nastet(tmp_path)
    assert rows == [
        {"unit": "sssb-Testberget-Provvägen 1-1203", "closed_at": "2026-12-04T09:19:00+00:00",
         "final_days": 430, "first_seen": "2026-12-01T10:19:00+00:00"},
        {"unit": "sssb-Testberget-Provvägen 1-1203", "closed_at": "2026-12-11T09:19:00+00:00",
         "final_days": None, "first_seen": "2026-12-08T10:19:00+00:00"},
    ]  # fmt: skip


def test_nastet_unit_name_from_our_area_and_address():
    assert (
        load.nastet_unit("Testberget", "Provvägen 1 / 1203") == "sssb-Testberget-Provvägen 1-1203"
    )


def test_csv_rows_reads_utf8_dicts(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("a,b\nö,2\n", encoding="utf-8")
    assert load.csv_rows(p) == [{"a": "ö", "b": "2"}]
