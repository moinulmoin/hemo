#!/usr/bin/env bash
set -euo pipefail
dest=$(realpath "$1")
app=${2:-$dest/notes}
exe=${3:-Notes}
icon=${4:-}
[[ "$exe" =~ ^[[:alnum:]_][-[:alnum:]_.[:space:]]*$ ]] || exit 2
[[ "$dest" != */dev ]] || exit 2
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
dir=$tmp/AppDir
mkdir -p "$dir/usr/bin"
install "$app/$exe" "$dir/usr/bin/app"
install "$app/libwgpu_native.so" "$dir/usr/bin/"
install -Dm644 "$(dirname "$0")/wgpu-native.LICENSE" "$dir/usr/share/licenses/wgpu-native/LICENSE"
strip --strip-unneeded "$dir/usr/bin/app"
ln -s usr/bin/app "$dir/AppRun"
printf '[Desktop Entry]\nType=Application\nName=%s\nExec=AppRun\nIcon=app\nCategories=Utility;\n' "$exe" > "$dir/app.desktop"
if [[ -n "$icon" ]]; then
    cp "$icon" "$dir/app.png"
    ln -s app.png "$dir/.DirIcon"
else
    printf '%s\n' '<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128"><rect width="128" height="128" rx="24" fill="#265b77"/><path d="M30 40h68M30 64h68M30 88h40" stroke="white" stroke-width="8"/></svg>' > "$dir/app.svg"
    ln -s app.svg "$dir/.DirIcon"
fi
runtime=${APPIMAGE_RUNTIME:-$tmp/runtime}
if [[ ! -f "$runtime" ]]; then
    curl -fsSL https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-x86_64 -o "$runtime"
fi
echo "617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46  $runtime" | sha256sum -c -
out=$dest/$exe.AppImage
mksquashfs "$dir" "$tmp/fs" -b 1M -comp zstd -Xcompression-level 22 -noappend -all-root -no-progress -quiet
cat "$runtime" "$tmp/fs" > "$out"
chmod +x "$out"
echo "$out"
