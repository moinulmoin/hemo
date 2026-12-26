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
cargo build --locked --release --no-default-features --features vulkan,wgsl
sudo install -d /usr/local/include/webgpu
sudo install -m644 ffi/webgpu-headers/webgpu.h ffi/wgpu.h /usr/local/include/webgpu/
sudo install target/release/libwgpu_native.so /usr/local/lib/
sudo ldconfig
