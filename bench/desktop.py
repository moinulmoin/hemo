"""Measure packaged Notes builds on an isolated, fixed-layout desktop."""

import argparse
import contextlib
import json
import os
import platform
import random
import signal
import subprocess
import tarfile
import tempfile
from pathlib import Path
from time import perf_counter as now
from time import sleep

import mss
import psutil
from builds import build, path
from pynput import keyboard, mouse

SYSTEM = {"Darwin": "macos", "Windows": "windows", "Linux": "linux"}[platform.system()]


def sizes(spec, emit):
    payload = [path(s) for s in spec["payload"]]
    total = 0
    with tempfile.TemporaryFile() as out:
        with tarfile.open(mode="w:xz", fileobj=out, preset=6) as archive:
            for p in payload:
                archive.add(p, arcname=p.name)
            total = sum(m.size for m in archive.getmembers() if m.isfile())
        emit("installed_bytes", total, method="logical_payload")
        emit("download_bytes", out.tell(), method="tar.xz-6")


@contextlib.contextmanager
def session(spec, home):
    env = dict(os.environ)
    for key in [
        "NODE_OPTIONS",
        "WAYLAND_DISPLAY",
        "XDG_CACHE_HOME",
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
    ]:
        env.pop(key, None)
    env.update(HOME=home, APP_FILES_DIR=home)
    exe = path(spec["exe"])
    start = now()
    proc = subprocess.Popen(
        [str(exe)],
        cwd=home,
        env=env,
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        yield psutil.Process(proc.pid), start
    finally:
        if SYSTEM == "windows":
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                check=False,
                stdout=subprocess.DEVNULL,
            )
        else:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(timeout=5)
        sleep(0.3)


