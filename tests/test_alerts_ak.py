"""M9: Akademisk kvart rules (Simon, 2026-12-20), alert wording, dedupe and the digest section."""

import sqlite3
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from housing_watch.ak import AD_PREFIX, AkAd, AkRef
from housing_watch.alerts import (
    ak_alerted,
    ak_fact_key,
    ak_listing_alerts,
    build_digest,
    dispatch,
    open_state,
)
from housing_watch.config import QueueDays, load_config
from housing_watch.history import ak_record, open_db
from housing_watch.rules import ak_classify

CFG = load_config(Path(__file__).parent.parent / "config.yaml")
NOW = datetime(2026, 12, 20, 12, 7, tzinfo=UTC)
LASTMOD = datetime(2026, 12, 20, 10, 47, 57, 819000, tzinfo=UTC)
QUEUE = QueueDays(base=100, base_date=date(2026, 12, 1), until=date(2027, 6, 1))


def make_ad(i: str = "a1", **kw) -> AkAd:
    base = dict(
        id=f"0000000{i}-aaaa",
        lastmod=LASTMOD,
        street="Testgatan 1",
        town="Stockholm",
        area="Stockholm",
        housing="apartment",
        contract="second_hand",
        rooms=1,
        size_m2=20,
        rent=5500,
        move_in=date(2027, 5, 1),
        move_out=date(2027, 9, 30),
        union=False,
        status=0,
        seen_at=NOW,
    )
    return AkAd(**{**base, **kw})


# --- rules ---
def test_a_whole_one_room_flat_in_scope_fits():
    v = ak_classify(make_ad(), CFG)
    assert (v.kind, v.place, v.window, v.over_budget) == ("flat", "in", "in", False)
    assert v.alert


@pytest.mark.parametrize(
    "kw, why",
    [
        ({"housing": "room", "contract": "inherent"}, "lodging in someone's home"),
        ({"housing": "room", "contract": "first_hand"}, "a room, not a sublet"),
        ({"housing": "room", "rooms": 2}, "a room ad with 2 rooms"),
        ({"housing": "rental-part"}, "Uthyrningsdel"),
        ({"housing": "corridor"}, "unknown kind"),
        ({"rooms": 2}, "bigger flat"),
        ({"town": "Täby", "area": "Täby"}, "other municipality"),
        ({"town": "Älta", "area": "Nacka"}, "other municipality, by area"),
        ({"move_in": date(2026, 12, 31)}, "before short_stay.move_in_from"),
        ({"move_in": date(2027, 11, 1)}, "after the window"),
        ({"rent": 7001}, "over rent.stretch"),
        ({"status": 1}, "not a live ad"),
    ],
)
def test_digest_only(kw, why):
    assert not ak_classify(make_ad(**kw), CFG).alert, why


def test_window_edges_and_any_length():
    assert ak_classify(make_ad(move_in=date(2027, 1, 1)), CFG).alert  # a short stay
    assert ak_classify(make_ad(move_in=date(2027, 4, 1)), CFG).alert
    assert ak_classify(make_ad(move_in=date(2027, 10, 31)), CFG).alert
    assert ak_classify(make_ad(move_out=None), CFG).alert  # open-ended
    assert ak_classify(make_ad(move_out=date(2027, 7, 31)), CFG).alert  # 3 months


def test_stretch_band_fits_over_budget():
    assert not ak_classify(make_ad(rent=6000), CFG).over_budget
    v = ak_classify(make_ad(rent=6001), CFG)
    assert v.alert and v.over_budget
    assert ak_classify(make_ad(rent=7000), CFG).alert


def test_lodger_in_a_whole_flat_counts_as_a_flat():
    """Simon's rule is the housing form ("Boendeform: Lägenhet"), whatever the contract type."""
    assert ak_classify(make_ad(contract="inherent"), CFG).alert


