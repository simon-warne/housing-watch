"""history-research: parsing archived Heimstaden `hose_search` JSON (Wayback Machine)."""

import pathlib

import pytest

from research.history import hs_archive as hs

FIX = pathlib.Path(__file__).parent / "fixtures" / "history"


def load(name: str) -> dict:
    return hs.load((FIX / name).read_bytes())


def test_load_reads_gzipped_captures():
    total, rows = hs.parse_search(load("hs-2022-05-08-hose_search.json.gz"))
    assert total == 613 and len(rows) == 1
    r = rows[0]
    assert (r["hs_id"], r["region"], r["area"], r["city"]) == (
        "1175120-1604",
        "Stockholm",
        "Vällingby",
        "Vällingby",
    )
    assert (r["rooms"], r["size_m2"], r["floor"], r["rent"]) == (2, 50, 7, 9239)
    assert (r["available_from"], r["available_now"]) == ("2022-07-01", False)
    assert r["built_year"] is None  # "0" means unknown


def test_2022_10_objects():
    total, rows = hs.parse_search(load("hs-2022-10-15-hose_search.json"))
    assert total == 377
    by = {r["hs_id"]: r for r in rows}
    now = by["1357120-1013"]
    assert (now["available_from"], now["available_now"], now["floor"]) == ("2022-09-01", True, 0)
    assert (now["region"], now["student"], now["built_year"]) == ("Eskilstuna", False, 2018)
    stud = by["1168100-1112"]
    assert (stud["student"], stud["restriction"], stud["rent"]) == (True, "1", 5028)
    assert (stud["region"], stud["area"], stud["city"]) == ("Stockholm", "Huddinge", "Huddinge")
    vasa = by["6913100-1501"]
    assert (vasa["rooms"], vasa["size_m2"], vasa["rent"], vasa["built_year"]) == (1, 23, 7297, 1930)
    assert (vasa["first_import"], vasa["latest_import"]) == (32254, 32339)
    assert (vasa["address"], vasa["postal_code"]) == ("Roslagsgatan 38", "11355")
    assert by["1357120-1013"]["address"] == "Norrgärdesgatan 4"  # trailing space trimmed


def test_commercial_objects_are_skipped():
    total, rows = hs.parse_search(load("hs-2022-06-21-hose_search-commercial.json"))
    assert total == 60 and rows == []


def test_rent_and_dates():
    assert hs.rent("11&nbsp;191") == 11191 and hs.rent("9 239") == 9239
    assert hs.swedish_date("15 januari, 2020") == "2020-01-15"
    assert hs.swedish_date("1 maj, 2022") == "2022-05-01"
    with pytest.raises(ValueError):
        hs.swedish_date("snart")


def test_query_filters_from_capture_url():
    url = (
        "https://heimstaden.com/se/wp-admin/admin-ajax.php?action=hose_search&query_string="
        "text%3DKatrineholm%252C%2BSverige%26range%255Bnumber_of_rooms%255D%3D1-3"
        "%26properties_true_false%255B%255D%3Dnot_student%26display_mode%3Dpicture"
        "%26offset%3D15%26limit%3D15%26object_type%3Dapartments"
    )
    q = hs.query(url)
    assert q == {
        "text": "Katrineholm, Sverige",
        "rooms": "1-3",
        "rent": "",
        "not_student": True,
        "display_mode": "picture",
        "offset": 15,
        "object_type": "apartments",
    }


def test_build_listings_and_captures(tmp_path):
    from research.history import build_hs

    d = tmp_path / "hs_ajax"
    d.mkdir()
    base = "https://heimstaden.com/se/wp-admin/admin-ajax.php?action=hose_search&query_string="
    caps = [
        ("20220508122517", "hs-2022-05-08-hose_search.json.gz", "display_mode%3Dpicture"),
        ("20221015153947", "hs-2022-10-15-hose_search.json", "display_mode%3Dmap"),
        ("20221015154102", "hs-2022-10-15-hose_search.json", "display_mode%3Dlist"),
        ("20220621081154", "hs-2022-06-21-hose_search-commercial.json", "object_type%3Dcommercial"),
    ]
    lines = []
    for i, (ts, name, qs) in enumerate(caps):
        (d / f"f{i}").write_bytes((FIX / name).read_bytes())
        lines.append(f"f{i}\t{ts}\t{base}{qs}\tDIGEST\n")
    (d / "index.tsv").write_text("".join(lines), encoding="utf-8")
    got_caps, rows = build_hs.collect(d)
    assert [(c["capture_date"], c["total"], c["returned"], c["flats"]) for c in got_caps] == [
        ("2022-05-08", 613, 1, 1), ("2022-06-21", 60, 1, 0),
        ("2022-10-15", 377, 3, 3), ("2022-10-15", 377, 3, 3),
    ]  # fmt: skip
    assert [c["display_mode"] for c in got_caps] == ["picture", "", "map", "list"]
    assert len(rows) == 4
    vasa = next(r for r in rows if r["hs_id"] == "6913100-1501")
    assert (vasa["first_seen"], vasa["last_seen"], vasa["n_dates"]) == ("2022-10-15",) * 2 + (1,)
    assert build_hs.build(tmp_path, tmp_path / "out") == {
        "captures": 4, "listings": 4, "stockholm": 3,
    }  # fmt: skip
