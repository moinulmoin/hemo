"""Check aggregation without installing additional platform SDKs."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def run(*args):
    return subprocess.run(["tools/cli", "build", "--target", "all", "--json", *args],
                          capture_output=True, text=True, timeout=180)


assert run("--package").returncode == 2
with tempfile.TemporaryDirectory() as tmp:
    app = Path(tmp) / "sample app"
    subprocess.run(["tools/cli", "new", app], check=True)
    source = app / "app.blood"
    key = json.loads(subprocess.check_output(["tools/cli", "docs", "ctrl", "--json"]))["results"][0]
    shortcut = key["example"].replace(".Add", ".Increment")
    source.write_text(source.read_text().replace('    v.col(', f'    {shortcut}\n    v.col('))
    result = run("--dev", "--app", app)
    report = json.loads(result.stdout)
    targets = {row["target"]: row for row in report["targets"]}
    assert set(targets) == {"macos", "ios", "linux", "android", "windows"}, targets
    assert targets["linux"]["status"] == "built", report
    assert Path(targets["linux"]["message"]).is_file()
    for target in ("ios", "macos"):
        assert targets[target]["status"] == "skipped" and "Mac" in targets[target]["message"]
    assert all(row["message"] for row in targets.values())
    assert report["ok"] and result.returncode == 0, report

    sys.path.insert(0, str(Path("agent").resolve()))
    from ui import Host, xdo
    os.environ.update(APP_NAME="Hello", APP_NAMESPACE="hello", APP_DIR=str(app))
    host = Host("linux", tmp)
    try:
        host.open()
        host.send()
        xdo("key", "ctrl+j")
        deadline = time.monotonic() + 5
        while not any(n["name"] == "Count: 1" for n in host.send()["nodes"]):
            assert time.monotonic() < deadline, "docs ctrl did not bind the PC Ctrl key"
            time.sleep(.025)
    finally:
        host.close()

    source.write_text(source.read_text().replace("v.button(", "v.buton("))
    result = run("--dev", "--app", app)
    report = json.loads(result.stdout)
    assert not report["ok"] and result.returncode == 1
    assert len(report["targets"]) == 5
    failure = next(row for row in report["targets"] if row["target"] == "linux")
    assert failure["status"] == "failed" and "docs ui.View.button" in failure["message"], failure

    source.write_text(source.read_text().replace("v.buton(", "v.button(").replace("cmd: true", "\n        control: true\n    "))
    result = subprocess.run(["tools/cli", "build", "--dev", "--target", "linux", "--app", app, "--json"],
                            capture_output=True, text=True)
    assert result.returncode == 1 and "ui.Mods { cmd: true }" in json.loads(result.stdout)["message"], result

    source.write_text(Path("tools/blank/app.blood").read_text().replace("v.button(", "let width = _env.width\n        v.button("))
    result = subprocess.run(["tools/cli", "check", "--app", app, "--json"], capture_output=True, text=True)
    assert result.returncode == 1 and "docs width" in json.loads(result.stdout)["message"], result
