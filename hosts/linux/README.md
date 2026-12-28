# Linux x86-64

Use the Ubuntu 24.04 dependencies in the [Linux setup guide](../../docs/setup.md#start-on-linux-x86-64). `bash install` downloads
the small Vulkan build and its headers and licenses into your user toolchain.
Its archive checksum is pinned in `tools/downloads`. No Rust installation
is needed. An explicit `WGPU_PREFIX` overrides the bundled version.

To build the dependency from source instead, install rustup, Git,
binutils, `libclang-19-dev` and `spirv-tools`, then run from the SDK checkout:

```sh
unset WGPU_PREFIX
bash install --wgpu-from-source
tools/build linux release
```

This installs to the same user-local directory as the download. For a custom
location, set `WGPU_PREFIX` to an absolute path and run
`bash hosts/linux/install-wgpu.sh`, then keep the variable set. The script installs
Rust nightly-2026-02-12 with `rust-src` via rustup. It rebuilds std with
immediate abort and no forced unwind tables for wgpu only. This removes Rust
panic diagnostics and backtraces, not Vulkan driver errors or warning logs.
The pinned wgpu build includes Vulkan and WGSL.

Release builds link an app-local `libwgpu_native.so` exporting only the
symbols the executable imports. Unused sections are discarded. The source
build also produces `oneg-renderer.a` for the exact Linux renderer and WGSL
in `oneg-renderer.sha256`. Other renderer revisions and older prefixes use
the general `hemo-wgpu.a`. Development builds and prefixes without a static
archive still copy the complete shared library. Rebuild after updating the
prefix and keep the matching library beside each executable;
`patchelf --print-rpath` should print `$ORIGIN`.

`patches/linux-wgpu.patch` specializes the pinned wgpu crates, not Blood.
When building the dependency, `wgpu-shaders.rs` runs Naga's WGSL parser and
validator, saves wgpu's pipeline interface, and emits a separate SPIR-V 1.3
module per entry point. Each is checked with `spirv-val` for Vulkan 1.1.
Runtime checks still cover the exact shader source, required device capability,
device limits, bindings and pipeline interfaces. The specialized library
rejects other instance flags and shader sources; it is not a general WebGPU
library. The renderer uses no indirect calls, timestamp normalization or
specialization constants. When updating Blood, review those assumptions and
the resource layouts before updating the renderer hashes in `install-wgpu.sh`.

Linux release builds optimize native C for size and let the linker discard
unused functions and data. Blood's runtime checks and trap locations remain. After
linking, the release app directory contains only the executable and its wgpu
library, not generated copies of the app and host sources.

`tools/cli build --target linux --package` creates a type-2 AppImage using
the descriptor's PNG icon or a default SVG. The runtime download is verified;
set `APPIMAGE_RUNTIME` to a local copy with the same checksum for offline
packaging. The AppImage includes wgpu-native, not the desktop stack or fonts.
Where FUSE is disabled, use `APPIMAGE_EXTRACT_AND_RUN=1 ./Notes.AppImage`.
Use `APP_FILES_DIR` with an existing private directory to keep data independent
of the launch directory.

Minimum glibc **2.35** for the tested Ubuntu build (ELF symbol versions);
Vulkan 1.1 or newer and a usable WSI driver are required. Mesa lavapipe works.
Tested on a fresh Ubuntu 22.04 container with these runtime packages:

```sh
apt-get install --no-install-recommends libibus-1.0-5 libatk-bridge2.0-0 \
  libwayland-client0 libxkbcommon0 libxcb-randr0 libharfbuzz0b libfontconfig1 \
  libfreetype6 mesa-vulkan-drivers libvulkan1 fonts-dejavu-core libcurl4
```

Add `fonts-noto-cjk` for Korean, Chinese and Japanese fallback. The host
looks up installed Noto CJK or Source Han faces through Fontconfig. It never
downloads fonts. Clipboard services need `xclip` or `wl-clipboard`; opening
links needs `xdg-utils` and a registered browser. Theme changes follow
`org.gnome.desktop.interface color-scheme` where installed.

Run `tests/check` using the isolated X11 session described in the [integration gate](../../docs/setup.md#integration-gate).
The Linux trace uses XTEST, IBus Hangul, AT-SPI and screenshots. To exercise
Wayland separately, use a compositor supporting `zwp_text_input_v3` (tested
with Sway, Fcitx5 Hangul, no `DISPLAY`). Focus Note, switch to Hangul, type
`gksrmf` and Space, then Save. Check `file-note-1` for `한글`.

The editor projects a bounded-history UTF-8 document into word-wrapped rows.
Mouse drag, Shift+arrows and Ctrl+Shift+Home/End extend selection across rows;
Ctrl+A, cut, copy, paste, undo and redo operate on the document. Linux wraps
using the window's measured text advances, preserving grapheme boundaries.
Nonfocused selected rows use whole-row highlighting, and long documents are not
virtualized. AT-SPI exposes visible controls, actions, editable document
text and selection, not the complete Orca text-navigation API. The bridge
targets one window. Wayland surrounding-text deletion is unsupported.

`patches/linux-host.patch` is checked by `patches/SHA256SUMS`. Retire its
accessibility/input paths when Blood provides working native equivalents
([blood#173](https://github.com/anomalyco/blood/issues/173),
[blood#174](https://github.com/anomalyco/blood/issues/174)). These track
AT-SPI and Wayland bindings, not the X11-specific or editor fixes. Remove
the remaining host changes once first-present mapping, CJK fallback, field
drag routing and unmodified paste payloads are supported upstream. The
`blood-cc` shim can go when the compiler no longer forces packed relative
relocations (which require glibc 2.36). Its `clang-oneg` alias enables
release LTO. The separate `linux-renderer.patch` requests only Vulkan,
creates optional pipelines on first use, starts growable buffers smaller and
uploads only dirty rows from the zero-initialized glyph atlas. Retire it when
the pinned renderer includes equivalent behavior.
