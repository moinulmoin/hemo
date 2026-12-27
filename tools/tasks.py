import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from generate import app_sources, descriptor
from preview import preview, instrument

ROOT = Path.cwd()
CALLER = Path(os.environ["APP_CALLER"])
SLUG = Path("tools/name").read_text().strip()
OUT = ROOT / ("." + SLUG)
VERB, SOURCE, TARGET, *OPTIONS = sys.argv[1:]
SRC = Path(SOURCE).resolve()
sys.path.insert(0, str(ROOT / "agent"))
from transport import Failure as HostFailure, Transport


class Failure(Exception):
    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


def metadata():
    d = descriptor(SRC)
    os.environ.update(APP_DIR=str(SRC), APP_NAMESPACE=d["namespace"], APP_NAME=d["name"], APP_ID=d["id"])
    return d


def run(cmd, cwd=ROOT):
    result = subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors="replace")
    if result.returncode:
        log = "\n".join(line for line in result.stdout.splitlines() if not
                        re.match(r"^(blood 0\.0\.24 |patching file |pkg: \d+ verified|ok: built |.*: OK$)", line))
        for original in [*app_sources(SRC), SRC / "test.blood"]:
            if original.exists():
                generated = "main.blood" if original.name == "test.blood" else original.name
                log = re.sub(rf'(?<![\w.])(?:[^\s:`"(]+/)?{re.escape(generated)}(?=[:\s"`)]|$)',
                             lambda _: str(original), log)
        if "rejected " in log:
            sys.path.insert(0, str(ROOT / "docs"))
            from hints import suggestion
            if hint := suggestion(log, [*app_sources(SRC), SRC / "test.blood"]):
                log += "\n" + hint
        raise Failure(log.strip() or f"{cmd[0]} exited {result.returncode}")


def build(mode):
    d = metadata()
    if TARGET == "android" and mode == "release":
        for key in ("ANDROID_KEYSTORE", "ANDROID_KEY_ALIAS", "ANDROID_STORE_PASSWORD"):
            if not os.environ.get(key):
                raise Failure(f"SigningRequired: set {key} for release or use --dev", 3)
    folder = OUT / TARGET / mode
    app = folder / d["namespace"]
    if sys.platform == "win32":
        args = [sys.executable, "hosts/windows/native.py", mode, "--app", SRC]
        if TARGET == "headless":
            args.append("--headless")
        elif mode == "release":
            args.append("--installer")
        run(args)
    else:
        run(["tools/build", TARGET, mode, SRC])
    ext = {"windows": ".exe", "macos": ".app", "ios": ".app"}.get(TARGET, "")
    artifact = app / ("view.apk" if TARGET == "android" else d["name"] + ext)
    if sys.platform == "win32" and TARGET == "headless":
        artifact = app / (d["name"] + ".exe")
    if mode == "release" and TARGET in ("macos", "ios"):
        artifact = app / (d["name"] + (".dmg" if TARGET == "macos" else ".xcarchive"))
    if mode == "release" and TARGET == "windows":
        artifact = app / (d["name"] + "-Setup.exe")
    if "--package" in OPTIONS and TARGET == "linux":
        icon = str(SRC / d["icon"]) if d.get("icon") else ""
        run(["bash", "hosts/linux/package.sh", folder, app, d["name"], icon])
        artifact = folder / (d["name"] + ".AppImage")
    if not artifact.exists():
        raise Failure(f"Build did not produce {artifact}")
    return artifact


def check():
    binary = build("check")
    if VERB == "check":
        sources = app_sources(SRC)
        run(["blood", "lint", *(p.name for p in sources)], binary.parent)
        for source in sources:
            for n, line in enumerate(source.read_text().splitlines(), 1):
                if re.search(r'\bv\.\w+\(\s*""|\b(?:w|h):\s*\.Px\(\s*-', line.split("//")[0]):
                    raise Failure(f"{source}:{n}: Layout: use a stable nonempty key and nonnegative dimensions")
    with tempfile.TemporaryDirectory() as tmp:
        if sys.platform == "win32":
            os.environ["APP_FILES_DIR"] = tmp
        run([binary], Path(tmp))


def event(kind, **fields):
    if "--json" in OPTIONS:
        print(json.dumps(dict(event=kind, **fields)), flush=True)
    else:
        print(kind, *fields.values(), flush=True)


def changes():
    return sorted((p.name, p.stat().st_mtime_ns) for p in SRC.iterdir() if p.is_file())


