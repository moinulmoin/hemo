"""Triage only. Read the private ledger in full before deciding contamination."""

import json
import re
import sys
from pathlib import Path


def audit(root):
    commands = [
        json.loads(line)
        for line in (root / "commands.private").read_text().splitlines()
    ]
    events = [
        json.loads(line) for line in (root / "events.jsonl").read_text().splitlines()
    ]
    ids = [c["call"] for c in commands]
    if (
        not ids
        or len(set(ids)) != len(ids)
        or sorted(ids) != sorted(e["call"] for e in events)
    ):
        raise ValueError("Missing, duplicate or unmatched command records")
    for item in commands:
        command = item["command"]
        flags = []
        if re.search(r"(^|[\s'\"=:(])(?:/|~|\.\./)|/\.\./", command):
            flags.append("path")
        if re.search(
            r"[$`]|(?:^|\s)(?:eval|source|python\w*|node|bash|sh|perl)\b", command
        ):
            flags.append("indirect")
        if re.search(r"\.capy|drive:|artifacts:|/workspace|https?://", command):
            flags.append("external")
        print(json.dumps({"call": item["call"], "flags": flags, "review": "required"}))


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
