"""M7: the full weekly digest as a Markdown file on the Mac (made-up queue days and secrets)."""

import io
import subprocess
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from housing_watch import digest_md
from housing_watch.alerts import build_digest, digest_alert
from housing_watch.bf import BfDetail
from housing_watch.config import load_config, load_queue_days
from housing_watch.fv import FvDetail
from housing_watch.heimstaden import LIST_URL as HS_LIST_URL
from housing_watch.history import bf_record, fv_record, hs_record, open_db, record, sbs_record
from tests.test_alerts import fixture_listings
from tests.test_alerts_bf import bf_listings
from tests.test_alerts_fv import fv_listings
from tests.test_alerts_hs import hs0
from tests.test_alerts_sbs import sbs0

STHLM = ZoneInfo("Europe/Stockholm")
CFG = load_config(Path(__file__).parent.parent / "config.yaml")
Q = load_queue_days({"QUEUE_DAYS": "180@2026-11-26", "QUEUE_DAYS_UNTIL": "2027-12-31"})
SUNDAY_1720 = datetime(2026, 11, 29, 17, 20, tzinfo=STHLM)
T0 = datetime(2026, 11, 26, 19, 34, tzinfo=UTC)
SECRETS = {  # made up
    "QUEUE_DAYS": "4711@2026-11-26",
    "QUEUE_DAYS_UNTIL": "2027-12-31",
    "BF_QUEUE_SINCE": "2019-03-14",
    "FV_POINTS_AT": "3994@2026-11-20",
    "BOOKED_IDS": "5102-3203-028",
}
STRIX = "5102-3203-028"
NEK = "nekvagen-23-lgh-1403"


def all_sources(path: Path):
    conn = open_db(path)
    record(conn, fixture_listings(T0), {}, T0)
    bf = bf_listings(T0)
    bf_record(conn, bf, {x.id: BfDetail(date(2027, 7, 1), (date(2021, 1, 1),)) for x in bf}, T0)
    fv = fv_listings(T0)
    fv_record(conn, fv, {x.id: FvDetail(date(2027, 5, 1), 3000, 8) for x in fv}, T0)
    sbs_record(conn, sbs0(T0), T0)
    hs_record(conn, hs0(T0), T0)
    return conn


@pytest.fixture
def hist(tmp_path):
    conn = all_sources(tmp_path / "history.sqlite")
    yield conn
    conn.close()


def md(hist, **kw):
    d = build_digest(hist, CFG, Q, frozenset({STRIX}), SUNDAY_1720, bf_since=date(2021, 6, 1), **kw)
    return digest_md.render(d, built=SUNDAY_1720)


# --- render ---
def test_every_source_has_a_section(hist):
    text = md(hist)
    assert text.startswith("# Housing digest, week 48 (2026)\n")
    for name in ("SSSB", "FV", "SBS", "Heimstaden", "BF"):
        assert f"\n## {name} (" in text
    assert text.index("## SSSB") < text.index("## FV") < text.index("## SBS")
    assert text.index("## SBS") < text.index("## Heimstaden") < text.index("## BF")


def test_summary_matches_the_push(hist):
    d = build_digest(hist, CFG, Q, frozenset(), SUNDAY_1720)
    text = digest_md.render(d, built=SUNDAY_1720)
    assert f"**{d.title}**" in text
    for line in d.head:
        assert f"- {line}\n" in text


def test_links_per_source(hist):
    text = md(hist)
    assert "(https://minasidor.sssb.se/lediga-bostader/" in text
    assert "(http://" not in text
    assert "(https://bostad.stockholm.se/" in text
    assert "(https://www.forvaltaren.se/objekt/" in text
    assert f"(https://sbsstudent.se/lediga-bostader/{NEK}/)" in text
    assert f"({HS_LIST_URL})" in text


def test_counted_rows_are_listed_too(hist):
    d = build_digest(hist, CFG, Q, frozenset(), SUNDAY_1720)
    text = digest_md.render(d, built=SUNDAY_1720)
    sbs = next(s for s in d.sections if s.name == "SBS")
    assert sbs.counted  # SBS has rooms over budget today
    assert "### Not alerted (counted in the push)" in text
    for r in sbs.counted:
        assert r.text in text


def test_every_row_once_no_cut(tmp_path):
    conn = open_db(tmp_path / "h.sqlite")
    strix = next(x for x in fixture_listings(T0) if x.id == STRIX)
    record(conn, [replace(strix, id=f"9999-0000-{i:03d}") for i in range(300)], {}, T0)
    text = md(conn)
    assert text.count("- [Strix, Rum i korridor") == 300 and "more" not in text


def test_markdown_brackets_in_text_are_escaped():
    assert digest_md.item("a [b] c", "https://x/") == "- [a \\[b\\] c](https://x/)"


# --- Keychain ---
class Security:
    def __init__(self, values, fail=None):
        self.values, self.fail, self.calls = values, fail, []

    def __call__(self, args, **kw):
        self.calls.append(args)
        name = args[args.index("-a") + 1]
        if name == self.fail:
            return subprocess.CompletedProcess(args, 1, "", "boom")
        if name not in self.values:
            return subprocess.CompletedProcess(args, 44, "", "not found")
        return subprocess.CompletedProcess(args, 0, self.values[name] + "\n", "")


def test_keychain_reads_each_name():
    sec = Security({"QUEUE_DAYS": "4711@2026-11-26", "BOOKED_IDS": ""})
    got = digest_md.read_keychain(run=sec)
    assert got == {"QUEUE_DAYS": "4711@2026-11-26", "BOOKED_IDS": ""}
    assert sec.calls[0] == [
        "security",
        "find-generic-password",
        "-s",
        "housing-watch",
        "-a",
        "QUEUE_DAYS",
        "-w",
    ]
    assert [c[5] for c in sec.calls] == list(digest_md.NAMES)


