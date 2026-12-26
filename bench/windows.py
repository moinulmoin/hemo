"""Run the four CI zip payloads on a reserved, unlocked Windows desktop."""

import argparse
import contextlib
import ctypes as c
import hashlib
import itertools
import json
import os
import random
import subprocess
import time
import zipfile
from ctypes import wintypes as w
from pathlib import Path

import mss
import psutil

user = c.windll.user32
user.SetProcessDpiAwarenessContext(c.c_void_p(-4))
user.GetForegroundWindow.restype = w.HWND
user.WindowFromPoint.restype = w.HWND
user.GetAncestor.restype = w.HWND
user.GetAncestor.argtypes = (w.HWND, w.UINT)
user.WindowFromPoint.argtypes = (w.POINT,)
user.GetDpiForWindow.argtypes = (w.HWND,)
clock = time.perf_counter
APPS = {
    "blood": "Notes.exe",
    "electron": "Notes.exe",
    "tauri": "notes.exe",
    "flutter": "notes.exe",
}


class LastInput(c.Structure):
    _fields_ = [("size", w.UINT), ("tick", w.DWORD)]


def last_input():
    value = LastInput(c.sizeof(LastInput), 0)
    if not user.GetLastInputInfo(c.byref(value)):
        raise RuntimeError("Input state unavailable")
    return value.tick


class Guard:
    def __init__(self):
        self.last = last_input()
        if (c.windll.kernel32.GetTickCount() - self.last) % (2**32) < 5000:
            raise RuntimeError("Desktop is in use")
        self.check()

    def check(self, hwnd=None):
        if last_input() != self.last:
            raise RuntimeError("External input; discard run")
        if not user.GetForegroundWindow():
            raise RuntimeError("Desktop unavailable")
        if hwnd and user.GetForegroundWindow() != hwnd:
            raise RuntimeError("Lost foreground window")

    def position(self, hwnd, x, y):
        self.check(hwnd)
        if not user.SetCursorPos(x, y):
            raise RuntimeError("Cannot position cursor")
        self.last = last_input()
        child = user.WindowFromPoint(w.POINT(x, y))
        if user.GetAncestor(child, 2) != hwnd:
            raise RuntimeError("Target obscured")

    def search(self, hwnd, point):
        self.position(hwnd, *point)
        user.mouse_event(2, 0, 0, 0, 0)
        user.mouse_event(4, 0, 0, 0, 0)
        self.last = last_input()
        self.key(hwnd, 0x39)

    def key(self, hwnd, key):
        self.check(hwnd)
        user.keybd_event(key, 0, 0, 0)
        user.keybd_event(key, 0, 2, 0)
        self.last = last_input()


def primary(pid):
    windows = []

    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def visit(hwnd, _):
        owner = w.DWORD()
        user.GetWindowThreadProcessId(hwnd, c.byref(owner))
        rect = w.RECT()
        if (
            owner.value == pid
            and user.IsWindowVisible(hwnd)
            and user.GetClientRect(hwnd, c.byref(rect))
            and rect.right >= 500
            and rect.bottom >= 300
        ):
            windows.append(hwnd)
            return False
        return True

    user.EnumWindows(visit, 0)
    return windows[0] if windows else None