def watch(data=None):
    if TARGET not in ("linux", "headless", "macos", "ios", "android"):
        raise Failure(f"Live restart unavailable on {TARGET}; use build --dev", 4)
    last = None
    host = None
    active = None
    generation = 0
    compiled = None
    companions = None
    with tempfile.TemporaryDirectory() as tmp:
        draft = Path(tmp) / "draft"
        if data is None:
            data = OUT / "data" / metadata()["id"]
        data.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.environ.update(APP_DRAFT_FILE=str(draft), APP_DEV_WATCH="1")
        try:
            while not host or host.proc.poll() is None:
                try:
                    files = changes()
                    if last is not None and files != last:
                        time.sleep(.02)
                        if files != changes():
                            continue
                except FileNotFoundError:
                    time.sleep(.02)
                    continue
                if files == last:
                    time.sleep(.05)
                    continue
                last = files
                showing = False
                try:
                    hot = TARGET in ("linux", "macos") and metadata()["namespace"] != "hemo_host"
                    config = [f for f in files if not f[0].endswith(".blood")]
                    if hot:
                        source = (SRC / "app.blood").read_text()
                        helpers = [f for f in files if f[0].endswith(".blood") and f[0] != "app.blood"]
                        if host and config == active and helpers == companions and compiled is not None:
                            change = preview(compiled, source)
                            if change and host.request("reload", {}, change)["result"] == 1:
                                showing = True
                                yield host, "preview", dict(pid=host.proc.pid)
                        generation += 1
                        ext = "dylib" if TARGET == "macos" else "so"
                        library = Path(tmp) / f"app-{generation}.{ext}"
                        os.environ.update(APP_HOT_LIBRARY=str(library), APP_REBUILD_HOST=str(int(config != active)))
                        run(["tools/build", TARGET, "dev", SRC])
                        generated = OUT / TARGET / "watch" / os.environ["APP_NAMESPACE"] / "app.blood"
                        built = source if generated.read_text() == instrument(source) else None
                        if host and config == active:
                            result = host.request("reload", {}, str(library))["result"]
                            if result == 1:
                                compiled = built
                                companions = helpers
                                yield host, "swapped", dict(pid=host.proc.pid)
                                library.unlink()
                                continue
                            if result != 0:
                                raise Failure("Could not load the replacement library")
                    else:
                        os.environ.pop("APP_HOT_LIBRARY", None)
                        build("dev")
                    if host:
                        frame = host.request("snapshot", {}, timeout=20)
                        payload = bytes(frame["snapshot"])
                        if len(payload) > 65536:
                            raise Failure("Draft exceeds 65536 bytes")
                        draft.write_bytes(payload)
                        if host.external:
                            host.close()
                            host = None
                    candidate = Transport(TARGET, str(data))
                    try:
                        candidate.open()
                        startup = 180 if TARGET == "ios" else 90 if candidate.external else 15
                        candidate.request("see", {}, timeout=startup)
                    except BaseException:
                        candidate.close()
                        raise
                    if host:
                        host.close()
                    host = candidate
                    active = config
                    if hot:
                        compiled = built
                        companions = helpers
                        library.unlink()
                    yield host, "running", dict(pid=host.proc.pid, draft_bytes=draft.stat().st_size if draft.exists() else 0)
                except HostFailure as e:
                    if not host:
                        raise Failure(f"{e.details['code']}: {e}", 4 if e.details["code"] == "Unsupported" else 1)
                    yield host, "failed", dict(message=str(e), active_pid=host.proc.pid)
                except (Failure, ValueError, OSError, KeyError, TypeError) as e:
                    if showing and host:
                        host.request("reload", {}, "{}")
                    yield host, "failed", dict(message=str(e), active_pid=host.proc.pid if host else None)
        finally:
            if host:
                host.close()


def main():
    if VERB in ("ui", "record", "replay", "mcp"):
        metadata()
        if OPTIONS and OPTIONS[0] != "-" and (CALLER / OPTIONS[0]).is_file():
            OPTIONS[0] = str(CALLER / OPTIONS[0])
        if "--out" in OPTIONS and OPTIONS.index("--out") + 1 < len(OPTIONS):
            i = OPTIONS.index("--out") + 1
            OPTIONS[i] = str(CALLER / OPTIONS[i])
        cmd = [sys.executable, "agent/ui.py", VERB, *OPTIONS]
        if sys.platform == "win32":
            sys.exit(subprocess.call(cmd))
        os.execv(sys.executable, cmd)
    if VERB == "dev":
        if sys.platform == "win32" and TARGET == "windows":
            data = OUT / "data" / metadata()["id"]
            data.mkdir(parents=True, exist_ok=True)
            with subprocess.Popen([build("dev")], env=dict(os.environ, APP_FILES_DIR=str(data))) as app:
                event("running", pid=app.pid)
                try:
                    while app.poll() is None:
                        time.sleep(.1)
                    sys.exit(app.returncode)
                finally:
                    if app.poll() is None:
                        app.terminate()
        for _, kind, fields in watch():
            event(kind, **fields)
        return
    if VERB in ("check", "test"):
        return check()
    if "--package" in OPTIONS and (TARGET != "linux" or OPTIONS[0] != "release"):
        raise Failure("--package requires Linux release; other hosts package automatically", 4)
    print(build(OPTIONS[0]))


if __name__ == "__main__":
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