class Probe:
    def __init__(self, spec, screen):
        self.spec, self.screen = spec, screen
        self.mouse, self.keys = mouse.Controller(), keyboard.Controller()
        self.button = mouse.Button.left

    def pixels(self):
        return bytes(self.screen.grab(tuple(self.spec["list"])).bgra)

    def type(self):
        self.mouse.position = tuple(self.spec["search"])
        self.mouse.click(self.button)
        self.keys.tap("9")

    def calibrate(self, home):
        self.mouse.position = tuple(self.spec["search"])
        for delay in (3, 6):
            with session(self.spec, home):
                sleep(delay)
                self.empty = self.pixels()
                self.type()
                sleep(0.7)
                self.filtered = self.pixels()
                if self.empty == self.filtered:
                    continue
                self.keys.tap(keyboard.Key.backspace)
                sleep(0.7)
                if self.empty == self.pixels():
                    return
        raise ValueError(
            f"{self.spec['exe']}: search did not filter and reset; check coordinates"
        )

    def launch(self, home):
        self.mouse.position = tuple(self.spec["search"])
        with session(self.spec, home) as (proc, start):
            attempts, last = 0, 0
            while now() - start < 15 and proc.is_running():
                rows = self.pixels()
                if attempts and rows == self.filtered:
                    return (now() - start) * 1000, attempts
                if rows == self.empty and now() - last > 0.3:
                    self.type()
                    attempts += 1
                    last = now()
                sleep(0.002)
            raise TimeoutError("no verified search result")

    def scroll(self, emit):
        x, y, r, b = self.spec["list"]
        self.mouse.position = ((x + r) // 2, (y + b) // 2)
        sleep(0.3)
        old = self.pixels()
        start = tick = now()
        previous = None
        intervals = []
        while now() - start < 2:
            if now() >= tick:
                self.mouse.scroll(0, -1)
                tick += 0.0167
            new = self.pixels()
            t = now()
            if old != new:
                if previous is not None:
                    intervals.append((t - previous) * 1000)
                previous, old = t, new
            sleep(0.001)
        if not intervals:
            emit(
                "scroll_frame_ms",
                code="NoMotion",
                message="No visible scroll intervals",
            )
        for ms in intervals:
            emit("scroll_frame_ms", ms, method="visible_pixel_change")


def idle(proc, emit, args, app):
    def tree():
        return [proc, *proc.children(recursive=True)]

    def cpu():
        return {p.pid: sum(p.cpu_times()[:2]) for p in tree()}

    key = {
        "linux": "idle_pss_bytes",
        "windows": "idle_private_bytes",
        "macos": "idle_uss_bytes",
    }[SYSTEM]
    if SYSTEM == "macos" and app not in ("blood", "electron", "flutter"):
        for metric in (key, "idle_cpu_pct"):
            emit(
                metric,
                code="Unsupported",
                message="macOS WebKit helpers require independent attribution",
            )
        return
    try:
        memory = {}
        for p in tree():
            if SYSTEM == "linux" and args.sudo_pss:
                data = subprocess.check_output(
                    ["sudo", "-n", "cat", f"/proc/{p.pid}/smaps_rollup"], text=True
                )
                memory[p.pid] = next(
                    int(s.split()[1]) * 1024
                    for s in data.splitlines()
                    if s.startswith("Pss:")
                )
            elif SYSTEM == "linux":
                memory[p.pid] = p.memory_full_info().pss
            elif SYSTEM == "windows":
                memory[p.pid] = p.memory_info().private
            else:
                memory[p.pid] = p.memory_full_info().uss
        if memory.keys() != {p.pid for p in tree()}:
            raise ValueError("tree changed during memory sampling")
        emit(key, sum(memory.values()), processes=memory)
    except (
        psutil.Error,
        OSError,
        ValueError,
        StopIteration,
        subprocess.SubprocessError,
        NotImplementedError,
    ) as e:
        emit(key, code=type(e).__name__, message=str(e))
    try:
        before = cpu()
        start = now()
        sleep(args.cpu_seconds)
        after = cpu()
        if before.keys() != after.keys():
            raise ValueError("tree changed during CPU sampling")
        emit(
            "idle_cpu_pct",
            100 * sum(after[i] - v for i, v in before.items()) / (now() - start),
        )
    except (psutil.Error, ValueError, NotImplementedError) as e:
        emit("idle_cpu_pct", code=type(e).__name__, message=str(e))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("config", type=Path)
    p.add_argument("--machine", required=True)
    p.add_argument("--disposable", action="store_true", required=True)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--rounds", type=int, default=20)
    p.add_argument("--idle-seconds", type=float, default=30)
    p.add_argument("--cpu-seconds", type=float, default=5)
    p.add_argument("--sudo-pss", action="store_true")
    p.add_argument("--drop-caches", action="store_true")
    p.add_argument("--prebuilt", action="store_true")
    args = p.parse_args()
    config = json.loads(args.config.read_text())
    if (
        config["platform"] != SYSTEM
        or min(args.rounds, args.idle_seconds, args.cpu_seconds) <= 0
    ):
        p.error("check operating system and durations")
    common = {
        "machine": args.machine,
        "platform": SYSTEM,
        "publishable": False,
        "seed": args.seed,
        "os": platform.platform(),
        "graphics": config["graphics"],
        "rounds": args.rounds,
        "idle_s": args.idle_seconds,
        "cpu_s": args.cpu_seconds,
    }
    rng = random.Random(args.seed)
    apps = list(config["apps"])
    rng.shuffle(apps)

    def emit(metric, value=None, *, code=None, message=None, **extra):
        row = dict(common, app=app, metric=metric, value=value, trial=trial, **extra)
        if code:
            row["error"] = {"code": code, "message": message}
        print(json.dumps(row), flush=True)

    trial = 0
    with contextlib.ExitStack() as stack:
        screen = stack.enter_context(mss.MSS())
        homes, probes = {}, {}
        for app in apps:
            spec = config["apps"][app]
            if args.prebuilt or "build" not in spec:
                for key in ["clean_ms", "change_ms"]:
                    emit(key, code="Unsupported", message="prebuilt")
            else:
                build(spec, emit)
            sizes(spec, emit)
            emit(
                "gpu_bytes",
                code="Unsupported",
                message="per-app GPU attribution unavailable",
            )
            homes[app] = stack.enter_context(tempfile.TemporaryDirectory())
            probe = probes[app] = Probe(spec, screen)
            probe.calibrate(homes[app])
            with session(spec, homes[app]) as (proc, _start):
                sleep(args.idle_seconds)
                if probe.pixels() != probe.empty:
                    raise ValueError(f"{app} did not return to a stable idle list")
                idle(proc, emit, args, app)
                probe.scroll(emit)
        for trial in range(1, args.rounds + 1):
            pairs = [(a, m) for a in apps for m in ("warm_ms", "cold_ms")]
            rng.shuffle(pairs)
            for order, (app, metric) in enumerate(pairs):
                try:
                    if metric == "cold_ms":
                        if SYSTEM != "linux" or not args.drop_caches:
                            emit(
                                metric,
                                code="Unsupported",
                                message="file cache eviction not enabled",
                                order=order,
                            )
                            continue
                        os.sync()
                        subprocess.run(
                            ["sudo", "-n", "tee", "/proc/sys/vm/drop_caches"],
                            input=b"3\n",
                            check=True,
                            stdout=subprocess.DEVNULL,
                        )
                    else:
                        probes[app].launch(homes[app])
                    elapsed, attempts = probes[app].launch(homes[app])
                    emit(metric, elapsed, order=order, attempts=attempts)
                except (TimeoutError, subprocess.SubprocessError, psutil.Error) as e:
                    emit(metric, code=type(e).__name__, message=str(e), order=order)


if __name__ == "__main__":
    main()
