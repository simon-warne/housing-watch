"""history-analysis session D: listing features (docs/reports/history-analysis/d-hypotheses.md).

Made-up listings only: every objektNr, address and number here is invented.
"""

import json
import pathlib
import re

import pytest

from research.analysis import build_report, features
from tests.test_analysis_build import table, world  # noqa: F401  (world is a fixture)

ROOT = pathlib.Path(__file__).resolve().parents[1]

# --- feature extraction ------------------------------------------------------------------------


def test_floor_words_become_numbers():
    assert features.floor_level("Bottenvåning") == 0
    assert features.floor_level("Sutterängvåning") == -1
    assert features.floor_level("3") == 3
    assert features.floor_level("12") == 12
    assert features.floor_level("") is None
    assert features.floor_level(None) is None
    with pytest.raises(ValueError):
        features.floor_level("Vindsvåning")


def test_bf_floor_reads_bv_as_ground_floor():
    assert features.bf_floor("BV") == 0
    assert features.bf_floor("-1") == -1
    assert features.bf_floor("4") == 4
    assert features.bf_floor("0,5") == 0.5  # a split level: above BV, so not the ground floor
    assert features.bf_floor("-0,5") == -0.5
    assert features.bf_floor("") is None


def test_lift_is_yes_no_or_unknown():
    assert features.lift("Ja") is True
    assert features.lift("Nej") is False
    assert features.lift(None) is None


def test_move_in_lead_counts_days_from_the_deadline_date():
    assert features.move_in_lead("2026-08-10T10:00", "2026-08-16") == 6
    assert features.move_in_lead("2026-08-10T16:00", "2026-08-10") == 0
    assert features.move_in_lead("2026-08-10T10:00", "2026-08-01") == -9  # already free
    assert features.move_in_lead("2026-08-10T10:00", None) is None


def test_days_open_counts_calendar_days_from_publication_to_deadline():
    assert features.days_open("2026-12-01", "2026-12-02T10:00") == 1
    assert features.days_open("2026-12-01", "2026-12-04T16:00") == 3


def test_semester_start_is_january_or_mid_august_to_mid_september():
    assert features.semester_start("2026-01-16") is True
    assert features.semester_start("2026-08-01") is True
    assert features.semester_start("2026-09-15") is True
    assert features.semester_start("2026-09-16") is False
    assert features.semester_start("2026-11-01") is False
    assert features.semester_start(None) is None


TEXT = (
    "<h4>Bredband ingår</h4>Bredband ingår i den angivna hyran.<br />"
    "<h4>Viktigt att ta del av innan du bokar</h4>I den här bostaden kan du bo i max 4 år.<br />"
    "<h4>Nyrenoverad bostad</h4>Den här bostaden är nyrenoverad.<br />"
    "<h4>Individuell mätning och debitering av el</h4>En schablonkostnad ingår."
)


def test_text_categories_come_from_headings_and_their_text():
    cats = features.text_categories(TEXT)
    assert cats == {"special_contract", "renovated", "metering"}
    assert features.text_categories("") == frozenset()
    assert features.text_categories(None) == frozenset()
    assert "works_nearby" in features.text_categories(
        "<h4>Vi renoverar på Provberget</h4>Vi utvecklar området."
    )
    assert "works_nearby" in features.text_categories(
        "<h4>Sanering av PCB-fogar och renovering av fönster</h4>Arbetet sker från utsidan."
    )
    assert "special_contract" in features.text_categories(
        "<h4>Viktigt</h4>Du behöver signera ett avstående från besittningsskydd."
    )
    assert "ground_notice" in features.text_categories(
        "<h4>Bostad i markplan</h4>Observera att bostaden ligger i markplan."
    )
    assert "not_sssb_owned" in features.text_categories(
        "<h4>Viktig information</h4>Fastigheten ägs ej av SSSB."
    )
    assert "no_storage" in features.text_categories("<h4>Förråd saknas till bostaden.</h4>")
    assert "view_notice" in features.text_categories("<h4>Begränsad utsikt</h4>")
    assert "protected" in features.text_categories("<h4>Q-märkt fastighet</h4>Bostaden …")
    assert "rent_pending" in features.text_categories(
        "<h4>Viktig information gällande angiven hyra</h4>Förhandlingar gällande 2027 års "
        "hyresnivå pågår."
    )


def test_photos_leave_out_the_area_map():
    files = [{"fil": "a.jpg", "text": None}, {"fil": "b.jpg", "text": "provberget_zoom_in_full"}]
    assert features.photos(files) == 1
    assert features.photos([]) == 0


def test_distance_to_the_nearer_campus():
    kth_su = features.km(features.KTH, features.SU)
    assert 1.8 < kth_su < 2.4
    assert features.campus_km(*features.KTH) == 0
    assert features.campus_km(*features.SU) == 0
    assert features.campus_km(None, None) is None


