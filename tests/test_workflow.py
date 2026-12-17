"""The watch workflow's must-always rules, as tests (plan M4, code-setup §7)."""

import json
import re
import runpy
import subprocess
import time
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parent.parent
WF = yaml.safe_load((ROOT / ".github/workflows/watch.yml").read_text(encoding="utf-8"))
ON = WF.get("on", WF.get(True))  # PyYAML reads a bare `on:` key as True
STEPS = WF["jobs"]["watch"]["steps"]
SECRET = re.compile(r"\$\{\{\s*secrets\.(\w+)\s*\}\}")
ALLOWED_SECRETS = {
    "NTFY_TOPIC",
    "STATE_KEY",
    "QUEUE_DAYS",
    "QUEUE_DAYS_UNTIL",
    "BF_QUEUE_SINCE",
    "FV_POINTS_AT",
    "BOOKED_IDS",
    "HC_PING_URL",
}


def _step(name):
    return next(s for s in STEPS if s.get("name") == name)


def test_schedule_is_every_30_min_at_odd_minutes():
    crons = [c["cron"] for c in ON["schedule"]]
    assert crons == ["7,37 * * * *"]
    minutes = [int(m) for m in crons[0].split()[0].split(",")]
    assert 0 not in minutes and all(m % 5 for m in minutes)  # not :00, :05, :30 …
    assert sorted(minutes)[1] - sorted(minutes)[0] == 30  # SSSB at most every 30 min


def test_runs_never_overlap():
    assert WF["concurrency"] == {"group": "watch", "cancel-in-progress": False}


def test_permissions_are_minimal():
    assert WF["permissions"] == {"contents": "write", "actions": "write"}
    assert "permissions" not in WF["jobs"]["watch"]


def test_secrets_only_through_step_env():
    assert "env" not in WF and "env" not in WF["jobs"]["watch"]
    seen = set()
    for s in STEPS:
        for field in ("run", "with", "if"):
            assert not SECRET.search(str(s.get(field, ""))), (s.get("name"), field)
        for k, v in (s.get("env") or {}).items():
            m = SECRET.fullmatch(str(v).strip())
            if m:
                assert m.group(1) == k  # same name, so nothing is renamed or combined
                seen.add(k)
    assert seen == ALLOWED_SECRETS


def test_no_secret_is_echoed_or_traced():
    for s in STEPS:
        run = s.get("run", "")
        assert "set -x" not in run and "printenv" not in run and "env |" not in run
        for name in ALLOWED_SECRETS:
            assert f"${name}" not in run and f"${{{name}}}" not in run, (s.get("name"), name)


def test_booked_ids_is_a_secret_so_logs_mask_it():
    # Variables are printed unmasked in the step's env block in the public logs; secrets are ***.
    assert _step("Watch")["env"]["BOOKED_IDS"] == "${{ secrets.BOOKED_IDS }}"
    assert "vars." not in str(_step("Watch")["env"])


def test_push_runs_after_failures_but_not_for_test_alerts():
    push = _step("Push data branch")
    assert "always()" in push["if"] and "!inputs.test_alert" in push["if"]
    assert push["run"] == "scripts/push-data.sh data"


def test_keep_alive_on_every_watch_run_and_never_fails_the_run():
    k = _step("Keep the schedule alive")
    # Runs come mostly from an external workflow_dispatch trigger (Simon, 2026-11-27): GitHub's
    # schedule rarely fires, so a schedule-only keep-alive would miss its weekly window.
    assert "always()" in k["if"] and "!inputs.test_alert" in k["if"]
    assert "event_name" not in k["if"]
    assert k["continue-on-error"] is True
    assert "workflows/watch.yml/enable" in k["run"]
    # Weekly only (Simon, 2026-11-27): re-enabling every run may re-register the schedule.
    assert "steps.maintenance.outputs.keep_alive" in k["if"]


def test_backup_is_weekly_and_keeps_state_encrypted():
    b = _step("Weekly backup")
    paths = b["with"]["path"].split()
    assert paths == ["data/history.sqlite", "data/state.db.enc"]
    assert b["with"]["retention-days"] == 90
    assert "steps.maintenance.outputs.backup" in b["if"]
    assert "steps.maintenance.outputs.week" in b["with"]["name"]


def test_watch_step_gets_the_bf_queue_date():
    assert _step("Watch")["env"]["BF_QUEUE_SINCE"] == "${{ secrets.BF_QUEUE_SINCE }}"


def test_watch_step_gets_the_fv_points():
    env = _step("Watch")["env"]
    assert env["FV_POINTS_AT"] == "${{ secrets.FV_POINTS_AT }}"
    assert "FV_POINTS" not in env and "FV_POINTS_ON" not in env


def test_failure_alert_is_the_last_step_once_per_failure():
    # One ntfy alert per failure streak (Simon, 2026-11-28): a re-run attempt never alerts,
    # and the script skips a run whose previous watch run failed too.
    a = STEPS[-1]
    assert a["name"] == "Alert on failure"
    assert "failure() || cancelled()" in a["if"]  # a 15-min timeout ends as cancelled
    assert "github.run_attempt == 1" in a["if"] and "!inputs.test_alert" in a["if"]
    assert "always()" not in a["if"]
    assert "github.ref == 'refs/heads/main'" in a["if"]  # branch runs never ping (Simon, 11-28)
    assert a["env"]["NTFY_TOPIC"] == "${{ secrets.NTFY_TOPIC }}"
    assert a["env"]["RUN_ID"] == "${{ github.run_id }}"
    assert a["env"]["RUN_URL"].endswith("/actions/runs/${{ github.run_id }}")
    assert a["run"] == "scripts/alert-failure.sh"


