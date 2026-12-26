"""Closed-book, single-turn source editing microbenchmark. Never executes answers."""

import argparse
import hashlib
import json
import random
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = {
    "blood": [
        "../examples/notes/app.blood",
        "../examples/notes/notebook.blood",
        "../kit/paper.blood",
    ],
    "flutter": ["flutter/lib/main.dart"],
    "electron": ["web/index.html", "web/notes.js", "web/style.css"],
    "tauri": ["web/index.html", "web/notes.js", "web/style.css"],
    "expo": ["expo/App.tsx"],
    "vein": ["vein/notes.blood"],
}
TASKS = {
    "save": "Rename the Save button to Commit, including its accessible label. Preserve its action, identifiers and all other text.",
    "title": "Change only the generated blank-note title prefix from Note to Memo for all row numbers. Keep padding and editor labels.",
    "search": "Set the search field's visible hint and any explicit accessible label to Filter notes. Preserve its behavior and identifiers.",
    "editor": "Rename the body editor's existing Note label, accessibility label and placeholder to Body, wherever present. Do not add new attributes or change titles.",
    "height": "Increase each note list row's height from 48 to 56 logical units, including explicit size and virtualized item offset calculations. Keep all other layout unchanged.",
}


def request(app, task, model):
    files = {Path(f).name: (ROOT / f).read_text() for f in FILES[app]}
    return {
        "app": app,
        "task": task,
        "model": model,
        "turns": 1,
        "max_tokens": 40000,
        "timeout_s": 90,
        "prompt": TASKS[task]
        + " Make literal replacements only. Return only a JSON array of changed lines as [filename, 1-based line number, entire new line including indentation]. No tools.",
        "files": files,
    }


def grade(req, answer):
    expected = []
    for name, source in req["files"].items():
        for number, line in enumerate(source.splitlines(), 1):
            if req["task"] == "title":
                new = re.sub(r"""(["'`])Note (?=0*\$)""", r"\1Memo ", line)
            elif req["task"] == "search":
                new = re.sub(
                    r"""(["'])Search(?: notes)?(?=["'])""", r"\1Filter notes", line
                )
            elif req["task"] == "editor":
                new = re.sub(r"""(["'])Note(?=["'])""", r"\1Body", line)
            elif req["task"] == "height":
                new = re.sub(r"\b48(?=\b|px)", "56", line)
            else:
                new = re.sub(r"""(["'>])Save(?=["'<])""", r"\1Commit", line)
            if line != new:
                expected.append([name, number, new])
    if not expected:
        raise ValueError("stale task: no matching literals")
    return isinstance(answer, list) and sorted(answer, key=str) == sorted(
        expected, key=str
    )


def score(req, result, elapsed):
    if result["model"] != req["model"]:
        raise ValueError("model mismatch")
    for key in ("tokens", "turns"):
        if type(result[key]) is not int or result[key] <= 0:
            raise ValueError("missing usage")
    ok = (
        result["tokens"] <= req["max_tokens"]
        and result["turns"] <= req["turns"]
        and elapsed <= req["timeout_s"]
        and grade(req, result["answer"])
    )
    return {
        "machine": result["machine"],
        "platform": "agent",
        "publishable": False,
        "app": req["app"],
        "task": req["task"],
        "model": req["model"],
        "request_sha256": hashlib.sha256(
            json.dumps(req, sort_keys=True).encode()
        ).hexdigest(),
        "metric": "success_pct",
        "value": 100 if ok else 0,
        "turns": result["turns"],
        "tokens": result["tokens"],
        "elapsed_ms": round(elapsed * 1000),
        "answer": result["answer"],
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--apps", nargs="+", choices=FILES, default=list(FILES))
    p.add_argument("--tasks", nargs="+", choices=TASKS, default=list(TASKS))
    p.add_argument(
        "--driver", help="fresh process; JSON request on stdin, JSON result on stdout"
    )
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--runs", type=int, default=3)
    args = p.parse_args()
    rng = random.Random(args.seed)
    jobs = []
    for trial in range(1, args.runs + 1):
        group = [(a, t, trial) for a in args.apps for t in args.tasks]
        rng.shuffle(group)
        jobs.extend(group)
    for app, task, trial in jobs:
        req = request(app, task, args.model)
        req["trial"] = trial
        if not args.driver:
            print(json.dumps(req))
            continue
        start = time.perf_counter()
        try:
            run = subprocess.run(
                [args.driver],
                input=json.dumps(req),
                text=True,
                capture_output=True,
                check=True,
                timeout=req["timeout_s"],
            )
            row = score(req, json.loads(run.stdout), time.perf_counter() - start)
        except (
            subprocess.SubprocessError,
            ValueError,
            KeyError,
            TypeError,
            OSError,
        ) as e:
            row = {
                "machine": "driver",
                "platform": "agent",
                "app": app,
                "task": task,
                "model": args.model,
                "metric": "success_pct",
                "value": None,
                "publishable": False,
                "error": {
                    "code": type(e).__name__,
                    "message": "Driver failed or usage unavailable",
                },
            }
        print(json.dumps(dict(row, trial=trial)), flush=True)


if __name__ == "__main__":
    main()