# --- split ---------------------------------------------------------------------------------------


def test_split_is_stable_grouped_by_unit_and_about_60_40():
    assert features.split("1234-5678-901") == features.split("1234-5678-901")
    ids = [f"{a:04d}-{b:04d}-000" for a in range(100) for b in range(100)]
    explore = sum(features.split(i) == "explore" for i in ids)
    assert 0.58 < explore / len(ids) < 0.62
    assert {features.split(i) for i in ids} == {"explore", "confirm"}


def test_first_listing_per_unit_keeps_the_earliest_publication():
    rows = [
        {"objekt_nr": "A", "published": "2026-09-01"},
        {"objekt_nr": "A", "published": "2026-07-01"},
        {"objekt_nr": "B", "published": "2026-08-01"},
    ]
    kept = features.first_per_unit(rows)
    assert sorted((r["objekt_nr"], r["published"]) for r in kept) == [
        ("A", "2026-07-01"),
        ("B", "2026-08-01"),
    ]


# --- residuals and effects ---------------------------------------------------------------------


def test_residual_is_against_the_median_of_its_whole_cell():
    rows = [{"c": "x", "v": v} for v in (100, 200, 300, 400)] + [{"c": "y", "v": 5}] * 3
    res = features.residuals(rows, ["c"], "v")
    assert res[:4] == [-150, -50, 50, 150]  # against 250, the cell's median
    assert res[4:] == [None, None, None]  # a cell of three is too small
    assert features.residuals([{"c": "x", "v": None}, *rows[:4]], ["c"], "v")[0] is None


def _cells(effect: int, n_cells: int = 12, per: int = 10, seed_shift: int = 0) -> list[dict]:
    """Cells at different levels; half of each cell has the feature and `effect` more days."""
    rows = []
    for c in range(n_cells):
        base = 100 * c
        for i in range(per):
            yes = i % 2 == 0
            noise = ((i * 37 + c * 11 + seed_shift) % 21) - 10
            rows.append({"cell": c, "f": yes, "days": base + noise + (effect if yes else 0)})
    return rows


def test_compare_finds_a_within_cell_effect_with_an_interval_and_a_small_p():
    r = features.compare(_cells(-50), "f", "days", ["cell"], alternative="less")
    assert (r["n_yes"], r["n_no"], r["cells"]) == (60, 60, 12)
    assert -60 < r["effect"] < -40
    assert r["ci_low"] < r["effect"] < r["ci_high"] < 0
    assert r["p"] < 0.01
    # the other direction is not supported
    assert features.compare(_cells(-50), "f", "days", ["cell"], alternative="greater")["p"] > 0.9


def test_compare_without_an_effect_gives_a_large_p_and_an_interval_around_zero():
    r = features.compare(_cells(0), "f", "days", ["cell"], alternative="two-sided")
    assert r["ci_low"] <= 0 <= r["ci_high"]
    assert r["p"] > 0.2


def test_compare_is_reproducible():
    a = features.compare(_cells(-20), "f", "days", ["cell"])
    assert a == features.compare(_cells(-20), "f", "days", ["cell"])


def test_a_feature_that_only_marks_cheap_cells_is_not_an_effect():
    # every listing with the feature sits in a cheap cell: no cell holds both, nothing to compare
    rows = [{"cell": c, "f": c < 6, "days": 100 * c + i} for c in range(12) for i in range(10)]
    r = features.compare(rows, "f", "days", ["cell"])
    assert (r["n_yes"], r["n_no"], r["cells"], r["effect"], r["p"]) == (0, 0, 0, None, None)


def test_small_groups_keep_only_their_n():
    rows = [{"cell": c, "f": c == 0 and i < 3, "days": 100 * c + i}
            for c in range(12) for i in range(10)]  # fmt: skip
    r = features.compare(rows, "f", "days", ["cell"])
    assert (r["n_yes"], r["n_no"], r["cells"]) == (3, 7, 1)
    assert (r["effect"], r["ci_low"], r["ci_high"], r["p"]) == (None, None, None, None)
    assert r["median_yes"] is None


def test_unknown_feature_values_are_left_out():
    rows = _cells(-50)
    rows[0]["f"] = None
    assert features.compare(rows, "f", "days", ["cell"])["n_yes"] == 59


def test_holm_adjusts_and_keeps_the_order():
    assert features.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert features.holm([0.5, 0.001]) == pytest.approx([0.5, 0.002])
    assert features.holm([None, 0.02, 0.01]) == [None, pytest.approx(0.02), pytest.approx(0.02)]
    assert features.holm([]) == []


