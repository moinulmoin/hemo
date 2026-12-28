#!/usr/bin/env python3
"""Background-only Messages comparison. Run from this folder with python3 compare.py."""
import base64
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import secrets
import shutil
import signal
from statistics import median
import struct
import subprocess as sp
import sys
import tempfile
import time

APPS = ["oneg", "electron", "tauri", "flutter"]
PREFIX = "org.messagescomparison.v014."
HERE = Path(__file__).resolve().parent
SMOKE = sys.argv[1:] == ["--smoke"] and os.environ.get("GITHUB_ACTIONS") == "true"
if (sys.argv[1:] and not SMOKE) or sys.platform != "darwin" or platform.machine() != "arm64":
    raise SystemExit("Use python3 compare.py on an arm64 Mac with the installed cua-driver.")
os.chdir(HERE)
lib = C.CDLL("/usr/lib/libproc.dylib")
system = C.CDLL("/usr/lib/libSystem.B.dylib")
responsible = system.responsibility_get_pid_responsible_for_pid
ticks = (C.c_uint32 * 2)()
if system.mach_timebase_info(ticks) or not all(ticks):
    raise SystemExit("Cannot read Mach timebase")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def call(tool, **args):
    res = rpc("tools/call", name=tool, arguments=dict(args, session=session))
    data = res.get("structuredContent", {})
    require(not res.get("isError"), f"{tool} failed: {data.get('code', 'driver error')}")
    for part in res.get("content", []):
        if part["type"] == "image":
            data["png"] = base64.b64decode(part["data"])
    return data


def rpc(method, **params):
    msg = dict(jsonrpc="2.0", method=method, params=params)
    if not method.startswith("notifications"):
        msg["id"] = time.monotonic_ns() // 1000
    print(json.dumps(msg), file=driver.stdin, flush=True)
    if "id" in msg:
        signal.alarm(50)
        try:
            for line in driver.stdout:
                reply = json.loads(line)
                if reply.get("id") == msg["id"]:
                    require("result" in reply, method + " refused")
                    return reply["result"]
            raise RuntimeError("Driver exited")
        finally:
            signal.alarm(0)


def processes():
    paths = {}
    buf = C.create_string_buffer(4096)
    for line in sp.check_output(["ps", "-axo", "pid=,ppid="], text=True).splitlines():
        pid, parent = map(int, line.split())
        if lib.proc_pidpath(pid, buf, len(buf)) > 0:
            paths[pid] = (parent, os.fsdecode(buf.value))
    return paths


def usage(pid):
    info = (C.c_uint64 * 128)()
    require(lib.proc_pid_rusage(pid, 4, info) == 0 and info[9] and info[10], "Process accounting unavailable")
    return dict(cpu_ticks=info[2] + info[3], footprint_bytes=info[9], start=info[10])


def sample(app, bundle, root):
    procs = processes()
    require(root in procs and procs[root][1].startswith(str(bundle) + "/"), "App exited or changed")
    owner = responsible(root)
    require(owner > 0, "Missing responsible process")
    born = usage(root)["start"]
    group = {root}
    for pid, (_, path) in procs.items():
        if path.startswith(str(bundle) + "/"):
            group.add(pid)
        elif "/com.apple.WebKit." in path and responsible(pid) == owner and usage(pid)["start"] >= born:
            group.add(pid)
    while True:
        children = {p for p, (parent, _) in procs.items() if parent in group} - group
        if not children:
            break
        group |= children
    result = {p: dict(name=Path(procs[p][1]).name, **usage(p)) for p in sorted(group)}
    names = [row["name"] for row in result.values()]
    if app == "tauri":
        expected = ["WebContent", "Networking"] + ([] if SMOKE else ["GPU"])
        for role in expected:
            require(any(n.startswith("com.apple.WebKit." + role) for n in names), "Missing WebKit " + role)
    if app == "electron":
        require(len(names) >= 4 and any("Renderer" in n for n in names), "Missing Chromium helpers")
    return result, time.monotonic()


def check_window(pid, wid, frame):
    ws = call("list_windows", pid=pid)["windows"]
    w = next((w for w in ws if w["window_id"] == wid), {})
    require(w.get("is_on_screen") and w.get("on_current_space") and
            all(w["bounds"][k] == v for k, v in frame.items()), "Window moved, hidden or wrong size")
    require(any(a["pid"] == pid and a["active"] is False for a in call("list_apps")["apps"]),
            "App not in background")


