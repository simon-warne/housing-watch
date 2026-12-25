"""M10: the facts behind a room brief (made-up queue days, destinations and notes)."""

import http.client
import io
import json
import re
import urllib.parse
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from housing_watch import room, sssb
from housing_watch.history import open_db, record
from housing_watch.room import Contract, contract, parse_notes
from housing_watch.sssb import Detail
from tests.test_alerts import fixture_listings

FIX = Path(__file__).parent / "fixtures"
BODY = (FIX / "2026-12-24-detail-notes-2118-0405-003.jsonp").read_text(encoding="utf-8")
FORUM = "2118-0405-003"
REFID = "abc123"
LINK = f"https://minasidor.sssb.se/lediga-bostader/lagenhet/?refid={REFID}"
NOW = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)
SECRETS = {"QUEUE_DAYS": "4711@2026-12-24", "QUEUE_DAYS_UNTIL": "2027-12-31"}  # made up
PLACES = {
    "arrive_by": "08:45",
    "destinations": [{"name": "Hemligskolan", "lat": 59.1, "lon": 18.1}],
}


def forum(**kw):
    base = next(x for x in fixture_listings(NOW) if x.area == "Forum")
    new = dict(
        id=FORUM,
        address="Körsbärsvägen 4 B / 1201",
        rent=4824,
        floor=2,
        flags=("10 mån hyra", "Elström ingår", "Max 4 år"),
        move_in=date(2027, 1, 16),
        top_days=419,
        applicants=8,
        detail_url=LINK,
    )
    return replace(base, **(new | kw))


def seen(db, listings, at):
    """One run of the watch at `at`."""
    conn = open_db(db)
    record(conn, [replace(x, seen_at=at) for x in listings], {}, at)
    conn.close()


class Sssb:
    def __init__(self, body=BODY, fail=None):
        self.urls, self.body, self.fail = [], body, fail

    def __call__(self, url):
        self.urls.append(url)
        if self.fail:
            raise self.fail
        return self.body


class Sl:
    """Made-up answers in the shape of SL's stop-finder and trips."""

    def __init__(self, street="Körsbärsvägen", number="4B", town="Stockholm", fail=False):
        self.urls, self.fail = [], fail
        self.place = {"streetName": street, "buildingNumber": number, "parent": {"name": town}}

    def __call__(self, url):
        self.urls.append(url)
        if self.fail:
            raise OSError("SL down")
        if "/stop-finder?" in url:
            other = {"type": "street", "streetName": None}
            loc = {"type": "singlehouse", "coord": [59.3, 18.0]} | self.place
            return json.dumps({"locations": [other, loc]})

        def leg(minutes, kind, line=None):
            t = {"product": {"name": kind}} | ({"disassembledName": line} if line else {})
            return {"duration": minutes * 60, "transportation": t}

        slow = {"tripDuration": 1500, "interchanges": 0, "legs": [leg(25, "footpath")]}
        fast = {
            "tripDuration": 780,
            "interchanges": 1,
            "legs": [
                leg(3, "footpath"),
                leg(1, "footpath"),
                leg(6, "Metro", "14"),
                leg(3, "footpath"),
            ],
        }
        return json.dumps({"journeys": [slow, fast]})


@pytest.fixture
def world(tmp_path):
    """Runs room.main against temporary folders; `go.facts` is the JSON it wrote."""
    db = tmp_path / "history.sqlite"
    seen(db, [forum()], NOW - timedelta(days=9))
    home = tmp_path / "rooms"
    home.mkdir()
    (home / "settings.json").write_text(json.dumps(PLACES), encoding="utf-8")

    def go(target=FORUM, *, get=None, sl=None, now=NOW, env=SECRETS):
        out = io.StringIO()
        go.sssb, go.sl = get or Sssb(), sl or Sl()
        go.code = room.main(
            [target, "--home", str(home), "--cache", str(tmp_path / "cache")]
            + ["--history", str(db), "--secrets-from-env"],
            env=env,
            get=go.sssb,
            sl_get=go.sl,
            now=now,
            stdout=out,
            pause=lambda s: None,
        )
        go.out = out.getvalue()
        path = Path(go.out.strip())
        go.facts = json.loads(path.read_text(encoding="utf-8")) if go.code == 0 else None
        return go.facts

    go.db, go.home = db, home
    return go