def test_win_share_at_given_days_with_and_without_the_feature():
    rows = [{"f": True, "days": d} for d in (50, 90, 150, 400, 800)] + [
        {"f": False, "days": d} for d in (200, 300, 500, 700, 900, 1000)
    ]
    yes, no = features.win_share(rows, "f", "days", (90, 180, 365, 730))
    assert yes == {"value": True, "n": 5, "le_90": 0.4, "le_180": 0.6, "le_365": 0.6,
                   "le_730": 0.8}  # fmt: skip
    assert no == {"value": False, "n": 6, "le_90": 0, "le_180": 0, "le_365": 0.3333,
                  "le_730": 0.6667}  # fmt: skip
    (few,) = features.win_share(rows[:3], "f", "days", (90,))
    assert few == {"value": True, "n": 3, "le_90": None}


def test_tail_share_compares_a_feature_in_the_cheapest_tenth_with_its_share_overall():
    rows = [{"r": float(i), "f": i < 10} for i in range(100)]  # the feature is the cheap tail
    t = features.tail_share(rows, "f", "r", q=0.1)
    assert (t["n"], t["tail_n"], t["share_all"], t["share_tail"]) == (100, 10, 0.1, 1)


# --- confirmatory list and archive/BF checks ---------------------------------------------------


def test_confirm_list_matches_the_preregistration_file():
    text = (ROOT / "docs/reports/history-analysis/d-hypotheses.md").read_text(encoding="utf-8")
    listed = set(re.findall(r"^\| (H\d+[a-z]?|S\d+|N\d+) \|", text, re.M))
    coded = {h["id"] for h in features.CONFIRM}
    assert coded == {i for i in listed if not i.startswith(("H4", "H5"))}
    assert {h["family"] for h in features.CONFIRM} <= {"seed", "S", "N"}
    assert sum(h["family"] == "N" for h in features.CONFIRM) <= 10


def test_archive_rows_become_features_and_stay_before_2026():
    rows = [
        {"objekt_nr": "0001-0001-0001", "area": "Provberget", "type": "Ett rum med pentry",
         "floor": "0", "move_in": "2015-08-10", "published": "2015-07-01",
         "deadline": "2015-07-02", "first_seen": "2015-07-01", "last_top_days": "300"},
        {"objekt_nr": "0001-0001-0002", "area": "Provberget", "type": "Ett rum med pentry",
         "floor": "", "move_in": "2026-08-10", "published": "", "deadline": "",
         "first_seen": "2026-07-01", "last_top_days": "300"},
        {"objekt_nr": "0001-0001-0003", "area": "Provberget", "type": "Rum i korridor",
         "floor": "3", "move_in": "2015-09-01", "published": "", "deadline": "",
         "first_seen": "2015-07-01", "last_top_days": ""},
    ]  # fmt: skip
    (a,) = features.archive_rows(rows)
    assert (a["type"], a["year"], a["ground"], a["final_days"]) == (
        "1 rum & pentry",
        2015,
        True,
        300,
    )
    assert (a["move_in_lead"], a["open_1"]) == (39, True)


def test_bf_rows_mark_ground_floors():
    rows = [
        {"let_year": 2020, "kommun": "Stockholm", "stadsdel": "Provby", "rooms": "1",
         "type": "Hyresrätt", "floor": "BV", "queue_years": 9.5},
        {"let_year": 2009, "kommun": "Stockholm", "stadsdel": "Provby", "rooms": "1",
         "type": "Hyresrätt", "floor": "2", "queue_years": 9.5},
    ]  # fmt: skip
    (b,) = features.bf_rows(rows)
    assert (b["ground"], b["years"]) == (True, 9.5)


# --- build: the d_* tables ---------------------------------------------------------------------

AREAS = (("Provberget", 59.35, 18.07), ("Testvik", 59.30, 18.00), ("Exempelholm", 59.40, 17.95))