def painted(pid, wid):
    snap = call("get_window_state", pid=pid, window_id=wid, include_accessibility_tree=False,
                include_screenshot=True, display_only=True, screenshot_format="png")
    require(snap.get("screenshot_frame_valid") and snap["coordinate_frame"] == "window" and
            snap["window_id"] == wid and snap["pid"] == pid and "png" in snap, "No verified window image")
    with tempfile.TemporaryDirectory(dir=scratch) as d:
        png, bmp = Path(d) / "window.png", Path(d) / "window.bmp"
        png.write_bytes(snap["png"])
        sp.check_output(["sips", "-z", "58", "82", "-s", "format", "bmp", png, "--out", bmp])
        b = bmp.read_bytes()
    offset = struct.unpack_from("<I", b, 10)[0]
    step = struct.unpack_from("<H", b, 28)[0] // 8
    require(b[:2] == b"BM" and step in (3, 4), "No bitmap")
    stride = (82 * step + 3) & ~3
    for left, right in [(2, 28), (32, 79)]:
        blue = [b[offset + y * stride + x * step] for y in range(9, 49) for x in range(left, right)]
        if max(blue) - min(blue) < 50 or sum(v >= 150 for v in blue) < 8:
            return False
    return True


def stop(bundle):
    for i in range(55):
        owned = [p for p, (_, path) in processes().items() if path.startswith(str(bundle) + "/")]
        if not owned:
            return
        if i in (0, 40):
            for pid in owned:
                try:
                    os.kill(pid, signal.SIGTERM if not i else signal.SIGKILL)
                except ProcessLookupError:
                    pass
        time.sleep(.1)
    raise RuntimeError("App did not shut down")


def measure(app, warmup):
    bundle = bundles[app]
    require(not any(a.get("running") and a.get("bundle_id") == PREFIX + app
                    for a in call("list_apps")["apps"]), "App already running")
    try:
        launch = call("launch_app", name=str(bundle), creates_new_application_instance=True)
        pid = launch["pid"]
        require(launch.get("self_activation_suppressed") and launch["bundle_id"] == PREFIX + app,
                "Background launch not confirmed")
        frame = dict(x=display["x"] + 40, y=display["y"] + 40, width=820, height=580)
        for _ in range(50):
            wins = [w for w in call("list_windows", pid=pid)["windows"] if w.get("layer") == 0
                    and w["bounds"]["height"] >= 300 and w["bounds"]["width"] >= 300]
            if wins:
                break
            time.sleep(.1)
        require(len(wins) == 1, "No unique Messages window")
        wid = wins[0]["window_id"]
        call("set_window_frame", pid=pid, window_id=wid, **frame)
        check_window(pid, wid, frame)
        for _ in range(10):
            if painted(pid, wid):
                break
            time.sleep(.2)
        else:
            raise RuntimeError("Sidebar or conversation did not paint")
        painted_at = time.monotonic()
        time.sleep(3)
        memory, _ = sample(app, bundle, pid)
        if warmup:
            return
        time.sleep(max(0, painted_at + 10 - time.monotonic()))
        start, t0 = sample(app, bundle, pid)
        time.sleep(5)
        end, t1 = sample(app, bundle, pid)
        check_window(pid, wid, frame)
        state = call("get_window_state", pid=pid, window_id=wid, include_screenshot=False,
                     include_accessibility_tree=True, max_elements=2000, timeout_ms=5000)
        require(not re.search("text ?(field|area|input)|search ?field|combobox|edittext",
                              str(state.get("focused_element")), re.I), "Text input focused")
        require(start.keys() == end.keys() and all(start[p]["start"] == end[p]["start"] and
                start[p]["cpu_ticks"] <= end[p]["cpu_ticks"] for p in start), "Unstable helper set")
        cpu = {p: end[p]["cpu_ticks"] - start[p]["cpu_ticks"] for p in start}
        return dict(app=app, memory_mb=sum(v["footprint_bytes"] for v in memory.values()) / 1e6,
                    processes=memory, idle_start_after_paint_s=t0 - painted_at, idle_duration_s=t1 - t0,
                    idle_ticks=cpu, idle_processes={p: start[p]["name"] for p in start},
                    idle_pct=sum(cpu.values()) * ticks[0] / ticks[1] / 1e9 / (t1 - t0) * 100)
    finally:
        stop(bundle)


