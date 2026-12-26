import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from generate import descriptor

ROOT = Path.cwd()
CALLER = Path(os.environ["APP_CALLER"])
SLUG = Path("tools/name").read_text().strip()
OUT = ROOT / ("." + SLUG)
VERB, SOURCE, TARGET, *OPTIONS = sys.argv[1:]
SRC = Path(SOURCE).resolve()
sys.path.insert(0, str(ROOT / "agent"))
from transport import Transport


class Failure(Exception):
    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


def metadata():
    d = descriptor(SRC)
    os.environ.update(APP_DIR=str(SRC), APP_NAMESPACE=d["namespace"], APP_NAME=d["name"], APP_ID=d["id"])
    return d


def doctor(announce=True):
    machine = os.environ["APP_SYSTEM"]
    targets = {"Linux": ("linux", "headless", "android", "windows"),
               "Darwin": ("macos", "ios", "android")}
    if TARGET not in targets.get(machine, ()) or not (ROOT / "hosts" / TARGET).is_dir():
        raise Failure(f"No {TARGET} build on {machine}", 4)
    deps = ["bash", "tar", "curl", "patch"]
    missing = []
    if TARGET in ("linux", "headless"):
        deps += ["clang-19", "ld.lld-19", "wayland-scanner", "patchelf", "pkg-config"]
        if "--package" in OPTIONS:
            deps.append("mksquashfs")
        if shutil.which("pkg-config"):
            for lib in ("libcurl", "ibus-1.0", "atk-bridge-2.0", "wayland-client", "xkbcommon-x11", "harfbuzz"):
                if subprocess.run(["pkg-config", "--exists", lib]).returncode:
                    missing.append(f"install the development package for {lib} (see README.md)")
        if not Path("/usr/local/lib/libwgpu_native.so").exists():
            missing.append("run hosts/linux/install-wgpu.sh")
    elif TARGET in ("macos", "ios"):
        deps += ["xcrun", "xcodebuild"]
    elif TARGET == "windows":
        deps += ["clang-19", "lld-link-19", "llvm-rc", "makensis", "convert"]
        splat = Path(os.getenv("XWIN", ""))
        if not splat.is_absolute() or not (splat / "sdk/include/um").is_dir():
            missing.append("set XWIN to the absolute xwin splat path")
    elif TARGET == "android":
        deps += ["javac", "keytool", "zip"]
        sdk = Path(os.getenv("ANDROID_HOME") or os.getenv("ANDROID_SDK_ROOT") or Path.home() / "android-sdk")
        for name in ("platforms/android-35/android.jar", "build-tools/35.0.0/d8"):
            if not (sdk / name).is_file():
                missing.append(f"install {sdk / name}")
        if not Path(os.getenv("ANDROID_NDK_HOME", sdk / "ndk/29.0.14206865")).is_dir():
            missing.append("install Android NDK 29.0.14206865")
    for dep in deps:
        if not shutil.which(dep):
            missing.append(f"install {dep}")
    if missing:
        raise Failure("; ".join(missing), 3)
    if announce:
        print(f"Blood 0.0.24 · {machine} → {TARGET}")


def run(cmd, cwd=ROOT):
    result = subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors="replace")
    if result.returncode:
        log = "\n".join(line for line in result.stdout.splitlines() if not
                        re.match(r"^(blood 0\.0\.24 |patching file |pkg: \d+ verified|ok: built |.*: OK$)", line))
        for file in ("app.blood", "test.blood"):
            original = SRC / file
            if original.exists():
                generated = "main.blood" if file == "test.blood" else file
                log = re.sub(rf'(?<![\w.])(?:[^\s:`"]+/)?{generated.replace(".", "[.]")}(?=[:\s"`]|$)',
                             lambda _: str(original), log)
        raise Failure(log.strip() or f"{cmd[0]} exited {result.returncode}")


