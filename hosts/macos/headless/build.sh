#!/usr/bin/env bash
set -euo pipefail
cp hosts/macos/headless/presentation.c "$APP_DEST/"
cd "$APP_DEST"
python3 - <<'PY'
from pathlib import Path

editor = Path("editor.blood")
editor.write_text(editor.read_text().replace("blank_hint: e.doc.len() > 0, ", ""))
p = Path("package.blood")
manifest = p.read_text()
link = 'common: Link { c_sources: ["storage.c"'
if link not in manifest:
    raise SystemExit("Missing headless storage link")
p.write_text(manifest.replace(link, 'macos: Link { c_sources: ["apple_device.m", "presentation.c", "storage.c"')
             .replace('libs: ["curl"]', 'c_flags: ["-std=c23", "-fobjc-arc"], frameworks: ["AppKit"]'))
PY
export MACOSX_DEPLOYMENT_TARGET=15.0
blood pkg lock
blood build "$APP_NAMESPACE.main" -o "$APP_NAME"
if [[ $APP_MODE == release ]] && grep -aq APP_AGENT_TOKEN "$APP_NAME"; then exit 1; fi
