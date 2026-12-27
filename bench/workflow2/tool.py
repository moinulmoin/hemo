#!/usr/bin/env python3
"""One synchronous shell result per call, with a separate private audit ledger."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def record(**row):
    with (ROOT / "events.jsonl").open("a") as stream:
        stream.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    category, command = sys.argv[1:]
    if category not in (
        "read",
        "search",
        "edit",
        "build",
        "test",
        "run",
        "docs",
        "other",
    ):
        sys.exit("Unknown tool category")
    start = time.monotonic_ns()
    fd = os.open(
        ROOT / "commands.private", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600
    )
    with os.fdopen(fd, "a") as ledger:
        ledger.write(json.dumps({"call": str(start), "command": command}) + "\n")
    result = subprocess.run(
        ["bash", "-c", 'source "$1/env" && eval "$2"', "tool", ROOT, command],
        check=False,
        env=dict(os.environ, NOTES_CALL=str(start)),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    raw = result.stdout
    if len(raw) > 16000:
        raw = raw[:8000] + b"\n[truncated]\n" + raw[-8000:]
    data = raw.decode(errors="replace").encode()
    record(
        kind="tool",
        category=category,
        call=str(start),
        start_ns=start,
        end_ns=time.monotonic_ns(),
        exit=result.returncode,
        produced_bytes=len(result.stdout),
        returned_bytes=len(data),
    )
    sys.stdout.buffer.write(data)
    sys.exit(result.returncode)