def data_paths():
    library = Path.home() / "Library"
    for key in [PREFIX + a for a in APPS] + ["MessagesComparison014"]:
        for folder in ("Application Support", "Application Scripts", "Caches", "Logs", "WebKit", "HTTPStorages", "Containers"):
            yield library / folder / key
        recent = library / "Application Support/com.apple.sharedfilelist/com.apple.LSSharedFileList.ApplicationRecentDocuments"
        for suffix in (".sfl2", ".sfl3", ".sfl4"):
            yield recent / (key + suffix)
        yield library / "Preferences" / (key + ".plist")
        yield library / "Saved Application State" / (key + ".savedState")
        yield library / "HTTPStorages" / (key + ".binarycookies")


def compare():
    cpu = sp.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
    report = dict(cpu=cpu, macOS=platform.mac_ver()[0], smoke=SMOKE, mach_timebase=list(ticks),
                  sizes=build["apps"], source=build["source"], samples=[], summary={})
    if not SMOKE:
        for app in APPS:
            print("Warm-up:", app, flush=True)
            measure(app, True)
    for r in range(2 if SMOKE else 8):
        k = r % len(APPS)
        for app in APPS[k:] + APPS[:k]:
            print("Round", r + 1, app, flush=True)
            row = measure(app, False)
            report["samples"].append(dict(round=r + 1, **row))
            print("Processes:", [s["name"] for s in row["processes"].values()], flush=True)
            output.write_text(json.dumps(report, indent=2) + "\n")
    for app in APPS:
        report["summary"][app] = {}
        for key in ("memory_mb", "idle_pct"):
            values = [s[key] for s in report["samples"] if s["app"] == app]
            report["summary"][app][key] = dict(median=median(values), low=min(values), high=max(values))
        if not SMOKE:
            print(app, report["summary"][app])
    output.write_text(json.dumps(report, indent=2) + "\n")


def interrupt(*_):
    raise KeyboardInterrupt


sp.run(["shasum", "-a", "256", "-c", "SHA256SUMS"], check=True)
output = HERE / "results.json"
require(not output.exists(), "Move the previous results.json first")
build = json.loads(Path("build.json").read_text())
binary = "/Applications/CuaDriver.app/Contents/MacOS/cua-driver"
command = ["cua-driver" if SMOKE else binary, "mcp", "--legacy-mcp"]
if SMOKE:
    command.append("--direct")
else:
    sock = Path.home() / "Library/Caches/cua-driver/cua-driver.sock"
    require(sock.is_socket(), "The installed cua-driver session host must already be running")
    command.extend(["--socket", str(sock)])
session = "messages-" + secrets.token_hex(8)
for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGALRM):
    signal.signal(sig, interrupt)
with tempfile.TemporaryDirectory(dir=HERE) as scratch:
    bundles = {}
    for app in APPS:
        target = Path(scratch) / app
        archive = Path(app + ".zip")
        if app == "electron":
            archive = Path(scratch) / archive
            digest = hashlib.sha256()
            with archive.open("wb") as out:
                for suffix in "abcd":
                    data = Path("electron.zip." + suffix).read_bytes()
                    digest.update(data)
                    out.write(data)
            require(digest.hexdigest() == build["apps"][app]["sha256"], "Incorrect Electron archive")
        sp.run(["ditto", "-x", "-k", archive, target], check=True)
        bundle, = target.glob("*.app")
        sp.run(["codesign", "--verify", "--deep", "--strict", bundle], check=True)
        identifier = plistlib.loads((bundle / "Contents/Info.plist").read_bytes())["CFBundleIdentifier"]
        require(identifier == PREFIX + app, "Unexpected app identifier")
        bundles[app] = bundle
    paths = list(data_paths())
    require(not any(os.path.lexists(p) for p in paths), "Reserved benchmark data exists; nothing removed")
    driver = sp.Popen(command, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL, text=True)
    try:
        rpc("initialize", protocolVersion="2024-11-05", capabilities={}, clientInfo=dict(name="messages", version="1"))
        rpc("notifications/initialized")
        call("get_guide", topic="overview")
        permissions = call("check_permissions")
        require(permissions.get("accessibility") and permissions.get("screen_recording"), "Missing driver grants")
        display = call("agent_display", action="create", name="Messages comparison", width=1440, height=900)
        compare()
    finally:
        try:
            require(call("end_session").get("active") is False, "Session did not close")
        finally:
            driver.stdin.close()
            try:
                driver.wait(timeout=5)
            except sp.TimeoutExpired:
                driver.terminate()
                driver.wait(timeout=5)
            time.sleep(1)
            for p in paths:
                if p.is_symlink() or p.is_file():
                    p.unlink()
                elif p.is_dir():
                    shutil.rmtree(p)
print("Complete:", "hosted smoke, not for publication" if SMOKE else "8 rounds; see results.json")
