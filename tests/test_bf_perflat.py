"""BF per-flat statistics pull: polite, resumable, stops at the first refusal.

All rows here are made up: the real table pairs addresses with winners' queue dates and stays
outside git (DECISIONS 2026-12-13).
"""

import csv
import json
import math
import urllib.parse

import pytest

from research.history import bf_perflat as bp


def flat(
    i: int, *, kommun="Stockholm", stadsdel="Testby", rum=1, kotid=5.0, year=2025, typ="Hyresrätt"
):
    return {
        "annons_id": 900000 + i,
        "lagenhet_id": 800000 + i,
        "kommun": kommun,
        "stadsdel": stadsdel,
        "adress": f"Exempelgatan {i}",
        "rum": rum,
        "yta": 30 + i,
        "vaning": "2",
        "hyra": 5000 + i,
        "kotid_datum": "2020-01-01T00:00:00+01:00",
        "kotid_datum_kort": "2020-01-01",
        "kort_beskrivning": typ,
        "kotid": kotid,
        "avregistreringsdatum": f"{year}-03-01T00:00:00+01:00",
    }


def body(rows, total, offset=0) -> bytes:
    return json.dumps({"objects": json.dumps(rows), "total": total, "offset": offset}).encode()


class FakeBF:
    """Serves `totals[(year, group)]` made-up flats, 10 per page, and logs every request."""

    def __init__(self, totals, fail=None):
        self.totals, self.fail, self.calls = totals, fail or {}, []

    def __call__(self, url: str):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query, keep_blank_values=True))
        key = (int(q["year"]), int(q["group"]), int(q["page"]))
        self.calls.append(key)
        if key in self.fail:
            return self.fail[key], b""
        n = self.totals.get(key[:2], 0)
        start = (key[2] - 1) * 10
        rows = [flat(key[0] * 10000 + key[1] * 100 + i) for i in range(start, min(n, start + 10))]
        return 200, body(rows, n, start)


def test_url_has_the_sites_parameters():
    q = dict(
        urllib.parse.parse_qsl(
            urllib.parse.urlsplit(bp.url(2005, 4, 2)).query, keep_blank_values=True
        )
    )
    assert bp.url(2005, 4, 2).startswith(
        "https://bostad.stockholm.se/statistik/data/kotid-per-omrade-bostader?"
    )
    assert q == {
        "apartmentType": "Alla",
        "area": "",
        "buildingType": "",
        "queue": "Bostadskön",
        "rooms": "",
        "year": "2005",
        "page": "2",
        "sort": "15",
        "group": "4",
    }


def test_parse_page():
    rows, total, offset = bp.parse_page(body([flat(1), flat(2)], 12, 10))
    assert (total, offset, len(rows)) == (12, 10, 2)
    assert rows[0]["adress"] == "Exempelgatan 1"


def test_parse_empty_page():
    assert bp.parse_page(json.dumps({"objects": None, "total": 0, "offset": 0}).encode()) == (
        [],
        0,
        0,
    )


def test_parse_page_rejects_other_shapes():
    with pytest.raises(bp.ParseError):
        bp.parse_page(b"<html>Sidan finns inte</html>")
    with pytest.raises(bp.ParseError):
        bp.parse_page(json.dumps({"objects": "[]"}).encode())


def test_pull_fetches_every_page_newest_year_first(tmp_path):
    bf = FakeBF({(2025, 0): 23, (2025, 2): 0, (2024, 0): 10})
    sleeps = []
    n = bp.pull(bf, tmp_path, years=[2024, 2025], groups=[0, 2], sleep=sleeps.append)
    assert bf.calls == [
        (2025, 0, 1),
        (2025, 0, 2),
        (2025, 0, 3),
        (2025, 2, 1),
        (2024, 0, 1),
        (2024, 2, 1),
    ]
    assert n == 6
    assert sleeps == [bp.PAUSE_S] * 6
    assert len(list((tmp_path / "raw").iterdir())) == 6
    assert (tmp_path / "requests.log").read_text().count("\n") == 6


def test_pull_resumes_without_refetching(tmp_path):
    bp.pull(FakeBF({(2025, 0): 23}), tmp_path, years=[2025], groups=[0], sleep=lambda s: None)
    again = FakeBF({(2025, 0): 23})
    assert bp.pull(again, tmp_path, years=[2025], groups=[0], sleep=lambda s: None) == 0
    assert again.calls == []


@pytest.mark.parametrize("code", [403, 429])
def test_pull_stops_at_the_first_refusal_and_does_not_retry(tmp_path, code):
    bf = FakeBF({(2025, 0): 40}, fail={(2025, 0, 2): code})
    with pytest.raises(bp.Refused):
        bp.pull(bf, tmp_path, years=[2025], groups=[0], sleep=lambda s: None)
    assert bf.calls == [(2025, 0, 1), (2025, 0, 2)]
    assert f" {code} " in (tmp_path / "requests.log").read_text()


def test_pull_retries_a_server_error_twice_then_stops(tmp_path):
    bf = FakeBF({(2025, 0): 5}, fail={(2025, 0, 1): 503})
    with pytest.raises(bp.Failed):
        bp.pull(bf, tmp_path, years=[2025], groups=[0], sleep=lambda s: None)
    assert bf.calls == [(2025, 0, 1)] * 3
    assert not (tmp_path / "raw").exists() or not list((tmp_path / "raw").iterdir())


