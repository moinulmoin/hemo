"""Summarize shell events without counting prebuilds or independent grades."""

import json
import sys
from collections import Counter
from pathlib import Path


def summarize(rows):
    calls = {r["call"]: r for r in rows if r["kind"] == "tool"}
    builds = [r for r in rows if r["kind"] == "build" and r["call"] is not None]
    if not calls or len(calls) != sum(r["kind"] == "tool" for r in rows):
        raise ValueError("Missing or duplicate tool calls")
    for build in builds:
        parent = calls[build["call"]]
        if not (
            parent["start_ns"]
            <= build["start_ns"]
            <= build["end_ns"]
            <= parent["end_ns"]
        ):
            raise ValueError("Build outside synchronous tool call")
    intervals = sorted((r["start_ns"], r["end_ns"]) for r in builds)
    wait = end = 0
    for left, right in intervals:
        wait += max(0, right - max(left, end))
        end = max(end, right)
    return {
        "calls": len(calls),
        "categories": Counter(r["category"] for r in calls.values()),
        "returned_bytes": sum(r["returned_bytes"] for r in calls.values()),
        "builds": len(builds),
        "failed_builds": sum(r["exit"] != 0 for r in builds),
        "build_wait_s": wait / 1e9,
    }


if __name__ == "__main__":
    rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
    print(json.dumps(summarize(rows)))