# --- the link or number Simon gives ---
def test_target_link_or_number():
    assert room.parse_target(LINK) == (None, REFID)
    assert room.parse_target(LINK.replace("https", "http")) == (None, REFID)
    assert room.parse_target(f" {FORUM} ") == (FORUM, None)


@pytest.mark.parametrize(
    "bad",
    [
        "https://bostad.stockholm.se/bostad/202619949/",
        "https://minasidor.sssb.se.evil.example/?refid=abc",
        "https://minasidor.sssb.se/lediga-bostader/",
        LINK + "%26widgets",
        "Forum 1201",
        "",
    ],
)
def test_target_refuses_anything_else(bad):
    with pytest.raises(ValueError):
        room.parse_target(bad)


# --- contract type from SSSB's notes ---
WAIVER = "Du behöver signera ett avstående från besittningsskydd i samband med signeringen."


@pytest.mark.parametrize(
    ("notes", "flags", "want"),
    [
        ([], (), Contract.STANDARD),
        ([("Bredband ingår", "Bredband ingår i den angivna hyran.")], (), Contract.STANDARD),
        ([("Hiss", "Hissen går till våning 3.")], ("10 mån hyra",), Contract.STANDARD),
        ([("Viktigt", "Du kan bo max 4 år. " + WAIVER)], ("Max 4 år",), Contract.NO_RIGHT),
        ([("Viktigt", "Du kan behöva flytta tidigare. " + WAIVER)], (), Contract.LEAVE_EARLY),
        ([("Avtal", "Detta är ett tidsbestämt hyresavtal. " + WAIVER)], (), Contract.FIXED),
        # Worst case wins when two notes differ.
        ([("a", WAIVER), ("b", "Du kan behöva flytta. " + WAIVER)], (), Contract.LEAVE_EARLY),
        # A clause isn't hidden by an odd note beside it (facts() flags the odd one).
        ([("a", WAIVER), ("", "Plan 5 har balkong.")], (), Contract.NO_RIGHT),
        # Never guessed: text or flags that hint at a special contract but aren't recognised.
        (None, (), Contract.UNKNOWN),
        ([], ("Max 4 år",), Contract.UNKNOWN),
        ([("Viktigt att ta del av innan du bokar", "Något nytt.")], (), Contract.UNKNOWN),
        ([("Important to read", "A waiver of security of tenure.")], (), Contract.UNKNOWN),
        ([("Koncept", "Du behöver signera ett tilläggsavtal.")], (), Contract.UNKNOWN),
        # From the review: anything that isn't a known harmless note is unknown, never standard.
        ([("", "Vi planerar att stambyta huset. Du kan behöva flytta ut.")], (), Contract.UNKNOWN),
        ([("Info", "Hyresavtalet upphör 2027-08-31.")], (), Contract.UNKNOWN),
        ([("Korttidskontrakt", "Se vår webb.")], (), Contract.UNKNOWN),
        ([("Hiss", "Ja. Du kan bo här i högst 4 år.")], (), Contract.UNKNOWN),
        ([], ("Max 12 mån",), Contract.UNKNOWN),
        ([], ("Något nytt",), Contract.UNKNOWN),
        ([("Hiss", "Ja. " + WAIVER)], (), Contract.NO_RIGHT),
        # Notes without a heading are known by how they start.
        ([("", "Med reservation för avvikelser avseende mått.")], (), Contract.STANDARD),
        ([("", "Med reservation för avvikelser. " + WAIVER)], (), Contract.NO_RIGHT),
        ([("a", "Du kan behöva lämna bostaden tidigare. " + WAIVER)], (), Contract.LEAVE_EARLY),
        ([("a", WAIVER + " Läs under Vi renoverar på X.")], (), Contract.LEAVE_EARLY),
    ],
)
def test_contract(notes, flags, want):
    assert contract(notes, flags) == want


