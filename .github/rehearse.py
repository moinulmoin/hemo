"""Rehearse the README steps for one platform and template from a clean clone."""
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PLATFORM = os.environ["PLATFORM"]
TEMPLATE = os.environ["TEMPLATE"]
APP = Path.cwd().resolve()
TEMP = Path(os.environ.get("RUNNER_TEMP") or tempfile.gettempdir())
MANIFEST = json.loads((APP / "app.json").read_text(encoding="utf-8"))
APP_ID = MANIFEST["id"]
APP_NAME = MANIFEST["name"]

if sys.platform == "win32":
    CLI = APP.parent / "oneg" / "hosts/windows/cli.py"
    ONEG = [sys.executable, "-X", "utf8", str(CLI), "--run"]
else:
    ONEG = [shutil.which("oneg") or "oneg"]


def run(args, check=True, **kwargs):
    print("RUN", " ".join(str(arg) for arg in args), flush=True)
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, errors="replace", **kwargs)
    output = (result.stdout or "").rstrip()
    if output:
        print(output, flush=True)
    if check and result.returncode != 0:
        raise SystemExit(f"command failed ({result.returncode}): {args}")
    return result.stdout or ""


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def package(path):
    path = Path(path)
    print(f"PACKAGE {PLATFORM} {path.name} {path.stat().st_size} {sha256(path)}", flush=True)


def artifact(output):
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    if not lines:
        raise SystemExit("build printed no artifact path")
    path = Path(lines[-1])
    if not path.exists():
        raise SystemExit(f"artifact missing: {path}")
    return path


def headless():
    run([*ONEG, "check"])
    run([*ONEG, "test"])
    artifact(run([*ONEG, "build", "--target", "headless", "--dev"]))
    output = run([*ONEG, "ui", "see", "--on", "headless", "--json"])
    frame = json.loads(output[output.index("{"):])
    names = [node["name"] for node in frame["result"]["nodes"]]
    expected = "Notes" if TEMPLATE == "notes" else "Count: 0"
    if expected not in names:
        raise SystemExit(f"headless see did not show {expected!r}: {names}")


def dev():
    print(f"DEV {PLATFORM}", flush=True)
    log = TEMP / f"dev-{PLATFORM}.log"
    with open(log, "w", encoding="utf-8", errors="replace") as out:
        proc = subprocess.Popen([*ONEG, "dev", "--target", PLATFORM], cwd=APP,
                                stdout=out, stderr=subprocess.STDOUT, text=True)
        deadline = time.monotonic() + 900
        started = False
        while time.monotonic() < deadline:
            text = log.read_text(encoding="utf-8", errors="replace")
            if re.search(r"^running \d+(?:\s+\d+)?\s*$", text, re.M):
                started = True
                break
            if proc.poll() is not None:
                break
            time.sleep(1)
        print(log.read_text(encoding="utf-8", errors="replace"), flush=True)
        if not started:
            if proc.poll() is None:
                proc.kill()
            raise SystemExit(f"dev did not reach running on {PLATFORM}")
        time.sleep(1)
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        else:
            proc.send_signal(signal.SIGINT)
        try:
            code = proc.wait(timeout=180)
        except subprocess.TimeoutExpired:
            proc.kill()
            code = proc.wait()
        if sys.platform != "win32" and code not in (0, 130):
            raise SystemExit(f"dev exited {code}")


