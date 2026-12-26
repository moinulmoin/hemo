"""Disposable hosted Windows desktops only: compare native and portable paths."""

import json
import os
import random
import tempfile
import time
import zipfile

from windows import APPS, Guard, launch, mss, probe


def calibrate(app, guard, screen, portable, delay):
    with launch(app, guard, portable=portable) as (_, hwnd, box, search, _):
        time.sleep(delay)
        guard.position(hwnd, *search)
        time.sleep(0.3)
        original = screen.grab(box).rgb
        guard.search(hwnd, search)
        time.sleep(1)
        filtered = screen.grab(box).rgb
        guard.key(hwnd, 8)
        time.sleep(1)
        if original == filtered:
            return "No visible search change"
        if original != screen.grab(box).rgb:
            return "Initial row did not restore"
        return original, filtered


def control(dist, revision):
    if os.getenv("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError("Requires a disposable hosted runner")
    cwd = os.getcwd()
    rng = random.Random(42)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        try:
            os.chdir(tmp)
            for app in APPS:
                with zipfile.ZipFile(dist / f"{app}.zip") as archive:
                    archive.extractall(app)
            with (dist / "control.jsonl").open("w") as out, mss.MSS() as screen:
                guard = Guard()
                expected = {}
                for trial in range(11):
                    apps = list(APPS)
                    rng.shuffle(apps)
                    for app in apps:
                        modes = [True, False]
                        rng.shuffle(modes)
                        for portable in modes:
                            row = {
                                "app": app,
                                "trial": trial,
                                "portable": portable,
                                "revision": revision,
                                "machine": "hosted-windows",
                                "publishable": False,
                            }
                            key = app, portable
                            try:
                                if not trial:
                                    row["calibration_failures"] = []
                                    for delay in (3, 6, 9):
                                        pair = calibrate(
                                            app, guard, screen, portable, delay
                                        )
                                        if isinstance(pair, tuple):
                                            expected[key] = pair
                                            break
                                        row["calibration_failures"].append(pair)
                                    row["calibrated"] = key in expected
                                elif key in expected:
                                    args = app, guard, screen, expected[key]
                                    probe(*args, portable=portable)
                                    stages = {}
                                    row["warm_ms"] = probe(
                                        *args, portable=portable, stages=stages
                                    )
                                    row.update(stages)
                                else:
                                    row["error"] = "No calibration"
                            except RuntimeError as exc:
                                guard.check()
                                row["error"] = str(exc)
                            print(json.dumps(row), file=out, flush=True)
                    print("Control round", trial, flush=True)
        finally:
            os.chdir(cwd)