def test_notes_from_html():
    html = (
        '<div class="P"><h4>Hiss</h4>Ja &amp; nej.<br /><h4>Mer</h4>Se '
        '<a href="https://www.sssb.se/x/">x</a>.</div>\n<div class="P"><h4>Sist</h4>Slut</div>'
    )
    assert parse_notes(html) == [("Hiss", "Ja & nej."), ("Mer", "Se x."), ("Sist", "Slut")]
    assert parse_notes("") == [] and parse_notes(None) is None
    assert parse_notes("<div>Utan rubrik</div>") == [("", "Utan rubrik")]


def test_a_note_without_a_heading_is_a_note_of_its_own():
    notes = parse_notes("<div><h4>Hiss</h4>Ja.</div><div>Något helt nytt.</div>")
    assert notes == [("Hiss", "Ja."), ("", "Något helt nytt.")]
    assert contract(notes, ()) == Contract.UNKNOWN


@pytest.mark.parametrize(
    "html",
    [
        f"<div>{WAIVER}</div><div><h4>Hiss</h4>Ja.</div>",
        f"<div><h4>Hiss</h4>Ja.</div><div>{WAIVER}</div>",
        f"<div><h4>Hiss</h4>Ja.<div>Mer</div>{WAIVER}</div>",
        f"<div><h4>Hiss</h4>Ja.</div><h3>Avtal</h3>{WAIVER}",
    ],
)
def test_a_waiver_is_found_wherever_it_stands(html):
    assert WAIVER in " ".join(t for _, t in parse_notes(html))
    assert contract(parse_notes(html), ()) == Contract.NO_RIGHT


# --- rent ---
def test_yearly_rent():
    assert room.yearly_rent(4824, ("10 mån hyra",)) == {
        "per_month": 4824,
        "months_charged": 10,
        "per_year": 48240,
        "average_per_month": 4020,
    }
    assert room.yearly_rent(7045, ())["average_per_month"] == 7045


# --- the whole run ---
def test_facts(world):
    f = world()
    assert world.code == 0
    assert f["listing"]["area"] == "Forum" and f["listing"]["floor"] == 2 and f["open"]
    assert f["contract"]["kind"] == "may have to leave early"
    assert "renovera och stambyta" in f["contract"]["notes"][0]["text"]
    assert f["contract"]["read_at"].startswith("2026-12-24")
    assert f["rent"]["average_per_month"] == 4020
    q = f["queue"]
    assert (q["top_days"], q["applicants"], q["my_days"]) == (419, 8, 4711)
    assert q["status"] == "winnable" and q["deadline"].startswith("2027-01-04T16:00")
    assert f["fit"]["move_in_in_window"] is False and f["fit"]["rent_within_max"] is True
    assert f["travel"]["to"]["Hemligskolan"] == {
        "minutes": 13,
        "changes": 1,
        "route": "walk 4 · Metro 14 6 · walk 3",
    }
    assert f["links"]["listing"] == LINK
    assert f["links"]["room_plan"].startswith("https://sssb.bim.cloud/")
    assert f["links"]["floor_plan"].startswith("https://minasidor.sssb.se/spin/?id=212190&idHash=")


def test_one_request_with_the_two_extra_widgets(world):
    world()
    (url,) = world.sssb.urls
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    assert url.startswith(sssb.WIDGETS) and q["refid"] == [REFID]
    assert {"objektpubliceringstexter", "objektdokument", "objektintresse"} <= set(q["widgets[]"])


def test_the_watch_asks_for_the_notes_but_not_the_documents():
    assert sssb.detail_url(forum()).count("widgets") == 1 + 4  # the path, then four
    assert "objektdokument" not in sssb.detail_url(forum())


def test_link_finds_the_room_by_the_answer(world):
    fresh = LINK.replace(REFID, "f00")  # SSSB makes a new refid on every fetch
    assert world(fresh)["listing"]["id"] == FORUM


