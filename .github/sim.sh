set -euo pipefail
mkdir output
test "$(uname -m)" = arm64
curl -fsSL https://github.com/mobile-dev-inc/maestro/releases/download/cli-2.14.0/maestro.zip -o maestro.zip
echo '8ec4d45b57d8fe1cabac5063fba93fe8badd1b0768a01918be2c192b28b96500  maestro.zip' | sha256sum -c -
unzip -q maestro.zip
export SIM=$(xcrun simctl list devices available -j | python3 -c '
import sys,json
print(max((key.endswith("18-5"),d["name"]=="iPhone 16",d["udid"]) for key,ds in json.load(sys.stdin)["devices"].items() if "iOS-" in key for d in ds if d["name"].startswith("iPhone") and "Max" not in d["name"] and "SE" not in d["name"])[2])')
trap 'xcrun simctl shutdown "$SIM" || true' EXIT
xcrun simctl bootstatus "$SIM" -b >/dev/null
xcrun simctl getenv booted SIMULATOR_RUNTIME_VERSION || true
for file in inputs/*/*.zip; do
    app=$(basename "$file" .zip)
    ditto -x -k "$file" "$app"
    xcrun simctl install booted "$app/Notes.app"
done
xcrun simctl ui booted appearance light
mkdir flows
while read -r app package search row; do
    cat > "flows/$app.yaml" <<EOF
appId: $package
---
- launchApp
- waitForAnimationToEnd
- tapOn:
    point: "11%,11%"
- waitForAnimationToEnd
- tapOn:
    point: "30%,$search%"
- inputText: "1000"
- waitForAnimationToEnd
- takeScreenshot: $app-search
- tapOn:
    point: "25%,$row%"
- tapOn:
    point: "25%,33%"
- inputText: "zebra"
- tapOn:
    point: "89%,11%"
- waitForAnimationToEnd
- takeScreenshot: $app-save
- stopApp
- launchApp
- waitForAnimationToEnd
- tapOn:
    point: "11%,11%"
- tapOn:
    point: "30%,$search%"
- inputText: "zebra"
- waitForAnimationToEnd
- takeScreenshot: $app-reopened
EOF
done <<'APPS'
oneg app.notes 18 24
expo org.notesbench.expo 17 24
tauri org.notesbench.tauri 11 18
APPS
export MAESTRO_CLI_NO_ANALYTICS=1 MAESTRO_DRIVER_STARTUP_TIMEOUT=240000
maestro/bin/maestro --device "$SIM" test --test-output-dir results flows > "$RUNNER_TEMP/check.log" 2>&1 || {
    grep -Ei 'exception|error|failure|timed out' "$RUNNER_TEMP/check.log" | cut -c1-150 | tail -10 || true
}
find results -name '*.png' -exec cp {} output/ \;
test -n "$(ls output)"