def make_feature_stats(root: pathlib.Path) -> pathlib.Path:
    """Made-up sssb-stats with feature fields: studios on the ground floor take fewer days."""
    d = root / "data" / "listings"
    d.mkdir(parents=True)
    n = 0
    for a, (area, lat, lon) in enumerate(AREAS):
        for month, (pub, deadline, move_in) in enumerate(
            [
                ("2026-09-07", "2026-09-10T10:00", "2026-10-01"),
                ("2026-10-05", "2026-10-06T16:00", "2026-10-10"),
            ]  # fmt: skip
        ):
            for typ in ("1 rum & pentry", "Rum i korridor"):
                for i in range(24):
                    n += 1
                    objekt = f"{9000 + a:04d}-{month:04d}-{n:03d}"
                    ground = i % 3 == 0
                    days = 300 + 100 * a + 50 * month + (i * 7) % 40 - (120 if ground else 0)
                    doc = {
                        "key": f"{objekt}__{pub}", "objektNr": objekt, "publiceratDatum": pub,
                        "omrade": area, "typ": typ, "typOvergripande": "Studentrum",
                        "adress": f"Provgatan {a} / {i:04d}", "deadline": deadline,
                        "slutresultat": {"antal_sokande": 3 + i % 5, "kodagar": days,
                                         "ts": deadline + ":00+02:00"},
                        "bokadStatus": "Denna bostad har bokats av 3 personer, varav den med "
                                       f"flest ködagar just nu har {days - (i % 4 == 0)} ködagar.",
                        "vaning": "Bottenvåning" if ground else str(1 + i % 5),
                        "hiss": "Ja" if i % 2 else "Nej", "hyra": f"4\xa0{100 + i:03d}",
                        "yta": 20 + i % 6, "inflyttningDatum": move_in,
                        "publiceringstexter": TEXT if i % 4 == 1 else "",
                        "bildFiler": [{"fil": "x.jpg", "text": None}],
                        "lat": lat, "lon": lon,
                    }  # fmt: skip
                    (d / f"{objekt}__{pub}.json").write_text(json.dumps(doc), encoding="utf-8")
    return root


@pytest.fixture
def dworld(world, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(features, "PERM_REPS", 200)  # fast; the full counts are for the report
    monkeypatch.setattr(features, "BOOT_REPS", 100)
    return {**world, "sssb_stats": make_feature_stats(tmp_path / "fstats")}


def test_build_writes_explore_tables_but_no_confirm_tables_by_default(dworld, tmp_path):
    out = tmp_path / "out"
    done = build_report.build(out=out, figures=False, **dworld)
    assert {"d_split", "d_explore", "d_win_share", "d_tail", "d_cluster_90",
            "d_relisting", "d_status_lower", "d_area_distance"} <= set(done["tables"])  # fmt: skip
    assert not any(t.startswith("d_confirm") for t in done["tables"])
    assert not (out / "tables" / "d_confirm.csv").exists()
    split = table(out, "d_split")
    assert {r["set"] for r in split} == {"explore", "confirm"}
    units = sum(int(r["units"]) for r in split if r["type"] == "Alla")
    assert units == 3 * 2 * 2 * 24
    explore = table(out, "d_explore")
    assert {r["set"] for r in explore} == {"explore"}
    ground = [r for r in explore if r["population"] == "1 rum & pentry" and r["feature"] == "ground"
              and r["outcome"] == "days"]  # fmt: skip
    (g,) = ground
    assert float(g["effect"]) < -60


def test_build_with_confirm_runs_the_preregistered_list_once(dworld, tmp_path):
    out = tmp_path / "out"
    build_report.build(out=out, figures=False, confirm=True, **dworld)
    rows = table(out, "d_confirm")
    assert {r["id"] for r in rows} == {h["id"] for h in features.CONFIRM}
    h1 = [r for r in rows if r["id"] == "H1"][0]
    assert h1["set"] == "confirm"
    assert float(h1["effect"]) < 0
    assert h1["verdict"] == "seen before"  # its deciding tests are S1–S5
    assert (h1["p_holm"], h1["family"]) == ("", "seed")
    for r in rows:
        if r["family"] in ("S", "N"):
            assert r["verdict"] in ("confirmed", "not confirmed", "not testable"), r["id"]
    nulls = table(out, "d_confirm_nulls")
    assert {r["id"][:2] for r in nulls} == {"H4", "H5"}


def test_no_d_table_names_a_unit_an_address_or_a_key(dworld, tmp_path):
    out = tmp_path / "out"
    build_report.build(out=out, figures=False, confirm=True, **dworld)
    for path in sorted((out / "tables").glob("d_*.csv")):
        text = path.read_text(encoding="utf-8")
        header = text.splitlines()[0].split(",")
        assert not {"objekt_nr", "key", "address", "adress", "building"} & set(header), path.name
        assert not re.search(r"\d{4}-\d{4}-\d{3}", text), path.name
        assert "Provgatan" not in text, path.name


def test_d_figures_are_drawn_from_the_confirm_tables_and_state_n(dworld, tmp_path):
    pytest.importorskip("matplotlib")
    out = tmp_path / "out"
    done = build_report.build(out=out, confirm=True, **dworld)
    assert {"d_ground_floor", "d_confirm"} <= set(done["figures"])
    for name in ("d_ground_floor", "d_confirm"):
        assert "n = " in (out / "figures" / f"{name}.svg").read_text(encoding="utf-8")


def test_without_confirm_no_d_figure_is_drawn(dworld, tmp_path):
    pytest.importorskip("matplotlib")
    done = build_report.build(out=tmp_path / "out", **dworld)
    assert not {"d_ground_floor", "d_confirm"} & set(done["figures"])
