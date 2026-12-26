"""Host-only measurements. A visible window is never a proxy for accepted input."""

import json
import random
import tempfile
import time
from contextlib import ExitStack
from types import SimpleNamespace

import mss
import psutil
import Quartz
from desktop import Probe, idle, session


def window(proc):
    deadline = time.perf_counter() + 10
    while time.perf_counter() < deadline:
        if not proc.is_running() or proc.status() == psutil.STATUS_ZOMBIE:
            raise RuntimeError("App exited")
        for item in (
            Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0)
            or []
        ):
            if item["kCGWindowOwnerPID"] == proc.pid and item["kCGWindowLayer"] == 0:
                box = item["kCGWindowBounds"]
                if box["Width"] >= 500 and box["Height"] >= 300:
                    return int(box["X"]), int(box["Y"])
        time.sleep(0.01)
    raise TimeoutError("No visible application window")


def measure(apps, raw, revision):
    can_probe = (
        Quartz.CGPreflightScreenCaptureAccess() and Quartz.CGPreflightPostEventAccess()
    )
    settings = SimpleNamespace(cpu_seconds=5, sudo_pss=False)

    def emit(metric, value=None, code=None, message=None, **more):
        row = dict(
            platform="macos",
            machine="hosted-macos",
            app=app,
            revision=revision,
            metric=metric,
            value=value,
            trial=trial,
            publishable=False,
            **more,
        )
        if code:
            row["error"] = {"code": code, "message": message or "Unavailable"}
        print(json.dumps(row), file=raw, flush=True)

    with ExitStack() as stack:
        screen = stack.enter_context(mss.MSS()) if can_probe else None
        homes = {a: stack.enter_context(tempfile.TemporaryDirectory()) for a in apps}
        specs = {a: {"exe": e} for a, e in apps.items()}
        probes = {}
        visible = []
        trial = 0
        for app, spec in specs.items():
            emit("gpu_bytes", code="Unsupported")
            emit("cold_ms", code="NoCacheControl")
            with session(spec, homes[app]) as (proc, _):
                try:
                    x, y = window(proc)
                except (RuntimeError, TimeoutError, psutil.Error) as exc:
                    emit("window_ms", code=type(exc).__name__)
                    emit("warm_ms", code="NoWindow")
                    continue
                visible.append(app)
                time.sleep(30)
                idle(proc, emit, settings, app)
                if can_probe:
                    x += 18
                    y += 28
                    top = y + (138 if app == "blood" else 80)
                    spec.update(
                        search=[x + 55, y + (94 if app == "blood" else 36)],
                        list=[x, top, x + 140, top + 26],
                    )
                    probe = Probe(spec, screen)
                    probe.scroll(emit)
            if can_probe:
                try:
                    probe.calibrate(homes[app])
                    probes[app] = probe
                except (ValueError, psutil.Error):
                    emit("warm_ms", code="UnstableCalibration")
            else:
                emit("warm_ms", code="NoScreenOrInputPermission")
                emit("scroll_frame_ms", code="NoScreenOrInputPermission")
        rng = random.Random(42)
        for trial in range(1, 21):
            rng.shuffle(visible)
            for order, app in enumerate(visible):
                key = "warm_ms" if app in probes else "window_ms"
                try:
                    if app in probes:
                        probes[app].launch(homes[app])
                        elapsed, attempts = probes[app].launch(homes[app])
                        emit(key, elapsed, order=order, attempts=attempts)
                    else:
                        with session(specs[app], homes[app]) as (proc, start):
                            window(proc)
                            emit(key, (time.perf_counter() - start) * 1000, order=order)
                except (psutil.Error, RuntimeError, TimeoutError) as exc:
                    emit(key, code=type(exc).__name__, order=order)
