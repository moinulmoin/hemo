#!/usr/bin/env bash
set -euo pipefail
app=${2:-$1/notes}
exe=${3:-Notes}
cd "$app"
lib=${WGPU_PREFIX:-/usr/local}/lib
if [[ $APP_MODE == release && -f $lib/hemo-wgpu.a ]]; then
    archive="$lib/hemo-wgpu.a"
    if [[ -f $lib/oneg-renderer.a && -f $lib/oneg-renderer.sha256 ]] &&
       (cd "$1/pkg/ui/linux" && sha256sum --check --status "$lib/oneg-renderer.sha256"); then
        archive="$lib/oneg-renderer.a"
    fi
    exports=$(mktemp)
    trap 'rm -f "$exports"' EXIT
    nm -D -u -P "$exe" | awk '
        BEGIN { print "{ global:" }
        $1 ~ /^wgpu[A-Za-z0-9_]+$/ { print $1 ";" }
        END { print "local: *; };" }
    ' > "$exports"
    clang-19 -shared -fuse-ld=lld -Wl,--gc-sections,--icf=safe,--no-undefined-version,-z,defs,-z,nopack-relative-relocs \
        -Xlinker "--version-script=$exports" -Wl,--whole-archive "$archive" -Wl,--no-whole-archive \
        -ldl -lpthread -lm -o libwgpu_native.so
elif [[ $APP_MODE == release ]] || ! cmp -s "$lib/libwgpu_native.so" libwgpu_native.so; then
    install "$lib/libwgpu_native.so" .
fi
if [[ $APP_MODE == release ]]; then
    strip --strip-unneeded "$exe" libwgpu_native.so
fi
if [[ $(patchelf --print-rpath "$exe") != '$ORIGIN' ]]; then patchelf --set-rpath '$ORIGIN' "$exe"; fi
patchelf --print-needed "$exe" | grep -qx libwgpu_native.so
if [[ $APP_MODE == release && $APP_TARGET == linux ]]; then
    mapfile -t generated < .generated
    rm -f -- "${generated[@]}" .generated .lock-stamp
fi
