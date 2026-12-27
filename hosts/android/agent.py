import base64
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET


def respond(value):
    print(json.dumps(value, ensure_ascii=False), flush=True)


def adb(*args, data=None, timeout=5):
    return subprocess.run([binary, *args], input=data, stdout=subprocess.PIPE,
                          timeout=timeout, check=True).stdout


def private(command, data=None, timeout=5):
    return adb("shell", "-T", shlex.join(["run-as", package, "sh", "-c", command]),
               data=data, timeout=timeout)


def send(suffix, request):
    payload = json.dumps(dict(request, token=token), ensure_ascii=False).encode()
    private(f"cat >cache/NativeAgent.in && mv cache/NativeAgent.in cache/NativeAgent.{suffix}", payload)


def exchange(request, timeout):
    send("request", request)
    result = private("n=0; while [ ! -f cache/NativeAgent.response ]; do "
                     "n=$((n+1)); [ $n -le 1500 ] || exit 1; sleep .02; done; "
                     "cat cache/NativeAgent.response; rm cache/NativeAgent.response", timeout=timeout)
    return json.loads(result)


def session():
    directory = Path(os.environ["APP_FILES_DIR"])
    state = directory / "android-session"
    watch = os.environ.get("APP_DEV_WATCH") == "1"
    draft = b""
    if watch:
        source = Path(os.environ.get("APP_DRAFT_FILE", ""))
        if not source.is_absolute():
            respond({"error": "InvalidDraft", "message": "APP_DRAFT_FILE must be absolute"})
            return
        if source.exists():
            with source.open("rb") as f:
                draft = f.read(65537)
            if len(draft) > 65536:
                respond({"error": "TooLarge", "message": "Android draft exceeds 65536 bytes"})
                return
    if os.environ.get("APP_AGENT_REOPEN") != "1":
        support = adb("shell",
                      "getprop ro.product.cpu.abilist; getprop ro.dalvik.vm.native.bridge; "
                      "if grep -qw f16c /proc/cpuinfo; then echo f16c; fi").splitlines()
        if not support or b"arm64-v8a" not in support[0]:
            respond({"error": "Unsupported", "message": "The Android host requires arm64-v8a"})
            return
        if (support[0].startswith(b"x86") and b"libndk_translation.so" in support
                and b"f16c" not in support):
            respond({"error": "Unsupported", "message": "Android ARM translation needs F16C; "
                      "use an arm64 device or a hardware-accelerated emulator"})
            return
        if not watch or not state.exists():
            state.write_text(secrets.token_hex(16))
        adb("install", "-r", str(apk), timeout=20)
    adb("shell", "am", "force-stop", package)
    private("mkdir -p cache && rm -f cache/NativeAgent.request cache/NativeAgent.response")
    send("init", {"session": state.read_text(), "draft": base64.b64encode(draft).decode("ascii")})
    process = subprocess.Popen([binary, "shell", "am", "instrument", "-w", package + "/app.notes.Agent"],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    try:
        initial = True
        for line in sys.stdin:
            req = json.loads(line)
            if req["op"] == "shot":
                respond({"png": base64.b64encode(adb("exec-out", "screencap", "-p")).decode()})
                continue
            slow = req["op"] in ("tap", "type", "select", "enter", "left", "end")
            result = exchange(req, 30 if slow else (12 if initial else 4))
            if initial and req["op"] == "see":
                deadline = time.monotonic() + 3
                while (not result.get("nodes") and result.get("error") in (None, "HostClosed")
                       and time.monotonic() < deadline):
                    time.sleep(.05)
                    result = exchange(req, 4)
            initial = False
            respond(result)
    finally:
        adb("shell", "am", "force-stop", package, timeout=3)
        process.terminate()
        process.wait(timeout=1)


if __name__ == "__main__":
    token = os.environ.pop("APP_AGENT_TOKEN", "")
    if not re.fullmatch("[0-9a-f]{64}", token) or not hmac.compare_digest(token, sys.stdin.readline().strip()):
        respond({"error": "Authentication"})
        sys.exit(1)
    sdk = Path(os.getenv("ANDROID_HOME") or os.getenv("ANDROID_SDK_ROOT") or Path.home() / "android-sdk")
    binary = shutil.which("adb") or str(sdk / "platform-tools/adb")
    out = Path("." + Path("tools/name").read_text().strip()) / "android/dev"
    apk = out / os.environ.get("APP_NAMESPACE", "notes") / "view.apk"
    if not apk.is_file():
        respond({"error": "NotBuilt", "message": "Build android dev before running the agent"})
        sys.exit(1)
    package = ET.parse(apk.with_name("AndroidManifest.xml")).getroot().get("package")
    if not re.fullmatch(r"[a-zA-Z]\w*(\.[a-zA-Z]\w*)+", package):
        respond({"error": "InvalidDescriptor"})
        sys.exit(1)
    try:
        session()
    except subprocess.TimeoutExpired:
        respond({"error": "Timeout", "message": "Android instrumentation did not reply"})
    except (OSError, subprocess.CalledProcessError, ValueError):
        respond({"error": "Unavailable", "message": "Check adb devices, ANDROID_SERIAL and the debug APK"})