def test_floor_plans_are_linked_never_fetched(world):
    world()
    assert not [u for u in world.sssb.urls + world.sl.urls if "bim.cloud" in u or "/spin/" in u]


def test_sl_get_only_reaches_sl():
    for url in ("https://sssb.bim.cloud/x", "https://journeyplanner.integration.sl.se.evil.x/v2/"):
        with pytest.raises(ValueError):
            room.sl_get(url, opener=None)


# --- at most one SSSB request per 30 minutes ---
def test_second_run_uses_the_cache(world):
    world()
    f = world(now=NOW + timedelta(minutes=29))
    assert world.sssb.urls == [] and f["contract"]["kind"] == "may have to leave early"
    world(now=NOW + timedelta(minutes=30))
    assert len(world.sssb.urls) == 1


def test_another_room_has_to_wait(world):
    world()
    seen(world.db, [forum(), forum(id="2118-0406-015", detail_url=LINK + "0")], NOW)
    f = world("2118-0406-015", now=NOW + timedelta(minutes=10))
    assert world.sssb.urls == []
    assert f["contract"]["kind"] == "unknown"
    assert any("10:30" in u for u in f["unknown"])  # Stockholm time of the next allowed read


def test_unknown_link_while_waiting_is_an_error(world):
    world()
    world(LINK.replace(REFID, "f00"), now=NOW + timedelta(minutes=10))
    assert world.code == 1 and "10:30" in world.out


def test_a_failed_request_also_counts(world):
    f = world(get=Sssb(fail=OSError("timeout")))
    assert len(world.sssb.urls) == 1 and f["contract"]["kind"] == "unknown"
    world(now=NOW + timedelta(minutes=5))
    assert world.sssb.urls == []


def busy(world, at):
    """Another room is read at `at`, so the next 30 minutes are closed."""
    seen(world.db, [forum(), forum(id="2118-0406-015", detail_url=LINK + "0")], at)
    other = BODY.replace(FORUM, "2118-0406-015")
    world("2118-0406-015", now=at, get=Sssb(body=other))
    assert len(world.sssb.urls) == 1


def test_an_old_answer_never_hides_newer_queue_figures(world):
    world()
    later = NOW + timedelta(days=9)
    busy(world, later)
    seen(world.db, [forum(top_days=9000, applicants=40)], later + timedelta(minutes=5))
    f = world(now=later + timedelta(minutes=10))
    q = f["queue"]
    assert world.sssb.urls == [] and (q["top_days"], q["applicants"]) == (9000, 40)
    assert q["status"] == "behind" and q["deadline"] is None
    assert q["read_at"].startswith("2027-01-02")
    assert f["contract"]["kind"] == "may have to leave early"  # same listing period, but dated
    assert any("2026-12-24" in u for u in f["unknown"]) and any(
        "deadline" in u for u in f["unknown"]
    )


def test_a_relisted_room_forgets_the_old_notes(world):
    clean = re.sub(
        r'"objektpubliceringstexter"\s*:\s*"(?:[^"\\]|\\.)*"', '"objektpubliceringstexter":""', BODY
    )
    seen(world.db, [forum(flags=())], NOW - timedelta(hours=2))
    assert world(get=Sssb(body=clean))["contract"]["kind"] == "standard"
    seen(world.db, [forum(id="1-1")], NOW + timedelta(days=1))
    seen(world.db, [forum(flags=())], NOW + timedelta(days=30))
    f = world(now=NOW + timedelta(days=30, hours=1), get=Sssb(fail=OSError("down")))
    assert f["contract"]["kind"] == "unknown" and f["contract"]["notes"] == []


def test_the_watch_deadline_is_used_when_sssb_is_not_read(world):
    conn = open_db(world.db)
    dl = Detail(datetime(2027, 1, 4, 15, 0, tzinfo=UTC), 8, 419)
    record(conn, [replace(forum(), seen_at=NOW)], {FORUM: dl}, NOW)
    conn.close()
    f = world(get=Sssb(fail=OSError("down")))
    assert f["queue"]["deadline"].startswith("2027-01-04T16:00")


