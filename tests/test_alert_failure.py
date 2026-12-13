"""scripts/alert-failure.sh: one ntfy alert per failure streak of the watch workflow
(Simon, 2026-11-28), sent on the streak's 2nd failed run so one-run blips stay quiet
(Simon, 2026-12-10). `gh` and `curl` are fakes on PATH; the topic is made up."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts/alert-failure.sh"
TOPIC = "made-up-topic-123"
RUN_ID = 500
RUN_URL = "https://github.com/owner/housing-watch/actions/runs/500"
pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")


def run(tmp_path, runs, *, gh_fails=False, topic=TOPIC, jobs=None):
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    (tmp_path / "curl.args").unlink(missing_ok=True)
    (tmp_path / "runs.json").write_text(json.dumps(runs))
    for i, rows in (jobs or {}).items():
        (tmp_path / f"jobs-{i}.json").write_text(json.dumps({"jobs": rows}))
    gh = f'''echo "$@" >> {tmp_path}/gh.args
if [[ "$1 $2" == "run view" ]]; then
    if [[ -f "{tmp_path}/jobs-$3.json" ]]; then
        cat "{tmp_path}/jobs-$3.json"
    else
        echo '{{"jobs":[]}}'
    fi
else
    cat "{tmp_path}/runs.json"
fi'''
    if gh_fails:
        gh = "exit 1"
    (bin_ / "gh").write_text(f"#!/usr/bin/env bash\n{gh}\n")
    (bin_ / "curl").write_text(f'#!/usr/bin/env bash\nprintf "%s\\n" "$@" > {tmp_path}/curl.args\n')
    for f in bin_.iterdir():
        f.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{bin_}:{os.environ['PATH']}",
        "REPO": "owner/housing-watch",
        "RUN_ID": str(RUN_ID),
        "RUN_URL": RUN_URL,
    }
    env.pop("NTFY_TOPIC", None)
    if topic is not None:
        env["NTFY_TOPIC"] = topic
    p = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True)
    curl = tmp_path / "curl.args"
    return p, (curl.read_text().splitlines() if curl.exists() else None)


def r(i, conclusion, status="completed", title="watch", minutes=1):
    return {
        "databaseId": i,
        "status": status,
        "conclusion": conclusion,
        "displayTitle": title,
        "startedAt": "2026-12-10T11:07:08Z",
        "updatedAt": f"2026-12-10T11:{7 + minutes:02d}:08Z",
    }


def test_first_failure_after_a_success_waits_for_the_next_run(tmp_path):
    # 7 Dec SSSB TimeoutError and 10 Dec FV EmptyRun: one run each, then green.
    p, curl = run(tmp_path, [r(RUN_ID, ""), r(499, "success"), r(498, "failure")])
    assert p.returncode == 0, p.stderr
    assert curl is None
    assert "first failure" in p.stdout


def test_second_failure_in_a_row_alerts(tmp_path):
    p, curl = run(tmp_path, [r(RUN_ID, ""), r(499, "failure"), r(498, "success")])
    assert p.returncode == 0, p.stderr
    assert curl is not None
    assert "Title: housing-watch: run failed" in curl
    assert f"Click: {RUN_URL}" in curl
    body = curl[curl.index("-d") + 1]
    assert body.startswith("housing-watch: run failed") and RUN_URL in body
    assert curl[-1] == f"https://ntfy.sh/{TOPIC}"
    assert TOPIC not in p.stdout + p.stderr  # public log


def test_third_failure_in_a_row_is_already_alerted(tmp_path):
    p, curl = run(tmp_path, [r(RUN_ID, ""), r(499, "failure"), r(498, "failure")])
    assert p.returncode == 0
    assert curl is None
    assert "already alerted" in p.stdout


def test_previous_is_the_latest_completed_run_before_this_one(tmp_path):
    # A queued run after this one, and this run itself, never count.
    runs = [
        r(501, "", "queued"),
        r(RUN_ID, "", "in_progress"),
        r(497, "success"),
        r(499, "failure"),
        r(498, "success"),
    ]
    _, curl = run(tmp_path, runs)
    assert curl is not None


def test_no_earlier_run_is_a_first_failure(tmp_path):
    _, curl = run(tmp_path, [r(RUN_ID, "", "in_progress")])
    assert curl is None


def test_one_earlier_run_that_failed_alerts(tmp_path):
    _, curl = run(tmp_path, [r(RUN_ID, ""), r(499, "failure")])
    assert curl is not None


def test_gh_error_still_alerts(tmp_path):
    # Better a second alert than none.
    p, curl = run(tmp_path, [], gh_fails=True)
    assert p.returncode == 0 and curl is not None


def test_asks_only_for_watch_runs_of_this_repo(tmp_path):
    run(tmp_path, [r(499, "success")])
    args = (tmp_path / "gh.args").read_text()
    assert "run list" in args and "owner/housing-watch" in args and "watch.yml" in args
    assert "--branch main" in args  # only main's runs make a streak (Simon, 2026-11-28)


def test_missing_topic_fails(tmp_path):
    p, curl = run(tmp_path, [r(499, "success")], topic=None)
    assert p.returncode != 0 and curl is None


def test_cancelled_or_skipped_runs_do_not_split_a_streak(tmp_path):
    # A run waiting in the concurrency group is cancelled when a newer one arrives.
    runs = [r(RUN_ID, ""), r(499, "cancelled"), r(498, "skipped"), r(497, "failure")]
    _, curl = run(tmp_path, runs)
    assert curl is not None
    runs = [r(RUN_ID, ""), r(499, "cancelled"), r(498, "failure"), r(497, "failure")]
    p, curl = run(tmp_path, runs)
    assert curl is None and "already alerted" in p.stdout


def test_a_timed_out_run_counts_as_failed(tmp_path):
    # timeout-minutes 15 ends a run as cancelled; a run that hangs every time must still ping.
    runs = [r(RUN_ID, ""), r(499, "cancelled", minutes=14), r(498, "success")]
    jobs = {i: [{"name": "watch", "conclusion": "timed_out"}] for i in (498, 499)}
    _, curl = run(tmp_path, runs, jobs=jobs)
    assert curl is not None
    runs = [r(RUN_ID, ""), r(499, "cancelled", minutes=15), r(498, "cancelled", minutes=15)]
    p, curl = run(tmp_path, runs, jobs=jobs)
    assert curl is None and "already alerted" in p.stdout


def test_test_alert_runs_do_not_count(tmp_path):
    runs = [r(RUN_ID, ""), r(499, "success", title="watch test alert"), r(498, "failure")]
    _, curl = run(tmp_path, runs)
    assert curl is not None
    runs = [r(RUN_ID, ""), r(499, "failure", title="watch test alert"), r(498, "success")]
    _, curl = run(tmp_path, runs)
    assert curl is None


@pytest.mark.parametrize("odd", ["timed_out", "startup_failure"])
def test_other_failed_conclusions_count_as_failed(tmp_path, odd):
    _, curl = run(tmp_path, [r(RUN_ID, ""), r(499, odd), r(498, "success")])
    assert curl is not None


@pytest.mark.parametrize("jobs", [[], [{"name": "watch", "conclusion": "cancelled", "steps": []}]])
def test_long_pending_cancellation_does_not_count(tmp_path, jobs):
    runs = [r(499, "cancelled", minutes=17), r(498, "success")]
    _, curl = run(tmp_path, runs, jobs={499: jobs})
    assert curl is None


@pytest.mark.parametrize(("end", "counts"), [("11:24:08", True), ("11:21:08", False)])
def test_cancelled_job_that_executed_for_timeout_counts(tmp_path, end, counts):
    runs = [r(499, "cancelled", minutes=17), r(498, "success")]
    job = {
        "name": "watch",
        "conclusion": "cancelled",
        "startedAt": "2026-12-10T11:09:08Z",
        "steps": [{"startedAt": "2026-12-10T11:09:13Z", "conclusion": "success"}],
        "completedAt": f"2026-12-10T{end}Z",
    }
    _, curl = run(tmp_path, runs, jobs={499: [job]})
    assert (curl is not None) == counts