def test_place_by_postal_town_or_area():
    assert ak_classify(make_ad(town="Johanneshov", area="Skarpnäck"), CFG).place == "in"
    assert ak_classify(make_ad(town="Solna", area="Solna"), CFG).place == "in"
    assert ak_classify(make_ad(town="Sundbyberg", area=""), CFG).place == "in"
    assert ak_classify(make_ad(town="Bromma", area="Bromma"), CFG).place == "in"
    assert ak_classify(make_ad(town="Tullinge", area="Botkyrka"), CFG).place == "out"
    v = ak_classify(make_ad(town="Nowhereby", area="Nowhere"), CFG)
    assert v.place == "unknown" and v.alert  # missing a flat costs more than one extra ping


# --- alerts ---
def test_new_alert_wording():
    a = ak_listing_alerts([make_ad()], CFG, frozenset())
    assert len(a) == 1
    a = a[0]
    assert a.kind == "new" and a.priority == "high"
    assert a.listing_id == "ak:0000000a1-aaaa"
    assert a.state_key == ak_fact_key(make_ad())
    assert "Testgatan" not in a.state_key  # facts only
    assert a.title == "AK · New: Stockholm, 5,500 kr, 20 m²"
    assert a.body.splitlines() == [
        "Testgatan 1, Stockholm · Andrahand, 1 room",
        "Move-in 2027-05-01 – move-out 2027-09-30",
    ]
    assert a.url == AD_PREFIX + "0000000a1-aaaa"


def test_alert_tags_and_lines():
    a = ak_listing_alerts(
        [
            make_ad(
                rent=6500,
                town="Nowhereby",
                area="Nowhere",
                move_out=None,
                union=True,
                contract="inherent",
            )
        ],
        CFG,
        frozenset(),
    )[0]
    assert a.title == "AK · New: Nowhereby, 6,500 kr, 20 m² · over budget · check area"
    assert a.body.splitlines() == [
        "Testgatan 1, Nowhereby (Nowhere) · Inneboende, 1 room",
        "Move-in 2027-05-01 – no move-out date",
        "Kårmedlemskap krävs",
    ]


def test_a_changed_ad_says_changed():
    ad = make_ad()
    a = ak_listing_alerts([ad], CFG, frozenset({"ak:" + ad.id}))[0]
    assert a.title.startswith("AK · Changed: ")


def test_only_fitting_ads_alert():
    ads = [
        make_ad("a1"),
        make_ad("a2", housing="room", contract="inherent"),
        make_ad("a3", rent=9000),
    ]
    assert [a.listing_id for a in ak_listing_alerts(ads, CFG, frozenset())] == ["ak:0000000a1-aaaa"]


def test_dedupe_on_ad_and_its_facts(tmp_path):
    """Simon, 2026-12-20: ping again only when a fact changes, not on a republish."""
    state = open_state(tmp_path / "state.db")
    sent = []
    ad = make_ad()
    dispatch(state, ak_listing_alerts([ad], CFG, ak_ids(state)), sent.append, NOW)
    dispatch(state, ak_listing_alerts([ad], CFG, ak_ids(state)), sent.append, NOW)
    assert len(sent) == 1  # unchanged: never again
    assert ak_alerted(state) == frozenset({("ak:" + ad.id, ak_fact_key(ad))})
    republished = replace(ad, lastmod=LASTMOD + timedelta(days=1))
    dispatch(state, ak_listing_alerts([republished], CFG, ak_ids(state)), sent.append, NOW)
    assert len(sent) == 1  # a new lastmod alone: quiet
    for change in (
        {"rent": 5000},
        {"move_in": date(2027, 6, 1)},
        {"move_out": None},
        {"size_m2": 25},
        {"union": True},
        {"contract": "inherent"},
        {"town": "Bromma", "area": "Bromma"},
    ):
        later = replace(republished, **change)
        dispatch(state, ak_listing_alerts([later], CFG, ak_ids(state)), sent.append, NOW)
        assert sent[-1].title.startswith("AK · Changed: "), change
    assert len(sent) == 8


def ak_ids(state: sqlite3.Connection) -> frozenset[str]:
    return frozenset(i for i, _ in ak_alerted(state))


# --- digest ---
def _ref(ad: AkAd) -> AkRef:
    return AkRef(id=ad.id, url=AD_PREFIX + ad.id, lastmod=ad.lastmod)


