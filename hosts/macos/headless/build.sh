#!/usr/bin/env bash
set -euo pipefail
cp hosts/macos/headless/presentation.c "$APP_DEST/"
python3 - "$APP_DEST" <<'PY'
from pathlib import Path
import sys

app = Path(sys.argv[1])
p = app / "package.blood"
manifest = p.read_text()
link = 'common: Link { c_sources: ["storage.c"'
if link not in manifest:
    raise SystemExit("Missing headless storage link")
p.write_text(manifest.replace(link, 'macos: Link { c_sources: ["apple_device.m", "presentation.c", "storage.c"')
             .replace('libs: ["curl"]', 'c_flags: ["-std=c23", "-fobjc-arc"], frameworks: ["AppKit"]'))
PY
root=$PWD
cd "$APP_DEST"
export MACOSX_DEPLOYMENT_TARGET=15.0
bash "$root/tools/lock"
flags=()
if [[ $APP_MODE != release ]]; then flags=(--dev); fi
blood build "$APP_NAMESPACE.main" ${flags[@]+"${flags[@]}"} -o "$APP_NAME"
if [[ $APP_MODE == release ]] && grep -aq APP_AGENT_TOKEN "$APP_NAME"; then exit 1; fi
