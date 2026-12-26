#!/usr/bin/env bash
set -euo pipefail
cp hosts/macos/headless/presentation.c "$APP_DEST/"
python3 - "$APP_DEST" <<'PY'
from pathlib import Path
import subprocess
import sys

app = Path(sys.argv[1])
parts = Path("patches/linux-host.patch").read_text().split("diff --git ")
shared = "".join("diff --git " + part for part in parts
                 if part.startswith("a/pkg/ui/") and part.split(" ", 1)[0].endswith(".blood")
                 and not part.startswith("a/pkg/ui/package.blood "))
subprocess.run(["patch", "-p1"], cwd=app.parent, input=shared, text=True, check=True)
p = app / "package.blood"
manifest = p.read_text()
link = 'common: Link { c_sources: ["storage.c"'
if link not in manifest:
    raise SystemExit("Missing headless storage link")
p.write_text(manifest.replace(link, 'macos: Link { c_sources: ["apple_device.m", "presentation.c", "storage.c"')
             .replace('libs: ["curl"]', 'c_flags: ["-std=c23", "-fobjc-arc"], frameworks: ["AppKit"]'))
PY
cd "$APP_DEST"
export MACOSX_DEPLOYMENT_TARGET=15.0
blood pkg lock
blood build "$APP_NAMESPACE.main" -o "$APP_NAME"
if [[ $APP_MODE == release ]] && grep -aq APP_AGENT_TOKEN "$APP_NAME"; then exit 1; fi
