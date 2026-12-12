"""history-research: parsing archived Förvaltaren list pages (Wayback Machine)."""

import pathlib

import pytest

from research.history import fv_archive as fv

FIX = pathlib.Path(__file__).parent / "fixtures" / "history"


def read(name: str) -> str:
    return fv.decode((FIX / name).read_bytes())


def test_decode_falls_back_to_cp1252_for_2016_pages():
    raw = (FIX / "fv-2016-05-12-lagenhet.html").read_bytes()
    with pytest.raises(UnicodeDecodeError):
        raw.decode("utf-8")
    assert "Sista anmälan" in fv.decode(raw)


def test_2016_list_area_first_layout():
    rows = fv.parse_list(read("fv-2016-05-12-lagenhet.html"))
    assert rows is not None and len(rows) == 7
    r = rows[0]
    assert (r["fv_id"], r["address"], r["area"]) == (
        "41-22-9-707",
        "Vasagatan 5",
        "Centrala Sundbyberg",
    )
    assert (r["rooms"], r["size_m2"], r["floor"], r["rent"]) == (1, 44, 7, 7898)
    assert (r["move_in"], r["deadline"], r["applicants"]) == ("2016-08-01", "2016-05-13", 864)
    assert (r["move_in_now"], r["deadline_now"], r["tags"]) == (False, False, "")
    assert rows[1]["tags"] == "Korttidskontrakt"
    assert [x["applicants"] for x in rows] == [864, 747, 115, 842, 470, 458, 477]


def test_2024_list_edge_cases():
    rows = fv.parse_list(read("fv-2024-10-06-lagenhet.html"))
    assert rows is not None and len(rows) == 10
    by = {r["fv_id"]: r for r in rows}
    nu = by["41-18-2-403"]  # "Sista anmälan: Nu"
    assert (nu["deadline"], nu["deadline_now"], nu["applicants"]) == (None, True, 142)
    assert nu["address"] == "Mariagatan 1 A" and nu["tags"] == "Korttidskontrakt"
    assert by["72-10-7-0102"]["floor"] == -1
    assert by["11-28-5-402"]["rent"] == 12508 and by["11-28-5-402"]["size_m2"] == 119
    youth = by["73-18-1-001B"]  # id ending in a letter
    assert (youth["tags"], youth["applicants"], youth["floor"]) == ("Ungdomsboende", 3, 0)
    now = by["71-04-1-304"]  # "Inflyttning: Nu"
    assert (now["move_in"], now["move_in_now"], now["deadline"]) == (None, True, "2024-10-08")


def test_empty_search_result_is_zero_listings():
    assert fv.parse_list(read("fv-2020-08-06-lagenhet-empty.html")) == []


def test_page_without_a_list_is_none():
    assert fv.parse_list("<html><body><h1>Ledigt just nu</h1><p>Sökande</p></body></html>") is None


def test_table_and_block_view_must_agree():
    page = read("fv-2016-05-12-lagenhet.html")
    i = page.index('<tr class="listitem-')
    broken = page[:i] + page[i:].replace('<tr class="listitem-', '<tr class="gone-', 1)
    with pytest.raises(ValueError):
        fv.parse_list(broken)


def test_block_missing_a_label_raises():
    page = read("fv-2016-05-12-lagenhet.html").replace(
        "<label>Antal</label>", "<label>X</label>", 1
    )
    with pytest.raises(ValueError):
        fv.parse_list(page)


def test_tag_names_are_normalised():
    assert fv.tag("55Plus") == "55+" and fv.tag("65+") == "65+"
    assert fv.tag("Korttidskontrakt") == "Korttidskontrakt"


def _raw(tmp_path, captures):
    """A raw dir like history-raw/fv_ledigt with fixture pages as captures."""
    d = tmp_path / "fv_ledigt"
    d.mkdir()
    lines = []
    for i, (ts, url, name) in enumerate(captures):
        (d / f"f{i}").write_bytes((FIX / name).read_bytes())
        lines.append(f"f{i}\t{ts}\t{url}\tDIGEST\n")
    (d / "index.tsv").write_text("".join(lines), encoding="utf-8")
    return tmp_path


def test_build_tracks_listings_across_captures(tmp_path):
    from research.history import build_fv

    base = "https://www.forvaltaren.se/ledigt"
    raw = _raw(tmp_path, [
        ("20160512175259", f"{base}/lagenhet", "fv-2016-05-12-lagenhet.html"),
        ("20160512182429", f"{base}/sok/lagenhet", "fv-2016-05-12-lagenhet.html"),
        ("20160514120000", f"{base}/lagenhet/omrade/hallonbergen", "fv-2016-05-12-lagenhet.html"),
        ("20200806012206", f"{base}/lagenhet", "fv-2020-08-06-lagenhet-empty.html"),
    ])  # fmt: skip
    caps, snaps = build_fv.collect(raw / "fv_ledigt")
    assert [(c["scope"], c["n_listings"]) for c in caps] == [
        ("all", 7), ("all", 7), ("omrade/hallonbergen", 7), ("all", 0),
    ]  # fmt: skip
    assert len(snaps) == 21
    first = next(s for s in snaps if s["fv_id"] == "41-22-9-707")
    assert first["days_to_deadline"] == 1  # captured 12 May, deadline 13 May
    rows = build_fv.listings(snaps)
    assert len(rows) == 7
    r = next(r for r in rows if r["fv_id"] == "41-22-9-707")
    assert (r["first_seen"], r["last_seen"], r["n_snapshots"]) == ("2016-05-12", "2016-05-14", 2)
    assert (r["applicants_first"], r["applicants_max"], r["applicants_last"]) == (864, 864, 864)
    assert r["last_days_to_deadline"] == -1 and "applicants" not in r
    build_fv.build(raw, tmp_path / "out")
    assert (tmp_path / "out" / "fv_listings.csv").read_text().count("\n") == 8


def test_deadline_now_means_closing_at_capture(tmp_path):
    """"Sista anmälan: Nu" = the last day to apply is now (Simon, 12 Dec 2026)."""
    from research.history import build_fv

    url = "https://www.forvaltaren.se/ledigt/lagenhet"
    raw = _raw(tmp_path, [("20241006140659", url, "fv-2024-10-06-lagenhet.html")])
    _, snaps = build_fv.collect(raw / "fv_ledigt")
    by = {s["fv_id"]: s for s in snaps}
    assert (by["41-18-2-403"]["deadline_now"], by["41-18-2-403"]["days_to_deadline"]) == (True, 0)
    assert by["41-32-1-401"]["days_to_deadline"] == 2  # dated deadline 2024-10-08
