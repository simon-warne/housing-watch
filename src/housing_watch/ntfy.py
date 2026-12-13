"""ntfy sending (M4): JSON publish to ntfy.sh, so UTF-8 titles need no header encoding.

The topic is the only secret: it is never put in an error message (ntfy's URL and reply
both carry it), and the reply body is ignored.
"""

import json
import urllib.error
import urllib.request
from collections.abc import Callable

from housing_watch.alerts import Alert

NTFY_URL = "https://ntfy.sh/"
PRIORITY = {"urgent": 5, "high": 4, "low": 2}  # 5 rings through Do Not Disturb
TIMEOUT_S = 20
# Whole JSON request, bytes. The iPhone app dropped a 4.2 KB request entirely (not even in the
# topic; ntfy.sh had stored it) while a 1 KB one arrived (week 48 bug, tested 2026-11-30).
PUSH_MAX = 2000

Post = Callable[[str, bytes, dict[str, str]], object]


class NtfyError(Exception):
    """A send failed. Carries no topic, URL or reply text."""


def http_post(url: str, data: bytes, headers: dict[str, str]) -> None:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        resp.read()


def _encode(msg: dict) -> bytes:
    return json.dumps(msg, ensure_ascii=False).encode("utf-8")


def make_send(topic: str, post: Post = http_post) -> Callable[[Alert], None]:
    topic = (topic or "").strip()
    if not topic:
        raise ValueError("NTFY_TOPIC is empty")

    def send(a: Alert) -> None:
        if a.priority not in PRIORITY:
            raise ValueError(f"unknown priority {a.priority!r}")
        msg = {
            "topic": topic,
            "title": a.title,
            "message": a.body,
            "priority": PRIORITY[a.priority],
            "tags": ["house"],
        }
        if a.url:
            msg["click"] = a.url
        data = _encode(msg)
        if len(data) > PUSH_MAX and a.compact_body is not None:
            msg["message"] = a.compact_body
            data = _encode(msg)
        # Cut rather than lose it silently; stop at an empty body (the title is ours).
        while len(data) > PUSH_MAX and msg["message"] not in ("", "…"):
            over = len(data) - PUSH_MAX
            msg["message"] = msg["message"].rstrip("…")[: -max(over, 1) - 1] + "…"
            data = _encode(msg)
        try:
            post(NTFY_URL, data, {"Content-Type": "application/json"})
        except urllib.error.HTTPError as e:
            raise NtfyError(f"ntfy answered HTTP {e.code}") from None
        except Exception as e:  # noqa: BLE001 - any failure, described without its text
            raise NtfyError(f"ntfy send failed: {type(e).__name__}") from None

    return send
