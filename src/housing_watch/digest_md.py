"""The full weekly digest as a Markdown file on the Mac (M7, Simon 2026-11-30).

Built only on the Mac, never on GitHub: "winnable" reveals my queue days and the repo is
public. The history comes from the public `data` branch (scripts/fetch-data.sh); queue days,
BF date, FV points and booked ids come from the macOS Keychain (service `housing-watch`, one
item per name in NAMES). It prints only the file's path: no values reach stdout or the log.

    uv run python -m housing_watch.digest_md [--week 2026-W48] [--out DIR]
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import TextIO

from housing_watch.alerts import Digest, _digest_moment, build_digest
from housing_watch.config import (
    ConfigError,
    load_bf_since,
    load_booked,
    load_config,
    load_fv_points,
    load_queue_days,
)
from housing_watch.history import open_db
from housing_watch.run import CONFIG
from housing_watch.sssb import STOCKHOLM

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = Path.home() / "Documents" / "Personal" / "Housing" / "_claude" / "digests"
SERVICE = "housing-watch"
NAMES = ("QUEUE_DAYS", "QUEUE_DAYS_UNTIL", "BF_QUEUE_SINCE", "FV_POINTS_AT", "BOOKED_IDS")
NOT_FOUND = 44  # `security`'s exit code for a missing item
_WEEK = re.compile(r"(\d{4})-W(\d{2})")

Run = Callable[..., subprocess.CompletedProcess]


def read_keychain(run: Run = subprocess.run) -> dict[str, str]:
    """Each name's Keychain value; a missing item is left out (an optional secret stays unset)."""
    out: dict[str, str] = {}
    for name in NAMES:
        args = ["security", "find-generic-password", "-s", SERVICE, "-a", name, "-w"]
        r = run(args, capture_output=True, text=True, check=False)
        if r.returncode == NOT_FOUND:
            continue
        if r.returncode != 0:
            raise RuntimeError(f"Keychain: reading {name} failed (exit {r.returncode})")
        out[name] = r.stdout.rstrip("\n")
    return out


def fetch_history(into: Path, run: Run = subprocess.run) -> Path:
    """The public history.sqlite from the data branch, via the runner's own fetch script."""
    r = run(
        [str(ROOT / "scripts" / "fetch-data.sh"), str(into)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    path = into / "history.sqlite"
    if r.returncode != 0 or not path.exists():
        raise RuntimeError(f"fetching the data branch failed (exit {r.returncode})")
    return path


def item(text: str, url: str) -> str:
    return "- [" + text.replace("[", "\\[").replace("]", "\\]") + f"]({url})"


def _at(dt: datetime) -> str:
    return dt.astimezone(STOCKHOLM).strftime("%a %-d %b %H:%M")


def render(d: Digest, built: datetime) -> str:
    year, week = d.week.split("-W")
    out = [
        f"# Housing digest, week {int(week)} ({year})",
        "",
        f"{_at(d.since)} – {_at(d.moment)} (Stockholm). Built {_at(built)}. "
        "SSSB rows show the state at the weekly cutoff. Heimstaden links go to its list page.",
        "",
        f"**{d.push_title}**",
        "",
    ]
    if d.picks:
        out += [*(item(p.text, p.url) for p in d.picks), ""]
    for note in d.push_notes:
        out += [note, ""]
    out += [
        "## Summary",
        "",
        f"**{d.title}**",
        "",
        *(f"- {line}" for line in d.head),
        "",
    ]
    for s in d.sections:
        out += [f"## {s.name} ({len(s.rows)} listed)", ""]
        out += [item(r.text, r.url) for r in s.rows] or ["- none"]
        if s.counted:
            out += ["", "### Not alerted (counted in the summary)", ""]
            out += [item(r.text, r.url) for r in s.counted]
        out.append("")
    return "\n".join(out)


def week_moment(cfg, spec: str) -> datetime:
    """The digest time that ends ISO week `spec` ("2026-W48")."""
    m = _WEEK.fullmatch(spec)
    if not m:
        raise ValueError(f'--week: expected "YYYY-Www", got {spec!r}')
    try:
        day = datetime.fromisocalendar(int(m[1]), int(m[2]), cfg.digest_weekday + 1)
    except ValueError:
        raise ValueError(f"--week: no such week {spec!r}") from None
    return datetime.combine(day.date(), cfg.digest_time, STOCKHOLM)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] = os.environ,
    run: Run = subprocess.run,
    now: datetime | None = None,
    stdout: TextIO = sys.stdout,
) -> int:
    ap = argparse.ArgumentParser(prog="digest_md", description=__doc__.split("\n")[0])
    ap.add_argument("--week", help='ISO week, e.g. "2026-W48" (default: the latest digest)')
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--history", type=Path, help="use this history.sqlite, don't fetch")
    ap.add_argument(
        "--secrets-from-env", action="store_true", help="read the names from the environment"
    )
    args = ap.parse_args(argv)
    now = now or datetime.now(STOCKHOLM)
    try:
        cfg = load_config(CONFIG)
        moment = week_moment(cfg, args.week) if args.week else _digest_moment(cfg, now)
        if moment > now:
            raise ValueError(f"--week: {args.week} isn't over yet")
        secrets = (
            {k: env[k] for k in NAMES if k in env} if args.secrets_from_env else read_keychain(run)
        )
        queue = load_queue_days(secrets)
        bf_since = load_bf_since(secrets)
        fv_points = load_fv_points(secrets, now.astimezone(STOCKHOLM).date())
        booked = load_booked(secrets)
        with tempfile.TemporaryDirectory() as tmp:
            path = args.history or fetch_history(Path(tmp), run)
            hist = open_db(path)
            try:
                d = build_digest(hist, cfg, queue, booked, now, bf_since, fv_points, moment)
            finally:
                hist.close()
        out = args.out / f"{d.week}.md"
        _write(out, render(d, built=now))
    except (ConfigError, RuntimeError, ValueError) as e:
        print(f"digest_md: {e}", file=stdout)
        return 1
    print(out, file=stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
