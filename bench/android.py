"""Local Android Notes benchmark. See android.md before running."""

import argparse
import hashlib
import json
import random
import re
import secrets
import shlex
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from itertools import pairwise
from pathlib import Path

from builds import build


class Gap(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(ok, code, message):
    if not ok:
        raise Gap(code, message)


def schedule(apps, seed):
    rng = random.Random(seed)
    for trial in range(1, 21):
        pairs = [
            (name, mode) for name in sorted(apps) for mode in ("warm_ms", "cold_ms")
        ]
        rng.shuffle(pairs)
        for name, mode in pairs:
            yield trial, name, mode


def hierarchy(output, package):
    start = output.find("<hierarchy")
    end = output.rfind("</hierarchy>")
    require(
        start >= 0 and end >= start, "no_tree", "UI Automator returned no hierarchy"
    )
    try:
        root = ET.fromstring(output[start : end + len("</hierarchy>")])
    except ET.ParseError as exc:
        raise Gap("invalid_tree", str(exc)) from exc
    return [n.attrib for n in root.iter("node") if n.get("package") == package]


def pss(output):
    sections = re.split(r"\*\* MEMINFO in pid (\d+) ", output)[1:]
    values = {}
    for pid, body in zip(sections[::2], sections[1::2]):
        match = re.search(r"(?m)^\s*TOTAL(?: PSS:)?\s+([\d,]+)\b", body)
        require(match, "no_pss", f"No total PSS for pid {pid}")
        values[int(pid)] = int(match[1].replace(",", "")) * 1024
    require(values, "no_pss", "No package meminfo records")
    return values


def cpu_ticks(line):
    fields = line.rsplit(")", 1)[-1].split()
    require(
        len(fields) >= 20 and all(fields[i].isdigit() for i in (11, 12, 19)),
        "no_cpu",
        "Cannot read process CPU counters",
    )
    return int(fields[19]), int(fields[11]) + int(fields[12])


def presentations(output):
    times = []
    for line in output.splitlines():
        fields = line.split()
        if len(fields) == 3 and all(v.isdigit() for v in fields):
            actual = int(fields[1])
            if 0 < actual < 2**63 - 1:
                times.append(actual)
    return times


def intervals(times):
    require(
        len(times) >= 3 and all(a < b for a, b in pairwise(times)),
        "no_frames",
        "Insufficient or unordered SurfaceFlinger presentations",
    )
    return [(b - a) / 1e6 for a, b in pairwise(times)]


class Device:
    def __init__(self, serial):
        self.serial = serial

    def adb(self, *args, timeout=30):
        try:
            proc = subprocess.run(
                ["adb", "-s", self.serial, *args],
                check=False,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise Gap("timeout", f"adb {args[0]} timed out") from exc
        require(
            proc.returncode == 0,
            "adb_error",
            (proc.stderr.strip() or proc.stdout.strip() or "adb failed")[:240],
        )
        return proc.stdout.strip()

    def shell(self, *args):
        return self.adb("shell", shlex.join(map(str, args)))

    def nodes(self, package):
        return hierarchy(self.adb("shell", "-tt", "uiautomator dump /dev/tty"), package)

    def identify(self):
        props = {
            key: self.shell("getprop", key)
            for key in (
                "ro.product.model",
                "ro.build.fingerprint",
                "ro.hardware",
                "ro.kernel.qemu",
                "ro.boot.qemu",
                "ro.product.cpu.abi",
            )
        }
        require(
            props["ro.build.fingerprint"]
            and not any(props[k] == "1" for k in ("ro.kernel.qemu", "ro.boot.qemu"))
            and not re.search(
                r"emulator|goldfish|ranchu|sdk_gphone|cuttlefish|genymotion|x86",
                " ".join(props.values()),
                re.IGNORECASE,
            ),
            "not_physical",
            "Cannot verify device; emulators are excluded",
        )
        require(
            self.shell("am", "get-current-user") == "0",
            "wrong_user",
            "Use owner profile",
        )
        return props

    def install(self, app):
        package = app["package"]
        existing = self.shell("pm", "list", "packages").splitlines()
        require(
            existing and f"package:{package}" not in existing,
            "already_installed",
            f"Need a fresh device without {package}",
        )
        output = self.adb("install", "-R", str(app["apk"]), timeout=180)
        require("Success" in output, "install_failed", output[:240])
        info = self.shell("dumpsys", "package", package)
        flags = re.search(r"(?m)^\s*(?:pkgFlags|flags)=\[(.*?)\]", info)
        require(
            flags and "DEBUGGABLE" not in flags[1] and "TEST_ONLY" not in flags[1],
            "not_release",
            "Missing package flags, debuggable or test-only APK",
        )

    def installed(self, package):
        paths = self.shell("pm", "path", package).splitlines()
        require(
            len(paths) == 1
            and paths[0].startswith("package:/data/app/")
            and paths[0].endswith("/base.apk"),
            "unsupported_layout",
            "Need single base APK",
        )
        directory = paths[0][len("package:") : -len("/base.apk")]
        output = self.shell("du", "-sk", directory)
        require(
            output.split() and output.split()[0].isdigit(),
            "no_size",
            "Cannot read code tree",
        )
        return int(output.split()[0]) * 1024

    def start(self, app):
        output = self.shell("am", "start", "-n", app["activity"])
        require(
            "Error" not in output and "Exception" not in output,
            "launch_error",
            output[:240],
        )

    def launch(self, app, mode, drop):
        package = app["package"]
        if mode == "cold_ms":
            require(drop, "cache_unavailable", "File-cache eviction not enabled")
        require(
            self.shell("pm", "clear", package) == "Success", "clear_failed", package
        )
        self.start(app)
        time.sleep(2)
        require(self.nodes(package), "prime_failed", "No app hierarchy after priming")
        self.shell("am", "force-stop", package)
        if mode == "cold_ms":
            try:
                self.adb("shell", "sync && echo 3 > /proc/sys/vm/drop_caches")
            except Gap as exc:
                raise Gap("cache_unavailable", str(exc)) from exc
        marker = "note" + secrets.token_hex(4)
        start = time.monotonic_ns()
        self.start(app)
        for attempt in range(1, 5):
            text = marker + str(attempt)
            self.shell("input", "tap", *app["editor"])
            self.shell("input", "text", text)
            elapsed = (time.monotonic_ns() - start) / 1e6
            nodes = self.nodes(package)
            if any(
                text in n.get("text", "") or text in n.get("content-desc", "")
                for n in nodes
            ):
                return elapsed, attempt
        raise Gap("input_unverified", "No injected token appeared in app hierarchy")

    def memory(self, package):
        values = pss(self.shell("dumpsys", "meminfo", "-a", "--package", package))
        rows = self.shell("ps", "-A", "-o", "UID,PID,NAME").splitlines()
        processes = [r.split(maxsplit=2) for r in rows if len(r.split()) >= 3]
        uids = {uid for uid, pid, name in processes if name == package}
        expected = {
            int(pid)
            for uid, pid, name in processes
            if pid.isdigit() and (uid in uids or name.startswith(package + ":"))
        }
        require(
            uids and expected <= values.keys(),
            "partial_pss",
            "Missing process in package PSS",
        )
        return values

    def cpu(self, package, pids):
        hz = self.shell("getconf", "CLK_TCK")
        require(hz.isdigit() and int(hz) > 0, "no_cpu", "CLK_TCK unavailable")

        def sample():
            rows = self.shell(
                "cat", *(f"/proc/{pid}/stat" for pid in sorted(pids))
            ).splitlines()
            require(len(rows) == len(pids), "no_cpu", "Process counters unavailable")
            return time.monotonic(), [cpu_ticks(row) for row in rows]

        begin, before = sample()
        time.sleep(5)
        end, after = sample()
        require(
            self.memory(package).keys() == pids.keys()
            and all(a == b and x <= y for (a, x), (b, y) in zip(before, after)),
            "process_changed",
            "Process set changed during CPU window",
        )
        ticks = sum(y - x for (_, x), (_, y) in zip(before, after))
        return ticks * 100 / int(hz) / (end - begin)

    def scroll(self, app):
        package = app["package"]
        self.shell("input", "tap", *app["notes"])

        def labels():
            nodes = self.nodes(package)
            return {n.get("text") or n.get("content-desc") for n in nodes} - {"", None}

        before = labels()
        layers = self.shell("dumpsys", "SurfaceFlinger", "--list").splitlines()
        candidates = [s for s in layers if package in s and app["layer_contains"] in s]
        require(
            len(candidates) == 1,
            "ambiguous_layer",
            f"{len(candidates)} matching surfaces",
        )
        layer = candidates[0]

        def frames():
            return presentations(
                self.shell("dumpsys", "SurfaceFlinger", "--latency", layer)
            )

        self.shell("dumpsys", "SurfaceFlinger", "--latency-clear", layer)
        require(not frames(), "stale_frames", "Surface timestamps did not reset")
        self.shell("input", "swipe", *app["swipe"], 600)
        times = frames()
        after = labels()
        require(
            before - after and after - before,
            "scroll_unverified",
            "No changed list labels",
        )
        return intervals(times), layer


def load(path):
    apps = json.loads(path.read_text())
    if not isinstance(apps, dict) or not apps:
        raise ValueError("Expected a non-empty app mapping")
    packages = set()
    for name, app in apps.items():
        app["apk"] = (path.parent / app["apk"]).resolve()
        package = app["activity"].partition("/")[0]
        if not re.fullmatch(r"[\w.]+/[\w.$]+", app["activity"]) or package in packages:
            raise ValueError(f"{name}: need unique package and package/activity")
        packages.add(package)
        app["package"] = package
        app.setdefault("layer_contains", "BLAST")
        for key, length in (("editor", 2), ("notes", 2), ("swipe", 4)):
            if len(app[key]) != length or not all(
                type(v) is int and v >= 0 for v in app[key]
            ):
                raise ValueError(f"{name}: invalid {key} coordinates")
    return apps


def run(args):
    apps = load(args.config)
    device = Device(args.serial)
    props = device.identify()
    common = {
        "machine": args.machine,
        "platform": "android",
        "publishable": False,
        "seed": args.seed,
        "device": props,
    }

    def emit(metric, value=None, error=None, **extra):
        row = dict(common, metric=metric, value=value, **extra)
        if error:
            row["error"] = {"code": error.code, "message": str(error)}
        print(json.dumps(row, allow_nan=False), flush=True)

    for name, app in apps.items():
        common.update(app=name)
        common.pop("sha256", None)
        if "build" in app:
            build(app, emit)
        else:
            for metric in ("clean_ms", "change_ms"):
                emit(metric, error=Gap("unsupported", "Prebuilt APK only"))
        with app["apk"].open("rb") as apk:
            app["sha256"] = hashlib.file_digest(apk, "sha256").hexdigest()
        common.update(app=name, sha256=app["sha256"])
        device.install(app)
        emit("download_bytes", app["apk"].stat().st_size)
        try:
            emit(
                "installed_bytes",
                device.installed(app["package"]),
                scope="code_tree_du",
            )
        except Gap as exc:
            emit("installed_bytes", error=exc)
        emit("gpu_bytes", error=Gap("unsupported", "GPU attribution unavailable"))
    for order, (trial, name, mode) in enumerate(schedule(apps, args.seed), 1):
        app = apps[name]
        common.update(
            app=name, sha256=app["sha256"], trial=trial, order=order, mode=mode
        )
        try:
            elapsed, attempts = device.launch(app, mode, args.drop_caches)
            emit(mode, elapsed, attempts=attempts, method="adb_input_verified")
        except Gap as exc:
            emit(mode, error=exc)
        finally:
            device.shell("am", "force-stop", app["package"])
        if mode != "warm_ms":
            continue
        pending = ["idle_pss_bytes", "idle_cpu_pct", "scroll_frame_ms"]
        try:
            device.start(app)
            time.sleep(5)
            try:
                values = device.memory(app["package"])
                emit(pending.pop(0), sum(values.values()), processes=values)
                cpu = device.cpu(app["package"], values)
                emit(pending.pop(0), cpu)
            except Gap as exc:
                while len(pending) > 1:
                    emit(pending.pop(0), error=exc)
            frames, layer = device.scroll(app)
            for i, ms in enumerate(frames, 1):
                emit("scroll_frame_ms", ms, frame=i, layer=layer)
        except Gap as exc:
            for metric in pending:
                emit(metric, error=exc)
        finally:
            device.shell("am", "force-stop", app["package"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--machine", required=True)
    parser.add_argument("--physical-disposable", action="store_true", required=True)
    parser.add_argument("--drop-caches", action="store_true")
    parser.add_argument("--seed", type=int, default=42)
    try:
        run(parser.parse_args())
    except (Gap, OSError, ValueError, TypeError, KeyError) as exc:
        sys.exit(f"Android benchmark aborted: {exc}")


if __name__ == "__main__":
    main()