def test_pull_respects_the_request_cap(tmp_path):
    bf = FakeBF({(2025, 0): 1000})
    with pytest.raises(bp.CapReached):
        bp.pull(bf, tmp_path, years=[2025], groups=[0], sleep=lambda s: None, max_requests=5)
    assert len(bf.calls) == 5


def test_pull_rejects_a_page_with_the_wrong_offset(tmp_path):
    def bad(url):
        return 200, body([flat(1)], 30, 0)  # page 2 answered with page 1

    with pytest.raises(bp.ParseError):
        bp.pull(bad, tmp_path, years=[2025], groups=[0], sleep=lambda s: None)


def test_build_dedupes_and_reports_shortfall(tmp_path):
    bp.pull(
        FakeBF({(2025, 0): 12, (2025, 2): 3}),
        tmp_path,
        years=[2025],
        groups=[0, 2],
        sleep=lambda s: None,
    )
    # a duplicate row on another page, as unstable paging could give
    extra = tmp_path / "raw" / "2025_02_0002.json"
    extra.write_bytes(body([flat(2025 * 10000 + 200)], 3, 10))
    out = tmp_path / "bf_perflat.csv"
    report = bp.build(tmp_path, out)
    rows = list(csv.DictReader(open(out, encoding="utf-8")))
    assert len(rows) == 15
    assert {r["queue_group"] for r in rows} == {"0", "2"}
    assert rows[0]["let_date"] == "2025-03-01" and rows[0]["queue_start"] == "2020-01-01"
    assert report == {"rows": 15, "expected": 15, "short_buckets": []}


def test_build_keeps_every_flat_of_one_ad(tmp_path):
    # BF lists a new-build ad once per flat: same annons_id, lagenhet_id and let date
    a = flat(1)
    b = flat(1) | {"adress": "Exempelgatan 3", "rum": 2, "yta": 55, "kotid": 4.5}
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "2025_00_0001.json").write_bytes(body([a, b, dict(a)], 3))
    report = bp.build(tmp_path, tmp_path / "t.csv")
    rows = list(csv.DictReader(open(tmp_path / "t.csv", encoding="utf-8")))
    assert [r["rooms"] for r in rows] == ["1", "2"]
    assert report == {"rows": 2, "expected": 3, "short_buckets": [(2025, 0, 2, 3)]}


def test_build_lists_buckets_with_missing_rows(tmp_path):
    bp.pull(FakeBF({(2025, 0): 12}), tmp_path, years=[2025], groups=[0], sleep=lambda s: None)
    (tmp_path / "raw" / "2025_00_0002.json").unlink()
    report = bp.build(tmp_path, tmp_path / "t.csv")
    assert report["short_buckets"] == [(2025, 0, 10, 12)]


def test_aggregate_hides_small_cells(tmp_path):
    rows = [flat(i, kotid=float(i), stadsdel="Stor") for i in range(1, 8)]
    rows += [flat(100 + i, stadsdel="Liten") for i in range(2)]
    rows += [flat(200 + i, kotid=float(i), stadsdel="Mitten") for i in range(1, 12)]
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "2025_00_0001.json").write_bytes(body(rows, len(rows)))
    bp.build(tmp_path, tmp_path / "t.csv")
    agg = tmp_path / "agg.csv"
    bp.aggregate(tmp_path / "t.csv", agg)
    got = {r["stadsdel"]: r for r in csv.DictReader(open(agg, encoding="utf-8"))}
    assert got["Mitten"]["n"] == "11"
    assert float(got["Mitten"]["median_years"]) == 6.0
    assert got["Stor"]["n"] == "7" and got["Stor"]["median_years"] == ""  # under ten flats
    assert got["Liten"]["n"] == "2"
    assert got["Liten"]["median_years"] == "" and got["Liten"]["median_rent"] == ""
    assert "adress" not in got["Stor"] and "Exempelgatan" not in agg.read_text()


def test_page_count():
    assert bp.pages(0) == 1 and bp.pages(10) == 1 and bp.pages(11) == 2
    assert bp.pages(1779) == math.ceil(1779 / 10)


def test_a_refusal_leaves_a_marker_that_blocks_every_later_start(tmp_path):
    bf = FakeBF({(2025, 0): 40}, fail={(2025, 0, 2): 429})
    with pytest.raises(bp.Refused):
        bp.pull(bf, tmp_path, years=[2025], groups=[0], sleep=lambda s: None)
    assert "429" in (tmp_path / bp.REFUSED_MARKER).read_text()
    later = FakeBF({(2025, 0): 40})
    with pytest.raises(bp.Refused):
        bp.pull(later, tmp_path, years=[2025], groups=[0], sleep=lambda s: None)
    assert later.calls == []


def test_a_finished_pull_leaves_a_done_marker(tmp_path):
    bp.pull(FakeBF({(2025, 0): 3}), tmp_path, years=[2025], groups=[0], sleep=lambda s: None)
    assert (tmp_path / bp.DONE_MARKER).exists()


def test_only_a_transient_failure_exits_nonzero(tmp_path, monkeypatch):
    monkeypatch.setattr(bp, "pull", lambda *a, **k: (_ for _ in ()).throw(bp.Failed("503")))
    assert bp.main(["pull", str(tmp_path)]) == 1
    for exc in (bp.Refused("403"), bp.CapReached("cap"), bp.ParseError("odd")):
        monkeypatch.setattr(bp, "pull", lambda *a, e=exc, **k: (_ for _ in ()).throw(e))
        assert bp.main(["pull", str(tmp_path)]) == 0