def test_keychain_other_error_raises():
    with pytest.raises(RuntimeError, match="BF_QUEUE_SINCE"):
        digest_md.read_keychain(run=Security(SECRETS, fail="BF_QUEUE_SINCE"))


# --- command ---
def cli(tmp_path, args, *, env=None, run=None, now=SUNDAY_1720):
    out = io.StringIO()
    rc = digest_md.main(
        ["--out", str(tmp_path / "digests"), *args],
        env=env if env is not None else SECRETS,
        run=run or Security(SECRETS),
        now=now,
        stdout=out,
    )
    return rc, out.getvalue()


def test_command_writes_the_week_file(tmp_path, hist):
    rc, out = cli(tmp_path, ["--history", str(tmp_path / "history.sqlite")])
    path = tmp_path / "digests" / "2026-W48.md"
    assert rc == 0 and out == f"{path}\n"
    assert path.read_text().startswith("# Housing digest, week 48 (2026)")
    for value in SECRETS.values():
        assert value not in out


def test_command_reads_the_keychain_by_default(tmp_path, hist):
    sec = Security(SECRETS)
    rc, _ = cli(tmp_path, ["--history", str(tmp_path / "history.sqlite")], env={}, run=sec)
    assert rc == 0 and sec.calls


def test_command_env_secrets_only_with_flag(tmp_path, hist):
    args = ["--history", str(tmp_path / "history.sqlite"), "--secrets-from-env"]
    sec = Security({})
    rc, _ = cli(tmp_path, args, run=sec)
    assert rc == 0 and sec.calls == []


def test_rebuild_overwrites(tmp_path, hist):
    args = ["--history", str(tmp_path / "history.sqlite")]
    (tmp_path / "digests").mkdir()
    (tmp_path / "digests" / "2026-W48.md").write_text("old")
    assert cli(tmp_path, args)[0] == 0
    assert (tmp_path / "digests" / "2026-W48.md").read_text() != "old"
    assert [p.name for p in (tmp_path / "digests").iterdir()] == ["2026-W48.md"]


def test_missing_queue_days_writes_nothing(tmp_path, hist):
    args = ["--history", str(tmp_path / "history.sqlite")]
    rc, out = cli(tmp_path, args, run=Security({}), env={})
    assert rc == 1 and "QUEUE_DAYS" in out
    assert not (tmp_path / "digests" / "2026-W48.md").exists()


def test_week_option(tmp_path, hist):
    rc, out = cli(tmp_path, ["--history", str(tmp_path / "history.sqlite"), "--week", "2026-W47"])
    path = tmp_path / "digests" / "2026-W47.md"
    assert rc == 0 and out == f"{path}\n"
    text = path.read_text()
    assert "week 47" in text and "- [" not in text  # every fixture listing is from week 48


def test_bad_week_option(tmp_path, hist):
    rc, out = cli(tmp_path, ["--history", str(tmp_path / "history.sqlite"), "--week", "48"])
    assert rc == 1 and "--week" in out


def test_fetches_the_data_branch_without_history(tmp_path):
    def run(args, **kw):
        if args[0] == "security":
            return Security(SECRETS)(args, **kw)
        assert args[0].endswith("scripts/fetch-data.sh")
        all_sources(Path(args[1]) / "history.sqlite").close()
        return subprocess.CompletedProcess(args, 0, "data fetched\n", "")

    rc, out = cli(tmp_path, [], run=run)
    assert rc == 0 and out.endswith("2026-W48.md\n")


def test_failed_fetch_writes_nothing(tmp_path):
    def run(args, **kw):
        if args[0] == "security":
            return Security(SECRETS)(args, **kw)
        return subprocess.CompletedProcess(args, 1, "", "ls-remote failed")

    rc, out = cli(tmp_path, [], run=run)
    assert rc == 1 and "fetch" in out
    assert not (tmp_path / "digests").exists() or not list((tmp_path / "digests").iterdir())


def test_sssb_relisting_keeps_closed_ranges_in_push_and_week_rebuild(tmp_path):
    path = tmp_path / "history.sqlite"
    conn = open_db(path)
    base = next(x for x in fixture_listings(T0) if x.id == STRIX)
    base = replace(base, id="9999-0000-002")
    anchor = replace(base, id="9999-0000-001", area="Pax", rent=9999)

    def poll(when, top):
        listings = [replace(anchor, seen_at=when)]
        if top is not None:
            listings.append(replace(base, seen_at=when, top_days=top))
        record(conn, listings, {}, when)

    for hour, top in enumerate([20, 23, None, 23, None, 75, None, 32]):
        when = T0 + timedelta(hours=hour)
        poll(when, top)
        poll(when, top)  # repeating a successful run is harmless
    expected = "Winning days by area: Strix 23–75"
    push = digest_alert(conn, CFG, Q, frozenset(), SUNDAY_1720)
    assert expected in push.body
    assert "2 seen, 1 winnable" in push.title

    cutoff = SUNDAY_1720.replace(minute=0)
    poll(cutoff + timedelta(minutes=5), 260)
    poll(cutoff + timedelta(minutes=10), None)
    poll(cutoff + timedelta(minutes=15), 299)
    for now in (SUNDAY_1720, SUNDAY_1720 + timedelta(days=8)):
        rc, _ = cli(tmp_path, ["--history", str(path), "--week", "2026-W48"], now=now)
        assert rc == 0
        text = (tmp_path / "digests" / "2026-W48.md").read_text()
        assert expected in text and "2 seen, 1 winnable" in text
        assert text.count("- [Strix,") == 1 and "top 32" in text
    conn.close()
