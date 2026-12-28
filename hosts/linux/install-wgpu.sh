#!/usr/bin/env bash
set -euo pipefail
prefix=${WGPU_PREFIX:-/usr/local}
[[ $prefix == /* ]] || { echo "WGPU_PREFIX must be absolute" >&2; exit 2; }
toolchain=nightly-2026-02-12-x86_64-unknown-linux-gnu
rustup toolchain install "$toolchain" --profile minimal --component rust-src --no-self-update
export RUSTUP_TOOLCHAIN="$toolchain"
rustc -Vv | grep -Fx 'commit-hash: 7057231bd78d6c7893f905ea1832365d4c5efe17'
echo "24ee3436f747470180e01a14bb9dea54eba96be15f65ab0407922a7132de84b4  $(rustc --print sysroot)/lib/rustlib/src/rust/library/Cargo.lock" | sha256sum -c -
src=$(mktemp -d)
trap 'rm -rf "$src"' EXIT
scripts=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$scripts/../.." && pwd)
(cd "$root" && sha256sum -c patches/SHA256SUMS)
source "$root/tools/downloads"
git clone --depth 1 -b v29.0.1.1 https://github.com/gfx-rs/wgpu-native.git "$src"
cd "$src"
test "$(git rev-parse HEAD)" = 6aed50955d934ac36049ba8d002034841633ae02
git submodule update --init ffi/webgpu-headers
echo '9f780c3e7e792c19ae22e708cf899eb177b5696c9ab61215c6ae235adcecbdb0  Cargo.lock
7bd23656d394f620a804b1f174444ea17082b6d330a2fca0c0e6b1121ec4b284  ffi/wgpu.h
a483031c3fed05ea5dd1c74082a71676c46c5b2b820ccca10da515c033efc997  ffi/webgpu-headers/webgpu.h' | sha256sum -c -
export LIBCLANG_PATH=/usr/lib/llvm-19/lib
export RUSTFLAGS='-Cforce-unwind-tables=no -Zunstable-options -Cpanic=immediate-abort -Zlocation-detail=none'
export RUSTFLAGS="$RUSTFLAGS --remap-path-prefix=$src=/src/wgpu-native --remap-path-prefix=$HOME=/build"
export CARGO_PROFILE_RELEASE_OPT_LEVEL=z CARGO_PROFILE_RELEASE_LTO=fat
export CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1 CARGO_PROFILE_RELEASE_PANIC=abort
export CARGO_PROFILE_RELEASE_STRIP=symbols
target=x86_64-unknown-linux-gnu
build() {
    cargo build --lib --locked --release --no-default-features --features "vulkan,wgsl,log/release_max_level_warn$1" \
        --target "$target" -Zbuild-std=std,panic_abort --message-format=json-render-diagnostics >> build.jsonl
}
build ""
cp "target/$target/release/libwgpu_native.so" .
cp "target/$target/release/libwgpu_native.a" hemo-wgpu.a
python3 - <<'PY'
import json, pathlib, shutil
for line in pathlib.Path("build.jsonl").read_text().splitlines():
    item = json.loads(line)
    if item["reason"] == "compiler-artifact" and item["target"]["name"] in ("wgpu_core", "wgpu_hal"):
        path = pathlib.Path(item["manifest_path"]).parent
        shutil.copytree(path, path.name)
PY
patch --batch --fuzz=0 -p1 < "$root/patches/linux-wgpu.patch"
echo '4470401ffd027ccc23b9b58ba294fbeaa5056ebe246cdaa07c86670c6e32faf9  Cargo.lock' | sha256sum -c -
curl -fsSL --retry 3 "https://raw.githubusercontent.com/anomalyco/blood/$rev/pkg/ui/linux/shaders.wgsl.inc" -o shaders.wgsl.inc
echo 'c7571752db275292160e40c65b508c84b88c2f672f300d7beba2a9753e760c2b  shaders.wgsl.inc' | tee oneg-renderer.sha256 | sha256sum -c -
echo '89db00c557478f49549cd9c241041ce9d1e91a88278bdd13779e5e30afadbfd8  wgpu_linux.c' >> oneg-renderer.sha256
install -Dm644 "$scripts/wgpu-shaders.rs" src/bin/oneg-shaders.rs
env -u RUSTFLAGS CARGO_PROFILE_DEV_DEBUG=0 cargo run --locked --bin oneg-shaders \
    --no-default-features --features vulkan,wgsl,wgc/serde
for shader in *.spv; do spirv-val --target-env vulkan1.1 "$shader"; done
build ",wgc/serde,oneg"
python3 "$scripts/wgpu-licenses.py" "$(rustc --print sysroot)"
cat "$scripts/wgpu-native.LICENSE" >> NOTICES.txt
admin=()
if [[ $prefix == /usr/local && ! -w $prefix ]]; then admin=(sudo); fi
"${admin[@]}" install -d "$prefix/include/webgpu" "$prefix/lib"
"${admin[@]}" install -m644 ffi/webgpu-headers/webgpu.h ffi/wgpu.h "$prefix/include/webgpu/"
"${admin[@]}" install libwgpu_native.so "$prefix/lib/"
"${admin[@]}" install -m644 hemo-wgpu.a "$prefix/lib/"
"${admin[@]}" rm -f "$prefix/lib/oneg-renderer.sha256"
"${admin[@]}" install -m644 "target/$target/release/libwgpu_native.a" "$prefix/lib/oneg-renderer.a"
"${admin[@]}" install -Dm644 NOTICES.txt "$prefix/share/licenses/wgpu-native/NOTICES.txt"
"${admin[@]}" install -m644 oneg-renderer.sha256 "$prefix/lib/"
if [[ $prefix == /usr/local ]]; then "${admin[@]}" ldconfig; fi
