#!/usr/bin/env bash
set -euo pipefail
app=${2:-$1/notes}
exe=${3:-Notes}
cd "$app"
install "${WGPU_PREFIX:-/usr/local}/lib/libwgpu_native.so" .
patchelf --set-rpath '$ORIGIN' "$exe"
patchelf --print-needed "$exe" | grep -qx libwgpu_native.so
