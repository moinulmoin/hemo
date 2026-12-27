import base64
import json
import os
from pathlib import Path
import plistlib
import secrets
import shutil
import subprocess as sp
import sys
import tempfile
import time


def run(target):
    try:
        with tempfile.TemporaryDirectory() as active:
            serve(target, Path(active))
    except KeyboardInterrupt:
        return
    except (OSError, sp.CalledProcessError) as error:
        print(json.dumps(dict(error="Unsupported", message=str(error))))


def serve(target, active):
    token = os.environ["APP_AGENT_TOKEN"]
    if len(token) != 64 or not secrets.compare_digest(sys.stdin.readline().strip(), token):
        return
    root = Path("." + Path("tools/name").read_text().strip()) / target / "dev"
    name = os.environ.get("APP_NAME", "Notes")
    app = root / os.environ.get("APP_NAMESPACE", "notes") / (name + ".app")
    if target == "macos" and os.environ.get("APP_HOT_LIBRARY"):
        app = root.parent / "watch/hemo_host" / (name + ".app")
    if not app.exists():
        print(json.dumps(dict(error="NotBuilt", message=f"build {target} dev first")))
        return
    store = Path(os.environ["APP_FILES_DIR"]).resolve()
    watch = os.environ.get("APP_DEV_WATCH") == "1"
    device = os.environ.get("APP_SIMULATOR", "booted")
    sim = ["xcrun", "simctl"]
    if target == "ios":
        identifier = plistlib.loads((app / "Info.plist").read_bytes())["CFBundleIdentifier"]
        if os.environ["APP_AGENT_REOPEN"] != "1":
            if os.getenv("CI"):
                print("Installing simulator app", file=sys.stderr, flush=True)
            t_install = time.monotonic()
            sp.check_call(sim + ["install", device, app], stdout=sys.stderr)
            if os.getenv("CI"):
                print(f"TIMING ios simctl_install {time.monotonic() - t_install:.3f}s", file=sys.stderr, flush=True)
        if os.getenv("CI"):
            print("Locating simulator data container", file=sys.stderr, flush=True)
        t_container = time.monotonic()
        container = Path(sp.check_output(sim + ["get_app_container", device, identifier, "data"], text=True).strip())
        if os.getenv("CI"):
            print(f"TIMING ios simctl_container {time.monotonic() - t_container:.3f}s", file=sys.stderr, flush=True)
        folder = (container / "Library" / "Application Support" / "dev" if watch else
                  container / "Library" / "Caches" / ("test-" + store.name))
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    else:
        folder = store
        if watch:
            app = Path(shutil.copytree(app, active / app.name, symlinks=True))
    if watch:
        for name_ipc in ("request", "response"):
            (folder / name_ipc).unlink(missing_ok=True)
        draft = Path(os.environ["APP_DRAFT_FILE"])
        if draft.is_file() and draft.stat().st_size <= 65536:
            shutil.copyfile(draft, folder / "draft.json")
    if target == "ios":
        env = dict(os.environ, SIMCTL_CHILD_APP_FILES_DIR=str(folder), SIMCTL_CHILD_APP_AGENT_TOKEN=token)
        if os.getenv("CI"):
            print("Launching simulator app", file=sys.stderr, flush=True)
        t_launch = time.monotonic()
        sp.check_call(sim + ["launch", "--terminate-running-process", device, identifier], env=env, stdout=sys.stderr)
        if os.getenv("CI"):
            print(f"TIMING ios simctl_launch {time.monotonic() - t_launch:.3f}s", file=sys.stderr, flush=True)
    else:
        child = sp.Popen([app / "Contents" / "MacOS" / name], stdout=sys.stderr)
    try:
        for line in sys.stdin:
            q = json.loads(line)
            if target == "ios" and q["op"] == "shot":
                image = store / "screen.png"
                sp.check_call(sim + ["io", device, "screenshot", "--type=png", image], stdout=sys.stderr)
                data = image.read_bytes()
                image.unlink()
                print(json.dumps(dict(png=base64.b64encode(data).decode())))
                continue
            temp = folder / "posting"
            t0 = time.monotonic()
            if os.getenv("CI"):
                print(f"TIMING {target} op={q['op']} send", file=sys.stderr, flush=True)
            temp.write_text(json.dumps(dict(q, token=token)))
            temp.replace(folder / "request")
            response = folder / "response"
            deadline = t0 + 15
            while not response.exists():
                if time.monotonic() >= deadline or (target == "macos" and child.poll() is not None):
                    if os.getenv("CI"):
                        print(f"TIMING {target} op={q['op']} TIMEOUT after {time.monotonic() - t0:.3f}s", file=sys.stderr, flush=True)
                    print(json.dumps(dict(error="Timeout", message="Apple host did not respond")))
                    return
                time.sleep(.005)
            data = response.read_text()
            response.unlink()
            if os.getenv("CI"):
                print(f"TIMING {target} op={q['op']} {time.monotonic() - t0:.3f}s", file=sys.stderr, flush=True)
            print(data)
    finally:
        if target == "ios":
            sp.run(sim + ["terminate", device, identifier], stdout=sys.stderr)
        else:
            child.kill()
            child.wait()


if __name__ == "__main__":
    run("ios")
