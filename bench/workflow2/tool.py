#!/usr/bin/env python3
"""One synchronous shell result per call. Never log commands or output."""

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
    if sys.argv[1:] == ["--build"]:
        start = time.monotonic_ns()
        code = subprocess.call([ROOT / "start", "_build"])
        record(
            kind="build",
            call=os.getenv("NOTES_CALL"),
            start_ns=start,
            end_ns=time.monotonic_ns(),
            exit=code,
        )
        sys.exit(code)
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
