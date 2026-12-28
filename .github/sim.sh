set -euo pipefail
mkdir output
test "$(uname -m)" = arm64
curl -fsSL https://github.com/cameroncooke/AXe/releases/download/v2.4.1/AXe-macOS-homebrew-v2.4.1.tar.gz -o axe.tgz
echo 'f3cec3ea61330d728c4276e60fcaa1bc52e80457addb8a44755c543e9187b1ef  axe.tgz' | sha256sum -c -
tar xzf axe.tgz ./axe ./Frameworks ./AXe_AXe.bundle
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
cat >apps.json <<'JSON'
{"oneg":["app.notes",43,94,151,208,351],"expo":["org.notesbench.expo",38,87,145,210,350],"tauri":["org.notesbench.tauri",43,96,96,156,348]}
JSON
python3 -m venv env
env/bin/pip install pillow
env/bin/python .github/launch.py
