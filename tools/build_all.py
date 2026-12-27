"""Run the normal single-target build (including its prerequisites) for each OS."""
import json
from pathlib import Path
import subprocess
import sys

TARGETS = {
    "macos": "Use an Apple Silicon Mac with the macOS SDK.",
    "ios": "Use an Apple Silicon Mac with Xcode and the iOS simulator SDK.",
    "windows": "Use Windows with Visual Studio or Linux/macOS with a configured XWIN SDK.",
    "linux": "Use Linux x86-64.",
    "android": "Use Linux or macOS with the Android SDK, NDK and JDK.",
}


def build(command, app, target, dev):
    args = [command, "build", "--app", app, "--target", target, "--json"]
    if dev:
        args.append("--dev")
    result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode in (130, -2):
        raise KeyboardInterrupt
    try:
        report = json.loads(result.stdout)
    except ValueError:
        return "failed", (result.stderr or result.stdout).strip() or f"CLI exited {result.returncode}"
    if result.returncode == 0 and report["ok"]:
        return "built", report["message"]
    if result.returncode in (3, 4) and report["error"] in ("Toolchain", "Unsupported"):
        fix = TARGETS[target] if result.returncode == 4 else report["fix"]
        return "skipped", "\n".join(dict.fromkeys([report["message"], fix]))
    return "failed", report["message"]


def main(app, dev, structured):
    slug = Path("tools/name").read_text().strip()
    command = Path.cwd() / ("." + slug) / ("command.exe" if sys.platform == "win32" else "command")
    rows = []
    for target in TARGETS:
        status, message = build(command, app, target, dev)
        rows.append(dict(target=target, status=status, message=message))
        if not structured:
            print(f"{target}: {status} — {message}", flush=True)
    failed = any(row["status"] == "failed" for row in rows)
    built = any(row["status"] == "built" for row in rows)
    code = 1 if failed else 0 if built else 3
    if structured:
        print(json.dumps(dict(ok=not code, command="build", targets=rows,
                              error="Failed" if failed else "" if built else "Toolchain",
                              message="See targets for artifacts and diagnostics",
                              fix="Resolve the reported target errors and retry" if code else "")))
    return code


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1], "--dev" in sys.argv[2:], "--json" in sys.argv[2:]))
    except KeyboardInterrupt:
        sys.exit(130)
