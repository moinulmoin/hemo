"""Exercise the same external verifier against both sides of each task."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from prepare import TASKS, prepare, seed
from probes import probe
from reference import solution

EXPECTED = {
    "selection": "Expected 'Amber' in editor, got 'Bronze'",
    "priority": "Missing urgent title: cedar",
    "layout": "Desktop row spacing or selection: note0002",
    "migration": "Wrong review state: limerose",
    "shortcut": "Expected 'Maple' in editor, got 'Birch'",
}
WRONG = {
    "selection": "Expected 'Amber\\nAzure' in editor, got 'Amber'",
    "priority": "Missing urgent title: cedar",
    "layout": "Narrow back navigation:",
    "migration": "Lost independent review: reviewedlimerose",
    "shortcut": "Expected 'Birch' in editor, got 'Oak'",
}


def check(app, task, root, original, side):
    cmd = [
        "xvfb-run",
        "-a",
        "-s",
        "-screen 0 1100x760x24",
        "dbus-run-session",
        "--",
        "bash",
        "-c",
        'openbox >/dev/null 2>&1 & exec "$@"',
        "check",
        sys.executable,
        Path(__file__).with_name("verify.py"),
        app,
        task,
        root,
        "--baseline",
        original,
    ]
    proc = subprocess.run(
        cmd,
        check=False,
        env=dict(
            os.environ,
            GRADE="1",
            EVIDENCE=str(root.parent / f"{app}-{task}-{side}.png"),
        ),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=120,
    )
    failure = next(
        (
            line[16:]
            for line in proc.stdout.splitlines()
            if line.startswith("AssertionError: ")
        ),
        "",
    )
    if side in ("positive", "alternate"):
        ok = proc.returncode == 0
    else:
        expected = WRONG[task] if side == "wrong" else EXPECTED[task]
        ok = proc.returncode == 1 and (
            failure == expected
            or (side == "wrong" and task == "layout" and failure.startswith(expected))
        )
    if not ok:
        print(proc.stdout[-900:], file=sys.stderr)
    print(
        json.dumps(
            {
                "app": app,
                "task": task,
                "control": side,
                "exit": proc.returncode,
                "assertion": failure,
                "ok": ok,
            }
        ),
        flush=True,
    )
    return ok


def build(root):
    subprocess.run([root / "start", "build"], check=True, stdout=sys.stderr)


def run(app, directory, tasks, sides):
    original = directory / app
    variant = directory / (app + "-variant")
    for root in (original, variant):
        if not root.exists():
            prepare(app, "priority", root)
            if app == "tauri" and os.getenv("TAURI_CACHE"):
                shutil.copytree(os.environ["TAURI_CACHE"], root / "target")
                (root / "project/src-tauri/src/main.rs").touch()
            build(root)
    ok = True
    for task in tasks:
        for side in sides:
            edited = side in ("alternate", "wrong") or (task == "selection") != (
                side == "positive"
            )
            if edited:
                project = variant / "project"
                files = {"hemo": ["app.blood"], "flutter": ["lib/main.dart"]}.get(
                    app, ["web/notes.js", "web/style.css"]
                )
                for name in files:
                    shutil.copyfile(original / "project" / name, project / name)
                if app == "hemo":
                    shutil.copyfile(
                        original / "sdk/kit/paper.blood",
                        variant / "sdk/kit/paper.blood",
                    )
                if side in ("alternate", "wrong"):
                    probe(app, task, project, side == "alternate")
                elif task == "selection":
                    seed(project, app)
                else:
                    solution(app, task, project)
                build(variant)
            ok &= check(app, task, variant if edited else original, original, side)
    return ok


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("app")
    parser.add_argument("directory", type=Path)
    parser.add_argument("tasks", nargs="*")
    kinds = ["positive", "negative", "alternate", "wrong"]
    parser.add_argument("--side", choices=kinds)
    args = parser.parse_args()
    sides = [args.side] if args.side else kinds
    sys.exit(not run(args.app, args.directory.resolve(), args.tasks or TASKS, sides))