def build(mode):
    d = metadata()
    if TARGET == "android" and mode == "release":
        for key in ("ANDROID_KEYSTORE", "ANDROID_KEY_ALIAS", "ANDROID_STORE_PASSWORD"):
            if not os.environ.get(key):
                raise Failure(f"SigningRequired: set {key} for release or use --dev", 3)
    folder = OUT / TARGET / mode
    app = folder / d["namespace"]
    run(["tools/build", TARGET, mode, SRC])
    ext = {"windows": ".exe", "macos": ".app", "ios": ".app"}.get(TARGET, "")
    artifact = app / ("view.apk" if TARGET == "android" else d["name"] + ext)
    if mode == "release" and TARGET in ("macos", "ios"):
        artifact = app / (d["name"] + (".dmg" if TARGET == "macos" else ".xcarchive"))
    if "--package" in OPTIONS and TARGET == "linux":
        icon = str(SRC / d["icon"]) if d.get("icon") else ""
        run(["bash", "hosts/linux/package.sh", folder, app, d["name"], icon])
        artifact = folder / (d["name"] + ".AppImage")
    if not artifact.exists():
        raise Failure(f"Build did not produce {artifact}")
    return artifact


def check():
    binary = build("release")
    if VERB == "check":
        run(["blood", "lint", "app.blood"], binary.parent)
        source = (SRC / "app.blood").read_text()
        for n, line in enumerate(source.splitlines(), 1):
            if re.search(r'\bv\.\w+\(\s*""|\b(?:w|h):\s*\.Px\(\s*-', line.split("//")[0]):
                raise Failure(f"{SRC / 'app.blood'}:{n}: Layout: use a stable nonempty key and nonnegative dimensions")
    with tempfile.TemporaryDirectory() as tmp:
        run([binary], Path(tmp))


def event(kind, **fields):
    if "--json" in OPTIONS:
        print(json.dumps(dict(event=kind, **fields)), flush=True)
    else:
        print(kind, *fields.values(), flush=True)


def watch():
    if TARGET not in ("linux", "headless"):
        raise Failure(f"Live restart unavailable on {TARGET}; use build --dev", 4)
    last = None
    host = None
    with tempfile.TemporaryDirectory() as tmp:
        draft = Path(tmp) / "draft"
        data = OUT / "data" / metadata()["id"]
        data.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.environ["APP_DRAFT_FILE"] = str(draft)
        try:
            while not host or host.proc.poll() is None:
                files = sorted((p.name, p.stat().st_mtime_ns) for p in SRC.iterdir() if p.is_file())
                if files == last:
                    time.sleep(.3)
                    continue
                last = files
                try:
                    build("dev")
                    if host:
                        frame = host.request("snapshot", {})
                        draft.write_bytes(bytes(frame["snapshot"]))
                    candidate = Transport(TARGET, str(data))
                    try:
                        candidate.open()
                        candidate.request("see", {}, timeout=15)
                    except Exception:
                        candidate.close()
                        raise
                    if host:
                        host.close()
                    host = candidate
                    event("running", pid=host.proc.pid, draft_bytes=draft.stat().st_size if draft.exists() else 0)
                except (Failure, ValueError, OSError, KeyError, TypeError) as e:
                    event("failed", message=str(e), active_pid=host.proc.pid if host else None)
        finally:
            if host:
                host.close()


def main():
    if VERB == "doctor":
        return doctor()
    if VERB in ("ui", "record", "replay", "mcp"):
        metadata()
        if OPTIONS and OPTIONS[0] != "-" and (CALLER / OPTIONS[0]).is_file():
            OPTIONS[0] = str(CALLER / OPTIONS[0])
        if "--out" in OPTIONS and OPTIONS.index("--out") + 1 < len(OPTIONS):
            i = OPTIONS.index("--out") + 1
            OPTIONS[i] = str(CALLER / OPTIONS[i])
        os.execv(sys.executable, [sys.executable, "agent/ui.py", VERB, *OPTIONS])
    doctor(announce=False)
    if VERB == "dev":
        return watch()
    if VERB in ("check", "test"):
        return check()
    if TARGET not in ("headless", "linux", "windows", "android", "macos", "ios"):
        raise Failure(f"Unknown target {TARGET}", 4)
    if "--package" in OPTIONS and (TARGET != "linux" or OPTIONS[0] != "release"):
        raise Failure("--package requires Linux release; other hosts package automatically", 4)
    print(build(OPTIONS[0]))


try:
    main()
except KeyboardInterrupt:
    sys.exit(130)
except (Failure, ValueError, KeyError, TypeError, OSError) as exc:
    if "--json" in OPTIONS:
        event("failed", message=str(exc), code=getattr(exc, "code", 1))
    else:
        print(exc, file=sys.stderr)
    sys.exit(getattr(exc, "code", 1))
