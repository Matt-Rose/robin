"""Post a message to Slack via an incoming webhook.

Standalone and dependency-free - call it from any long-running script to report a
start, finish, or progress line without wiring up a notification library. The webhook
URL is read from the environment only, never hardcoded or logged: create an incoming
webhook (Slack app settings -> Incoming Webhooks) for the channel you want, and set it
before running.

Usage:
    SLACK_WEBHOOK_URL=... python scripts/notify_slack.py "job finished: 42/42 done"
    some_command | python scripts/notify_slack.py --stdin
    python scripts/notify_slack.py --watch out/run.status "run finished"

`--watch FILE` waits for FILE to appear (a detached job's status or exit file), then
posts the message followed by the file's contents, so a job that outlives every agent
session can still reach your phone. `--timeout` bounds the wait; on timeout it posts
that instead.

A silent no-op (exit 0, nothing sent) when the webhook env var isn't set, so callers can
fire this opportunistically without guarding every call with an environment check.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

WEBHOOK_ENV_VAR = "SLACK_WEBHOOK_URL"
REQUEST_TIMEOUT_SECONDS = 10.0
MAX_FILE_CHARS = 3000  # keep a posted status file well inside Slack's message limit


def build_payload(text: str) -> dict[str, str]:
    return {"text": text}


def wait_for(
    path: Path,
    interval: float,
    timeout: float | None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> bool:
    """True once `path` exists; False if `timeout` seconds pass first.

    A `timeout` of None waits forever. `sleep` and `clock` are test seams.
    """
    deadline = None if timeout is None else clock() + timeout
    while not path.exists():
        if deadline is not None and clock() >= deadline:
            return False
        sleep(interval)
    return True


def watch_text(path: Path, message: str | None, appeared: bool) -> str:
    """The text to post once a watch ends."""
    if not appeared:
        return f"gave up waiting for {path}" + (f" ({message})" if message else "")
    body = path.read_text(errors="replace").strip()[:MAX_FILE_CHARS]
    head = message or f"{path} appeared"
    return f"{head}\n{body}" if body else head


def post(
    webhook_url: str,
    payload: dict[str, str],
    urlopen: Callable[..., Any] = urllib.request.urlopen,
) -> tuple[bool, str]:
    """`urlopen` is a test seam - no test should call the real network."""
    request = urllib.request.Request(
        webhook_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            status = getattr(response, "status", 200)
            body = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return False, f"HTTP {exc.code}: {body}"
    except urllib.error.URLError as exc:
        return False, f"request failed: {exc.reason}"
    if 200 <= status < 300:
        return True, body
    return False, f"HTTP {status}: {body}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Post a message to Slack via a webhook."
    )
    parser.add_argument("message", nargs="?", help="Message text (omit with --stdin)")
    parser.add_argument(
        "--stdin", action="store_true", help="Read the message from stdin"
    )
    parser.add_argument(
        "--watch", type=Path, metavar="FILE", help="Wait for FILE, then post it"
    )
    parser.add_argument(
        "--interval", type=float, default=30.0, help="Seconds between checks (--watch)"
    )
    parser.add_argument(
        "--timeout", type=float, default=None, help="Give up after this many seconds"
    )
    args = parser.parse_args(argv)

    webhook_url = os.environ.get(WEBHOOK_ENV_VAR)
    if not webhook_url:
        print(f"{WEBHOOK_ENV_VAR} not set - skipping notification", file=sys.stderr)
        return 0

    if args.watch is not None:
        appeared = wait_for(args.watch, args.interval, args.timeout)
        text = watch_text(args.watch, args.message, appeared)
    else:
        text = sys.stdin.read().strip() if args.stdin else (args.message or "")
    if not text:
        print("no message given - nothing sent", file=sys.stderr)
        return 1

    ok, detail = post(webhook_url, build_payload(text))
    if ok:
        print("posted to Slack")
        return 0
    print(f"error posting to Slack: {detail}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
