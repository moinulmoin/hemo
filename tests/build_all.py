"""Check aggregation without installing additional platform SDKs."""
import json
from pathlib import Path
import subprocess
import tempfile


def run(*args):
    return subprocess.run(["tools/cli", "build", "--target", "all", "--json", *args],
                          capture_output=True, text=True, timeout=180)


assert run("--package").returncode == 2
with tempfile.TemporaryDirectory() as tmp:
    app = Path(tmp) / "sample app"
    subprocess.run(["tools/cli", "new", app], check=True)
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

    source = app / "app.blood"
    source.write_text(source.read_text().replace("v.button(", "v.buton("))
    result = run("--dev", "--app", app)
    report = json.loads(result.stdout)
    assert not report["ok"] and result.returncode == 1
    assert len(report["targets"]) == 5
    failure = next(row for row in report["targets"] if row["target"] == "linux")
    assert failure["status"] == "failed" and "docs ui.View.button" in failure["message"], failure

    source.write_text(source.read_text().replace("v.buton(", "let width = _env.width\n        v.button("))
    result = subprocess.run(["tools/cli", "check", "--app", app, "--json"], capture_output=True, text=True)
    assert result.returncode == 1 and "docs width" in json.loads(result.stdout)["message"], result
