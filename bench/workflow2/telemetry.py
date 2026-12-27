"""Summarize shell events without counting prebuilds or independent grades."""

import json
import sys
from collections import Counter
from pathlib import Path


def summarize(rows):
    calls = {r["call"]: r for r in rows if r["kind"] == "tool"}
    if not calls or len(calls) != sum(r["kind"] == "tool" for r in rows):
        raise ValueError("Missing or duplicate tool calls")
    return {
        "calls": len(calls),
        "categories": Counter(r["category"] for r in calls.values()),
        "returned_bytes": sum(r["returned_bytes"] for r in calls.values()),
    }


if __name__ == "__main__":
    rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
    print(json.dumps(summarize(rows)))
