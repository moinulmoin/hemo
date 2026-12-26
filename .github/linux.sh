#!/usr/bin/env bash
set -euo pipefail
envfile=$(mktemp)
bash tests/session.sh "$envfile" &
session=$!
trap 'kill "$session" || true; rm -f "$envfile"' EXIT
for _ in {1..100}; do
    if xdotool get_desktop >/dev/null 2>&1; then break; fi
    kill -0 "$session"
    sleep .1
done
xdotool get_desktop
source "$envfile"
tests/check
/usr/bin/python3 examples/notes/storage.py headless linux
agent/ui.py record tests/notes.json --on headless --out "$RUNNER_TEMP/notes.json"
agent/ui.py replay "$RUNNER_TEMP/notes.json" --on linux --json
/usr/bin/python3 agent/ui.py ui examples/notes/library.json --on linux --json > "$RUNNER_TEMP/library-linux.jsonl" || true
