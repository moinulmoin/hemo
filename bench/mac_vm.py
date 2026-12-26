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
from AppKit import NSApplicationActivateIgnoringOtherApps, NSRunningApplication
from desktop import Probe, idle, session
from PIL import Image, ImageChops, ImageStat
from pynput import keyboard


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


class MacProbe(Probe):
    def locate(self, proc):
        x, y = window(proc)
        self.spec["search"] = [x + 73, y + (122 if self.spec["blood"] else 64)]
        top = y + (166 if self.spec["blood"] else 108)
        self.spec["list"] = [x + 18, top, x + 158, top + 26]
        running = NSRunningApplication.runningApplicationWithProcessIdentifier_(
            proc.pid
        )
        if running is not None:
            running.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
        self.mouse.position = tuple(self.spec["search"])

    def image(self):
        shot = self.screen.grab(tuple(self.spec["list"]))
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX").convert("L")

    @staticmethod
    def distance(a, b):
        return ImageStat.Stat(ImageChops.difference(a, b)).rms[0]

    def calibrate(self, home):
        for delay in (3, 6):
            with session(self.spec, home) as (proc, _):
                self.locate(proc)
                time.sleep(delay)
                self.empty = self.image()
                self.type()
                time.sleep(0.9)
                self.filtered = self.image()
                self.sep = self.distance(self.empty, self.filtered)
                self.keys.tap(keyboard.Key.backspace)
                time.sleep(0.9)
                if (
                    self.sep >= 4
                    and self.distance(self.empty, self.image()) < self.sep * 0.2
                ):
                    return
        raise ValueError("Filter did not restore the initial list")

    def launch(self, home):
        with session(self.spec, home) as (proc, start):
            self.locate(proc)
            attempts = 0
            last = 0
            best_empty = best_filtered = 255
            while time.perf_counter() - start < 8 and proc.is_running():
                image = self.image()
                empty = self.distance(image, self.empty)
                filtered = self.distance(image, self.filtered)
                best_empty = min(best_empty, empty)
                if attempts:
                    best_filtered = min(best_filtered, filtered)
                    if filtered < self.sep * 0.2 and empty > self.sep * 0.75:
                        return (time.perf_counter() - start) * 1000, attempts
                if empty < self.sep * 0.2 and time.perf_counter() - last > 1:
                    self.type()
                    last = time.perf_counter()
                    attempts += 1
                time.sleep(0.002)
            raise TimeoutError(
                f"attempts={attempts}, distances={best_empty:.1f},{best_filtered:.1f}, separation={self.sep:.1f}"
            )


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
                    window(proc)
                except (RuntimeError, TimeoutError, psutil.Error) as exc:
                    emit("window_ms", code=type(exc).__name__)
                    emit("warm_ms", code="NoWindow")
                    continue
                visible.append(app)
                time.sleep(30)
                idle(proc, emit, settings, app)
                if app != "tauri":
                    try:
                        processes = [proc, *proc.children(recursive=True)]
                        emit(
                            "idle_rss_sum_bytes",
                            sum(p.memory_info().rss for p in processes),
                            process_count=len(processes),
                        )
                    except psutil.Error as exc:
                        emit("idle_rss_sum_bytes", code=type(exc).__name__)
                if can_probe:
                    spec["blood"] = app == "blood"
                    probe = MacProbe(spec, screen)
                    probe.locate(proc)
                    probe.scroll(emit)
            if can_probe:
                try:
                    probe.calibrate(homes[app])
                    probes[app] = probe
                except (ValueError, RuntimeError, TimeoutError, psutil.Error):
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
                    emit(
                        key,
                        code=type(exc).__name__,
                        order=order,
                        message=str(exc) if isinstance(exc, TimeoutError) else None,
                    )
