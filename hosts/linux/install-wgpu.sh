#!/usr/bin/env bash
set -euo pipefail
src=$(mktemp -d)
trap 'rm -rf "$src"' EXIT
git clone --depth 1 -b v29.0.1.1 https://github.com/gfx-rs/wgpu-native.git "$src"
cd "$src"
test "$(git rev-parse HEAD)" = 6aed50955d934ac36049ba8d002034841633ae02
git submodule update --init ffi/webgpu-headers
export CARGO_PROFILE_RELEASE_OPT_LEVEL=z CARGO_PROFILE_RELEASE_LTO=fat
export CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1 CARGO_PROFILE_RELEASE_PANIC=abort
export CARGO_PROFILE_RELEASE_STRIP=symbols
cargo build --locked --release --no-default-features --features vulkan,wgsl,log/release_max_level_warn
prefix=${WGPU_PREFIX:-/usr/local}
[[ $prefix == /* ]] || { echo "WGPU_PREFIX must be absolute" >&2; exit 2; }
admin=()
if [[ $prefix == /usr/local && ! -w $prefix ]]; then admin=(sudo); fi
"${admin[@]}" install -d "$prefix/include/webgpu" "$prefix/lib"
"${admin[@]}" install -m644 ffi/webgpu-headers/webgpu.h ffi/wgpu.h "$prefix/include/webgpu/"
"${admin[@]}" install target/release/libwgpu_native.so "$prefix/lib/"
if [[ $prefix == /usr/local ]]; then "${admin[@]}" ldconfig; fi
