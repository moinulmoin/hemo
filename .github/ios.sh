#!/usr/bin/env bash
set -euo pipefail
test "$(uname -m)" = arm64
xcrun --sdk iphonesimulator clang -std=c23 -fsyntax-only -x c /dev/null
tools/build ios dev
simulator=$(python3 - <<'PY'
import json
import subprocess

devices = json.loads(subprocess.check_output(["xcrun", "simctl", "list", "devices", "available", "-j"]))["devices"]
phones = []
for runtime, candidates in devices.items():
    if ".iOS-" not in runtime:
        continue
    version = tuple(map(int, runtime.split(".iOS-")[1].split("-")))
    if version >= (17, 4):
        for device in candidates:
            if device["name"].startswith("iPhone"):
                phones.append((version[:2] == (18, 5), version, device["udid"]))
if not phones:
    raise SystemExit("No available iPhone simulator with iOS 17.4 or newer")
print(max(phones)[2])
PY
)
export APP_SIMULATOR="$simulator"
trap 'xcrun simctl shutdown "$APP_SIMULATOR" || true' EXIT
xcrun simctl bootstatus "$APP_SIMULATOR" -b
tools/cli replay "$RUNNER_TEMP/notes.json" --on ios --json
APP_DIR=examples/notes APP_NAMESPACE=notes APP_NAME=Notes python3 tests/field_verify.py --target ios --app notes --shots "$RUNNER_TEMP/field-shots"
python3 agent/ui.py ui examples/notes/library-compact.json --on ios --json > "$RUNNER_TEMP/library-ios.jsonl"