@contextlib.contextmanager
def launch(app, guard, *, portable=True, stages=None):
    guard.check()
    exe = Path(app, APPS[app]).resolve()
    home = Path("profiles", app).resolve()
    home.mkdir(parents=True, exist_ok=True)
    env = dict(
        os.environ,
        NOTES_PORTABLE_DIR=str(home),
        APP_FILES_DIR=str(home),
        TEMP=str(home),
        TMP=str(home),
        WEBVIEW2_USER_DATA_FOLDER=str(home / "webview"),
    )
    args = [str(exe)]
    if not portable:
        env = os.environ.copy()
    elif app == "electron":
        args.append(f"--user-data-dir={home}")
    start = clock()
    child = subprocess.Popen(
        args, env=env, cwd=home, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        proc = psutil.Process(child.pid)
        while not (hwnd := primary(child.pid)):
            if child.poll() is not None or clock() - start > 15:
                raise RuntimeError(f"{app} failed to show a window")
            time.sleep(0.005)
        visible = clock()
        guard.check()
        point = w.POINT(0, 0)
        if not user.ClientToScreen(hwnd, c.byref(point)):
            raise RuntimeError("No window origin")
        scale = user.GetDpiForWindow(hwnd) / 96

        def pos(x, y):
            return point.x + round(x * scale), point.y + round(y * scale)

        if not user.SetWindowPos(hwnd, w.HWND(-1), 0, 0, 0, 0, 19):
            raise RuntimeError("Cannot raise benchmark window")
        x, y = pos(400, 8)
        while user.GetAncestor(user.WindowFromPoint(w.POINT(x, y)), 2) != hwnd:
            guard.check()
            if clock() - start > 10:
                raise RuntimeError("Target obscured")
            time.sleep(0.005)
        guard.check()
        if user.GetForegroundWindow() != hwnd:
            if not user.SetCursorPos(x, y):
                raise RuntimeError("Cannot position cursor")
            guard.last = last_input()
            if user.GetAncestor(user.WindowFromPoint(w.POINT(x, y)), 2) != hwnd:
                raise RuntimeError("Target obscured")
            user.mouse_event(2, 0, 0, 0, 0)
            user.mouse_event(4, 0, 0, 0, 0)
            guard.last = last_input()
            while user.GetForegroundWindow() != hwnd:
                guard.check()
                if clock() - start > 10:
                    raise RuntimeError("Cannot activate benchmark window")
                time.sleep(0.005)
        guard.check(hwnd)
        if stages is not None:
            stages["window_ms"] = (visible - start) * 1000
            stages["activation_ms"] = (clock() - visible) * 1000
        top = 136 if app == "blood" else 84
        box = (*pos(20, top), *pos(155, top + 24))
        search = pos(80, 94 if app == "blood" else 36)
        yield proc, hwnd, box, search, start
    finally:
        if child.poll() is None:
            subprocess.run(
                ["taskkill", "/PID", str(child.pid), "/T", "/F"],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            child.wait(timeout=5)
        time.sleep(0.35)


def cpu(proc):
    return {
        p.pid: sum(p.cpu_times()[:2]) for p in [proc, *proc.children(recursive=True)]
    }


def idle(proc, emit):
    processes = [proc, *proc.children(recursive=True)]
    mem = {p.pid: p.memory_info().private for p in processes}
    before = cpu(proc)
    start = clock()
    time.sleep(5)
    after = cpu(proc)
    if not before.keys() == after.keys() == mem.keys():
        raise RuntimeError("Idle process churn")
    emit("idle_private_bytes", sum(mem.values()), processes=len(mem))
    emit(
        "idle_cpu_pct",
        100 * sum(after[i] - v for i, v in before.items()) / (clock() - start),
    )
    emit("gpu_bytes", error={"code": "Unsupported", "message": "No GPU accounting"})


def calibrate(app, guard, screen, emit):
    with launch(app, guard) as (proc, hwnd, box, search, _):
        time.sleep(3)
        guard.position(hwnd, *search)
        time.sleep(0.3)
        original = screen.grab(box).rgb
        guard.search(hwnd, search)
        time.sleep(0.8)
        filtered = screen.grab(box).rgb
        guard.key(hwnd, 8)
        time.sleep(0.8)
        if original == filtered or original != screen.grab(box).rgb:
            raise RuntimeError(f"{app} search calibration failed")
    with launch(app, guard) as (proc, hwnd, box, search, _):
        guard.position(hwnd, *search)
        time.sleep(30)
        guard.check(hwnd)
        if original != screen.grab(box).rgb:
            raise RuntimeError(f"{app} unstable list")
        idle(proc, emit)
        guard.position(hwnd, box[0] + 40, box[1] + 10)
        time.sleep(0.4)
        old = screen.grab(box).rgb
        tick = start = clock()
        times = []
        while clock() - start < 2:
            guard.check(hwnd)
            if clock() >= tick:
                user.mouse_event(0x0800, 0, 0, -120, 0)
                guard.last = last_input()
                tick += 1 / 60
            pixels = screen.grab(box).rgb
            if pixels != old:
                times.append(clock())
                old = pixels
            time.sleep(0.001)
        if len(times) < 3:
            emit(
                "scroll_frame_ms",
                error={"code": "NoMotion", "message": "No scroll observed"},
            )
        for a, b in itertools.pairwise(times):
            emit("scroll_frame_ms", (b - a) * 1000, method="visible_pixel_change")
    return original, filtered


def probe(app, guard, screen, expected, *, portable=True, stages=None):
    with launch(app, guard, portable=portable, stages=stages) as (
        _,
        hwnd,
        box,
        search,
        start,
    ):
        guard.position(hwnd, *search)
        sent = False
        while clock() - start < 15:
            guard.check(hwnd)
            row = screen.grab(box).rgb
            if sent and stages is not None and row != expected[0]:
                stages.setdefault("first_change_ms", (clock() - sent) * 1000)
            if sent and row == expected[1]:
                elapsed = (clock() - start) * 1000
                if stages is not None:
                    stages["response_ms"] = elapsed - (sent - start) * 1000
                return elapsed
            if not sent and row == expected[0]:
                sent = clock()
                if stages is not None:
                    stages["settle_ms"] = (sent - start) * 1000 - sum(stages.values())
                guard.search(hwnd, search)
            time.sleep(0.002)
        raise RuntimeError(f"{app} search not verified")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reserved", required=True, action="store_true")
    parser.add_argument("--revision", required=True)
    parser.add_argument("--fixture-revision")
    args = parser.parse_args()
    guard = Guard()
    rng = random.Random(42)
    apps = list(APPS)
    rng.shuffle(apps)
    expected = {}
    trial = 0
    with Path("samples.jsonl").open("x") as out, mss.MSS() as screen:

        def emit(metric, value=None, **more):
            print(
                json.dumps(
                    dict(
                        platform="windows",
                        machine="reserved-gpu",
                        app=app,
                        revision=args.revision
                        if app == "blood"
                        else args.fixture_revision or args.revision,
                        metric=metric,
                        value=value,
                        seed=42,
                        trial=trial,
                        publishable=False,
                        **more,
                    )
                ),
                file=out,
                flush=True,
            )

        for app in apps:
            print("calibrating", app, flush=True)
            archive = Path(f"{app}.zip")
            with zipfile.ZipFile(archive) as bundle:
                bundle.extractall(app)
                size = sum(i.file_size for i in bundle.infolist())
            with archive.open("rb") as source:
                emit(
                    "download_bytes",
                    archive.stat().st_size,
                    sha256=hashlib.file_digest(source, "sha256").hexdigest(),
                )
            emit("installed_bytes", size)
            emit(
                "cold_ms",
                error={
                    "code": "NoCacheControl",
                    "message": "No system changes permitted",
                },
            )
            expected[app] = calibrate(app, guard, screen, emit)
        for trial in range(1, 21):
            rng.shuffle(apps)
            for order, app in enumerate(apps):
                probe(app, guard, screen, expected[app])
                elapsed = probe(app, guard, screen, expected[app])
                emit("warm_ms", elapsed, order=order)
            print("completed", trial, flush=True)
    Path("samples.jsonl").rename("windows.jsonl")


if __name__ == "__main__":
    main()