def test_an_old_history_is_said(world):
    seen(world.db, [forum()], NOW - timedelta(minutes=20))
    seen(world.db, [forum(top_days=420)], NOW - timedelta(minutes=10))
    assert not any("history" in u for u in world()["unknown"])
    f = world(now=NOW + timedelta(days=8))
    assert any("history" in u for u in f["unknown"])


def test_two_runs_at_once_make_one_request(tmp_path):
    first = room.DetailReader(tmp_path, Sssb(), NOW)
    nested = Sssb()

    def slow(url):
        room.DetailReader(tmp_path, nested, NOW).read(FORUM, "x1")
        return BODY

    first.get = slow
    first.read(FORUM, "x2")
    assert nested.urls == []


def test_a_broken_clock_or_cache_file_is_survived(world, tmp_path):
    world()
    (tmp_path / "cache" / "last-sssb-request").write_text("", encoding="utf-8")
    (tmp_path / "cache" / "1111-1111-111.json").write_text("{}", encoding="utf-8")
    world(LINK, now=NOW + timedelta(minutes=5))
    assert world.code == 0 and world.sssb.urls == []


@pytest.mark.parametrize("error", [http.client.IncompleteRead(b""), TimeoutError()])
def test_a_broken_answer_is_not_a_traceback(world, error):
    f = world(get=Sssb(fail=error))
    assert f["contract"]["kind"] == "unknown"


def test_an_odd_note_beside_a_clause_is_flagged(world):
    body = BODY.replace("</a>.</div>", "</a>.</div><div>Plan 5 har balkong.</div>", 1)
    assert body != BODY
    f = world(get=Sssb(body=body))
    assert f["contract"]["kind"] == "may have to leave early"
    assert any("aren't recognised" in u for u in f["unknown"])


def test_notes_of_another_kind_are_unknown(world):
    odd = re.sub(
        r'"objektpubliceringstexter"\s*:\s*"(?:[^"\\]|\\.)*"', '"objektpubliceringstexter":{}', BODY
    )
    assert world(get=Sssb(body=odd))["contract"]["kind"] == "unknown"


def test_changed_page_is_unknown_not_a_guess(world):
    f = world(get=Sssb(body='cb({"html": {}, "data": {}});'))
    assert f["contract"]["kind"] == "unknown" and f["unknown"]


def test_closed_listing_makes_no_request(world):
    seen(world.db, [forum(id="1-1")], NOW - timedelta(minutes=30))
    f = world()
    assert f["open"] is False and world.sssb.urls == []


# --- recent winners ---
def test_recent_winners(world):
    old = [forum(id=f"1-{i}", top_days=d) for i, d in enumerate((200, 300, 5000))]
    old += [forum(id="1-5", top_days=4710), forum(id="1-6", top_days=None, applicants=0)]
    other = [forum(id="1-8", area="Jerum", top_days=9), forum(id="1-9", type="2 rum & kök")]
    seen(world.db, [forum(), *old, *other], NOW - timedelta(days=5))
    seen(world.db, [forum()], NOW - timedelta(days=1))
    w = world()["queue"]["recent"]
    assert (w["closed"], w["lowest"], w["median"], w["highest"]) == (5, 200, 2505, 5000)
    # My 4,711 days are today's; on the closing day, yesterday, I had 4,710: a tie, not a lead.
    assert w["no_applicants"] == 1 and w["i_would_have_led"] == 3


# --- travel ---
def test_travel_is_cached_per_building(world):
    world()
    assert len(world.sl.urls) == 2  # one address lookup, one trip
    world(now=NOW + timedelta(days=2))
    assert world.sl.urls == []
    world(now=NOW + timedelta(days=61))
    assert len(world.sl.urls) == 2


