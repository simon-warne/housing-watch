#!/usr/bin/env bash
# Last step of a failed watch run: one ntfy alert per failure streak (Simon, 2026-11-28), sent on
# the streak's 2nd failed run, so a one-run blip (a timeout, an empty answer) stays quiet
# (Simon, 2026-12-10). The workflow runs it only on a run's first attempt. Cancelled and skipped
# runs (dropped from the concurrency group) and test-alert runs (run-name "watch test alert")
# don't count; a cancelled run that ran for the full 15-min watch timeout counts as failed.
# Only main's runs count (Simon, 2026-11-28): the workflow skips this step on other branches.
# If the run list can't be read, it alerts anyway: better a second alert than none.
# Env: NTFY_TOPIC (secret, never printed: ntfy's reply echoes it and goes to /dev/null),
# GH_TOKEN, REPO, RUN_ID, RUN_URL.
set -uo pipefail
: "${NTFY_TOPIC:?NTFY_TOPIC secret is not set}"

# The conclusions of the two counted runs before this one, newest first ("failure success").
prev=$(gh run list -R "$REPO" --workflow watch.yml --limit 30 --branch main \
  --json databaseId,status,conclusion,displayTitle 2>/dev/null |
  python3 -c '
import json, subprocess, sys
from datetime import datetime, timedelta
from itertools import islice
me = int(sys.argv[1])
repo = sys.argv[2]

def outcome(r):
    if r["conclusion"] in ("timed_out", "startup_failure"):
        return "failure"
    if r["conclusion"] != "cancelled":
        return r["conclusion"]
    # A concurrency cancellation can wait without ever starting a job.
    details = subprocess.check_output(
        ["gh", "run", "view", str(r["databaseId"]), "-R", repo, "--json", "jobs"]
    )
    for job in json.loads(details)["jobs"]:
        if job["name"] != "watch":
            continue
        if job["conclusion"] == "timed_out":
            return "failure"
        executed = any(s.get("startedAt") and not s["startedAt"].startswith("0001-")
                       and s["conclusion"] != "skipped" for s in job.get("steps", []))
        if executed and job.get("startedAt") and job.get("completedAt"):
            runtime = datetime.fromisoformat(job["completedAt"]) - datetime.fromisoformat(job["startedAt"])
            if runtime >= timedelta(minutes=15):
                return "failure"
    return None

runs = sorted(
    (r for r in json.load(sys.stdin)
     if r["databaseId"] < me and r["status"] == "completed" and r["displayTitle"] == "watch"
     and r["conclusion"] != "skipped"),
    key=lambda r: -r["databaseId"],
)
print(" ".join(islice(filter(None, map(outcome, runs)), 2)) or "none")
' "$RUN_ID" "$REPO" 2>/dev/null) || prev=""

case "$prev" in
  "")  ;;  # unreadable: alert anyway
  "failure failure")
    echo "previous watch runs failed too: already alerted"
    exit 0 ;;
  failure*) ;;  # 2nd failed run in a row
  *)
    echo "first failure: alerts if the next watch run fails too"
    exit 0 ;;
esac

curl -sSf -o /dev/null \
  -H "Title: housing-watch: run failed" \
  -H "Priority: high" \
  -H "Tags: warning" \
  -H "Click: $RUN_URL" \
  -d "housing-watch: run failed $RUN_URL" \
  "https://ntfy.sh/$NTFY_TOPIC"
echo "failure alert sent"
