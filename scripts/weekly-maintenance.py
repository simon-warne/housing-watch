"""Decide which maintenance operations are still due in the Sunday watch slot."""

import json
import os
import subprocess
import time
from datetime import datetime
from pathlib import Path


def api(path, *, paginate=False):
    flags = ["--paginate", "--slurp"] if paginate else []
    endpoint = f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/{path}"
    return json.loads(subprocess.check_output(["gh", "api", *flags, endpoint]))


def due():
    run_id = int(os.environ["GITHUB_RUN_ID"])
    retry = os.environ["GITHUB_RUN_ATTEMPT"] != "1"
    clock = time.gmtime()
    # The normal watch finishes in 15 minutes. Allow late jobs through Sunday;
    # retries on later days use their original creation time too.
    if not retry and (clock.tm_wday != 6 or clock.tm_hour < 3):
        return False, False, ""
    created = datetime.fromisoformat(api(f"runs/{run_id}")["created_at"])
    if created.weekday() != 6 or created.hour != 3 or created.minute >= 30:
        return False, False, ""
    day = created.date()
    window = f"{day}T03:00:00Z..{day}T03:29:59Z"
    runs = api(f"workflows/watch.yml/runs?branch=main&created={window}&per_page=100", paginate=True)
    successes = set()
    for page in runs:
        for run in page["workflow_runs"]:
            if run["id"] == run_id and not retry:
                continue
            # The watch concurrency group serializes this with other runs. Include earlier
            # attempts of this run in case one operation succeeded before the other failed.
            jobs = api(f"runs/{run['id']}/jobs?filter=all&per_page=100", paginate=True)
            for batch in jobs:
                for job in batch["jobs"]:
                    if job["name"] == "watch":
                        successes.update(
                            step["name"]
                            for step in job.get("steps", [])
                            if step["conclusion"] == "success"
                        )
    return (
        "Confirm schedule renewal" not in successes,
        "Weekly backup" not in successes and Path("data/ready").is_file(),
        created.strftime("%G-W%V"),
    )


if __name__ == "__main__":
    keep_alive, backup, week = due()
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as out:
        print(f"keep_alive={str(keep_alive).lower()}", file=out)
        print(f"backup={str(backup).lower()}", file=out)
        print(f"week={week}", file=out)