def linux():
    image = artifact(run([*ONEG, "build", "--target", "linux", "--package"]))
    package(image)
    print(f"OPEN X11 {image.name}", flush=True)
    proc = subprocess.Popen([str(image), "--appimage-extract-and-run"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        found = subprocess.run(["xdotool", "search", "--sync", "--onlyvisible", "--name", f"^{APP_NAME}$"],
                               capture_output=True, text=True, timeout=90)
        if not found.stdout.strip():
            raise SystemExit(f"no visible X11 window named {APP_NAME}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()


def macos():
    dmg = artifact(run([*ONEG, "build", "--target", "macos"]))
    package(dmg)
    run(["hdiutil", "verify", str(dmg)])
    mount = TEMP / "mounted"
    if mount.exists():
        subprocess.run(["hdiutil", "detach", str(mount)], capture_output=True)
        shutil.rmtree(mount, ignore_errors=True)
    mount.mkdir(parents=True)
    run(["hdiutil", "attach", str(dmg), "-mountpoint", str(mount), "-nobrowse"])
    app = next(mount.glob("*.app"))
    try:
        run(["codesign", "--verify", "--strict", str(app)])
        run(["codesign", "-dv", str(app)])
        run(["open", "-n", str(app)])
        time.sleep(4)
        pids = run(["pgrep", "-x", app.stem], check=False)
        if not pids.strip():
            raise SystemExit(f"{app.stem} is not running after open")
        print("OPEN mounted app", flush=True)
    finally:
        subprocess.run(["pkill", "-x", app.stem], capture_output=True)
        time.sleep(1)
        subprocess.run(["hdiutil", "detach", str(mount), "-force"], capture_output=True)


def ios():
    archive = artifact(run([*ONEG, "build", "--target", "ios"]))
    sim = os.environ["APP_SIMULATOR"]
    zipped = TEMP / f"{archive.stem}.zip"
    run(["ditto", "-c", "-k", "--keepParent", str(archive), str(zipped)])
    package(zipped)
    app = archive.parent / f"{archive.stem}.app"
    if not app.exists():
        raise SystemExit(f"simulator app missing: {app}")
    run(["codesign", "-dv", str(app)])
    run(["xcrun", "simctl", "install", sim, str(app)])
    launched = run(["xcrun", "simctl", "launch", sim, APP_ID]).strip()
    pid = launched.rsplit(":", 1)[-1].strip()
    print(f"OPEN simulator release {pid}", flush=True)


def android():
    sdk = Path(os.environ.get("ANDROID_HOME") or Path.home() / "android-sdk")
    apk = artifact(run([*ONEG, "build", "--target", "android"]))
    package(apk)
    run([str(sdk / "build-tools/35.0.0/apksigner"), "verify", "--print-certs", str(apk)])
    run(["adb", "uninstall", APP_ID], check=False)
    run(["adb", "install", str(apk)])
    manifest = ET.parse(apk.with_name("AndroidManifest.xml")).getroot()
    activity = manifest.find("application/activity").get("{http://schemas.android.com/apk/res/android}name")
    run(["adb", "shell", "am", "start", "-W", "-n", f"{APP_ID}/{activity}"])
    pid = run(["adb", "shell", "pidof", APP_ID]).strip()
    if not pid:
        raise SystemExit("release APK is not running")
    print("OPEN release APK", flush=True)


def windows():
    setup = artifact(run([*ONEG, "build"]))
    package(setup)
    portable = setup.parent / (setup.name.removesuffix("-Setup.exe") + ".exe")
    if not portable.is_file():
        raise SystemExit(f"portable executable missing: {portable}")
    package(portable)
    for path in (setup, portable):
        run(["pwsh", "-NoProfile", "-Command", f"(Get-AuthenticodeSignature '{path}').Status"])
    run([str(setup), "/S"])
    installed = Path(os.environ["LOCALAPPDATA"]) / "Programs" / APP_ID / portable.name
    if not installed.is_file():
        raise SystemExit(f"installed executable missing: {installed}")
    proc = subprocess.Popen([str(installed)])
    time.sleep(5)
    if proc.poll() is not None:
        raise SystemExit(f"installed app exited with {proc.returncode}")
    print("OPEN installed window", flush=True)
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    time.sleep(1)
    uninstall = installed.parent / "Uninstall.exe"
    if uninstall.is_file():
        run([str(uninstall), "/S"])


def main():
    headless()
    dev()
    {"linux": linux, "macos": macos, "ios": ios, "android": android, "windows": windows}[PLATFORM]()


if __name__ == "__main__":
    main()
