import base64
import json
import os
from pathlib import Path
import plistlib
import secrets
import subprocess as sp
import sys
import time


def run(target):
    token = os.environ["APP_AGENT_TOKEN"]
    if len(token) != 64 or not secrets.compare_digest(sys.stdin.readline().strip(), token):
        return
    root = Path("." + Path("tools/name").read_text().strip()) / target / "dev"
    name = os.environ.get("APP_NAME", "Notes")
    app = root / os.environ.get("APP_NAMESPACE", "notes") / (name + ".app")
    if not app.exists():
        print(json.dumps(dict(error="NotBuilt", message=f"build {target} dev first")))
        return
    store = Path(os.environ["APP_FILES_DIR"]).resolve()
    device = os.environ.get("APP_SIMULATOR", "booted")
    sim = ["xcrun", "simctl"]
    if target == "ios":
        identifier = plistlib.loads((app / "Info.plist").read_bytes())["CFBundleIdentifier"]
        if os.environ["APP_AGENT_REOPEN"] != "1":
            sp.check_call(sim + ["install", device, app], stdout=sys.stderr)
        container = Path(sp.check_output(sim + ["get_app_container", device, identifier, "data"], text=True).strip())
        folder = container / "Library" / "Caches" / ("test-" + store.name)
        folder.mkdir(mode=0o700, exist_ok=True)
        env = dict(os.environ, SIMCTL_CHILD_APP_FILES_DIR=str(folder), SIMCTL_CHILD_APP_AGENT_TOKEN=token)
        sp.check_call(sim + ["launch", "--terminate-running-process", device, identifier], env=env, stdout=sys.stderr)
    else:
        folder = store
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
            temp.write_text(json.dumps(dict(q, token=token)))
            temp.replace(folder / "request")
            response = folder / "response"
            deadline = time.monotonic() + 15
            while not response.exists():
                if time.monotonic() >= deadline or (target == "macos" and child.poll() is not None):
                    print(json.dumps(dict(error="Timeout", message="Apple host did not respond")))
                    return
                time.sleep(.005)
            data = response.read_text()
            response.unlink()
            print(data)
    finally:
        if target == "ios":
            sp.run(sim + ["terminate", device, identifier], stdout=sys.stderr)
        else:
            child.kill()
            child.wait()


if __name__ == "__main__":
    try:
        run("ios")
    except (OSError, sp.CalledProcessError) as error:
        print(json.dumps(dict(error="Unsupported", message=str(error))))