def test_digest_section_lists_by_postal_town_never_the_street(tmp_path):
    hist = open_db(tmp_path / "history.sqlite")
    ads = [
        make_ad("a1"),
        make_ad(
            "a2",
            housing="room",
            contract="inherent",
            town="Älta",
            area="Nacka",
            rent=3800,
            move_out=None,
        ),
        make_ad("a3", rooms=2, rent=6800, union=True),
        make_ad("a4", rent=11000),
    ]
    week_end = datetime(2026, 12, 20, 16, 30, tzinfo=UTC)  # Sunday 17:30 Stockholm
    seen = week_end - timedelta(days=2)
    ads = [replace(a, seen_at=seen) for a in ads]
    ak_record(hist, [_ref(a) for a in ads], ads, seen)
    d = build_digest(hist, CFG, QUEUE, frozenset(), week_end)
    s = next(s for s in d.sections if s.name == "AK")
    assert s.head == ("AK: 4 seen, 1 fit, 1 over stretch rent (not listed)",)
    assert [r.text for r in s.rows] == [
        "AK Stockholm, Lägenhet, 1 room, 20 m², 5,500 kr · 2027-05-01 – 2027-09-30 · new, fits",
        "AK Stockholm, Lägenhet, 2 rooms, 20 m², 6,800 kr · 2027-05-01 – 2027-09-30 · new,"
        " bigger flat, over budget, Kårmedlemskap krävs",
        "AK Älta (Nacka), Rum, 1 room, 20 m², 3,800 kr · 2027-05-01 – open-ended · new,"
        " not a whole flat, outside the area",
    ]
    assert [r.text for r in s.counted] == [
        "over stretch rent: AK Stockholm, Lägenhet, 1 room, 20 m², 11,000 kr"
        " · 2027-05-01 – 2027-09-30 · new"
    ]
    assert all(r.url.startswith(AD_PREFIX) for r in s.rows + s.counted)
    assert "Testgatan" not in d.body and "Testgatan" not in d.title
    assert d.title.endswith(" · AK 4 seen, 1 fit")


def test_no_ak_section_without_ads(tmp_path):
    hist = open_db(tmp_path / "history.sqlite")
    d = build_digest(hist, CFG, QUEUE, frozenset(), NOW)
    assert "AK" not in [s.name for s in d.sections]


# --- short stays (Simon, 2026-12-25) ---
def test_a_sublet_room_fits_from_january():
    v = ak_classify(make_ad(housing="room", move_in=date(2027, 2, 1)), CFG)
    assert v.kind == "room" and v.alert
    far = make_ad(housing="room", town="T\u00e4by", area="T\u00e4by")
    assert not ak_classify(far, CFG).alert
    assert not ak_classify(make_ad(housing="room", rent=7001), CFG).alert


def test_push_says_room_and_shows_toilet_and_kitchen():
    ad = make_ad(housing="room", toilet="Delat", kitchen="Delat")
    a = ak_listing_alerts([ad], CFG, frozenset())[0]
    assert a.title == "AK · New: Stockholm, 5,500 kr, 20 m² · room · shared toilet"
    assert "Toilet: shared · kitchen: shared" in a.body.splitlines()
    own = ak_listing_alerts([make_ad(toilet="Eget", kitchen="Eget")], CFG, frozenset())[0]
    assert own.title == "AK · New: Stockholm, 5,500 kr, 20 m²"
    assert "Toilet: own · kitchen: own" in own.body.splitlines()


def test_missing_or_odd_facilities():
    a = ak_listing_alerts([make_ad(housing="room")], CFG, frozenset())[0]
    assert a.title.endswith("· room · check toilet")
    odd = ak_listing_alerts([make_ad(toilet="Annat", kitchen="")], CFG, frozenset())[0]
    assert "Toilet: Annat · kitchen: not stated" in odd.body.splitlines()


def test_facilities_do_not_change_the_fact_key():
    """History doesn't store them, and pick_ak recomputes the key from history."""
    assert ak_fact_key(make_ad(toilet="Delat", kitchen="Eget")) == ak_fact_key(make_ad())