def test_travel_asks_for_a_tuesday_morning_in_term(world):
    world()
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(world.sl.urls[1]).query)
    day = datetime.strptime(q["itd_date"][0], "%Y%m%d").date()
    assert day.weekday() == 1 and 21 <= (day - NOW.date()).days <= 28
    assert q["itd_time"] == ["0845"] and q["itd_trip_date_time_dep_arr"] == ["arr"]


@pytest.mark.parametrize(
    "kw", [{"fail": True}, {"street": "Annangatan"}, {"number": "99"}, {"town": "Tyresö"}]
)
def test_travel_unknown_when_sl_fails_or_finds_another_address(world, kw):
    f = world(sl=Sl(**kw))
    assert f["travel"]["to"] == {} and any("travel" in u for u in f["unknown"])
    world(now=NOW + timedelta(hours=1))
    assert world.sl.urls  # a failure isn't cached


def test_travel_needs_the_town_from_sssb(world):
    f = world(get=Sssb(fail=OSError("down")))
    assert world.sl.urls == [] and f["travel"]["to"] == {}


def test_broken_settings_are_said(world):
    (world.home / "settings.json").write_text("{", encoding="utf-8")
    f = world()
    assert world.code == 0 and any("settings.json" in u for u in f["unknown"])


def test_no_destinations_set(world):
    (world.home / "settings.json").unlink()
    f = world()
    assert world.sl.urls == [] and any("destinations" in u for u in f["unknown"])


# --- building profiles ---
def profile(home, name, front):
    d = home / "buildings"
    d.mkdir(exist_ok=True)
    (d / name).write_text(f"---\n{front}\n---\n\n# x\n", encoding="utf-8")


def test_profile_by_address(world):
    profile(world.home, "a.md", "area: Forum\naddresses: [Körsbärsvägen 2 B]\nchecked: 2026-12-20")
    profile(world.home, "b.md", "area: Forum\naddresses: [Körsbärsvägen 4 B]\nchecked: 2026-12-20")
    f = world()
    assert f["profile"] == {
        "path": str(world.home / "buildings" / "b.md"),
        "checked": "2026-12-20",
        "recheck": False,
    }


def test_profile_for_a_whole_area_and_its_age(world):
    profile(world.home, "a.md", "area: Forum\naddresses: all\nchecked: 2026-10-20")
    assert world()["profile"]["recheck"] is True


@pytest.mark.parametrize(
    "front",
    ["area: Forum\naddresses: all", "area: [", "area: Forum\naddresses: all\nchecked: 24 Dec"],
)
def test_a_broken_profile_is_named_not_fatal(world, front):
    profile(world.home, "a.md", front)
    profile(world.home, "b.md", "area: Forum\naddresses: all\nchecked: 2026-12-20")
    f = world()
    assert f["profile"]["path"].endswith("b.md") and any("a.md" in u for u in f["unknown"])


def test_no_profile(world):
    f = world()
    assert f["profile"] is None and any("profile" in u for u in f["unknown"])


# --- privacy ---
def test_only_the_path_is_printed(world):
    world()
    assert re.fullmatch(r"\S+/facts/2118-0405-003\.json\n", world.out)
    for private in ("4711", "Hemligskolan"):
        assert private not in world.out


def test_a_folder_that_cannot_be_written_is_an_error_line(world):
    (world.home / "facts").write_text("a file, not a folder", encoding="utf-8")
    world()
    assert world.code == 1 and world.out.startswith("room: ")


def test_errors_say_nothing_private(world):
    world(env={"QUEUE_DAYS": "4711"})
    assert world.code == 1 and "4711" not in world.out and world.out.startswith("room: ")


def test_sssb_and_sl_never_see_my_days(world):
    world()
    sent = " ".join(world.sssb.urls + world.sl.urls)
    assert "4711" not in sent and "Hemligskolan" not in sent


def test_a_fixed_term_room_may_start_early(world):
    """The same dates as the watch (Simon, 2026-12-25)."""
    seen(world.db, [forum(flags=("Tidsbestämt hyresavtal",))], NOW - timedelta(hours=1))
    assert world()["fit"]["move_in_in_window"] is True