def test_healthcheck_ping_on_every_finished_main_run():
    # Outside "no run in 2 h" check (plan watch-hardening, Simon 2026-12-17): pings after
    # failed runs too, never for test alerts or branch runs; just before the failure alert.
    h = STEPS[-2]
    assert h["name"] == "Ping healthcheck"
    assert "always()" in h["if"] and "!inputs.test_alert" in h["if"]
    assert "github.ref == 'refs/heads/main'" in h["if"]
    assert h["env"] == {"HC_PING_URL": "${{ secrets.HC_PING_URL }}"}
    assert h["run"] == "scripts/ping-healthcheck.sh"
    assert h.get("continue-on-error") is True


def test_test_alert_runs_have_their_own_title():
    # alert-failure.sh leaves them out of the failure streak.
    assert WF["run-name"] == "${{ inputs.test_alert && 'watch test alert' || 'watch' }}"


def test_actions_run_on_node_24():
    # Node 20 actions are deprecated on GitHub's runners (warning seen 28 Nov).
    ci = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    steps = [s for wf in (WF, ci) for j in wf["jobs"].values() for s in j["steps"]]
    uses = [s["uses"] for s in steps if "uses" in s]
    old = {"actions/checkout@v4", "astral-sh/setup-uv@v6", "actions/upload-artifact@v4"}
    old |= {"gitleaks/gitleaks-action@v2"}
    assert uses and not old & set(uses)


@pytest.mark.parametrize(
    ("created", "ready", "completed", "attempt", "expected"),
    [
        ("03:07", True, [], 1, (True, True)),
        ("03:23", False, [], 1, (True, False)),
        ("03:37", True, [], 1, (False, False)),
        ("03:07", True, ["Confirm schedule renewal", "Weekly backup"], 1, (False, False)),
        ("03:07", True, ["Confirm schedule renewal"], 2, (False, True)),
        ("03:07", True, ["Weekly backup"], 2, (True, False)),
    ],
)
def test_weekly_maintenance_window(
    tmp_path, monkeypatch, created, ready, completed, attempt, expected
):
    # The runner starts late, or a previous attempt is retried the following day.
    runner_clock = "2026-12-13 04" if attempt == 1 else "2026-12-14 08"
    monkeypatch.setattr(time, "gmtime", lambda: time.strptime(runner_clock, "%Y-%m-%d %H"))
    calls = []

    def fake_gh(cmd, **kwargs):
        endpoint = cmd[-1]
        calls.append(endpoint)
        if endpoint.endswith("/runs/500"):
            return json.dumps({"created_at": f"2026-12-13T{created}:08Z"})
        if "/watch.yml/runs?" in endpoint:
            assert "branch=main" in endpoint
            assert "2026-12-13T03:00:00Z..2026-12-13T03:29:59Z" in endpoint
            ids = [499, 500] if attempt == 1 and completed else [500]
            return json.dumps([{"workflow_runs": [{"id": i} for i in ids]}])
        run_id = 499 if attempt == 1 else 500
        assert endpoint.endswith(f"/runs/{run_id}/jobs?filter=all&per_page=100")
        steps = [{"name": s, "conclusion": "success"} for s in completed]
        return json.dumps([{"jobs": [{"name": "watch", "steps": steps}]}])

    monkeypatch.setattr(subprocess, "check_output", fake_gh)
    monkeypatch.chdir(tmp_path)
    for k, v in {
        "GITHUB_REPOSITORY": "owner/housing-watch",
        "GITHUB_RUN_ID": "500",
        "GITHUB_RUN_ATTEMPT": str(attempt),
        "GITHUB_OUTPUT": str(tmp_path / "output"),
    }.items():
        monkeypatch.setenv(k, v)
    if ready:
        (tmp_path / "data").mkdir()
        (tmp_path / "data/ready").touch()
    assert _step("Weekly maintenance due?")["run"] == "python3 scripts/weekly-maintenance.py"
    runpy.run_path(str(ROOT / "scripts/weekly-maintenance.py"), run_name="__main__")
    values = dict(line.split("=") for line in (tmp_path / "output").read_text().splitlines())
    assert (values["keep_alive"] == "true", values["backup"] == "true") == expected
    if created == "03:37":
        assert len(calls) == 1
    else:
        assert values["week"] == "2026-W50"


def test_regular_weekday_run_needs_no_github_lookups(tmp_path, monkeypatch):
    monkeypatch.setattr(time, "gmtime", lambda: time.strptime("2026-12-14", "%Y-%m-%d"))
    monkeypatch.setattr(subprocess, "check_output", lambda *args: pytest.fail("unexpected lookup"))
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_RUN_ID", "501")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    runpy.run_path(str(ROOT / "scripts/weekly-maintenance.py"), run_name="__main__")
    assert output.read_text().splitlines() == ["keep_alive=false", "backup=false", "week="]
