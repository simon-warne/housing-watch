"""scripts/ping-healthcheck.sh: every finished main watch run pings an outside check, so a dead
trigger (no run at all) is noticed (plan watch-hardening, Simon 2026-12-17). `curl` is a fake
on PATH; the ping URL is made up."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts/ping-healthcheck.sh"
URL = "https://hc-ping.example/made-up-uuid-123"
pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")


def run(tmp_path, *, url=URL, curl_exit=0):
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    args = tmp_path / "curl.args"
    args.unlink(missing_ok=True)
    (bin_ / "curl").write_text(
        f'#!/usr/bin/env bash\nprintf "%s\\n" "$@" >> {args}\necho "$@"\nexit {curl_exit}\n'
    )
    (bin_ / "curl").chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}"}
    env.pop("HC_PING_URL", None)
    if url is not None:
        env["HC_PING_URL"] = url
    p = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True)
    return p, (args.read_text().splitlines() if args.exists() else None)


def test_no_secret_no_ping(tmp_path):
    p, curl = run(tmp_path, url=None)
    assert p.returncode == 0, p.stderr
    assert curl is None


def test_empty_secret_no_ping(tmp_path):
    # An unset GitHub secret reaches the step as an empty string.
    p, curl = run(tmp_path, url="")
    assert p.returncode == 0, p.stderr
    assert curl is None


def test_pings_once_and_never_prints_the_url(tmp_path):
    p, curl = run(tmp_path)
    assert p.returncode == 0, p.stderr
    assert curl is not None and curl.count(URL) == 1
    assert "-m" in curl and "--retry" in curl
    assert "made-up-uuid" not in p.stdout + p.stderr


def test_failed_ping_never_fails_the_run(tmp_path):
    p, curl = run(tmp_path, curl_exit=7)
    assert p.returncode == 0, p.stderr
    assert curl is not None
    assert "made-up-uuid" not in p.stdout + p.stderr
