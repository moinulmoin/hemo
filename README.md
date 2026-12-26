# Native apps in Blood · 0.1 preview

One `app.blood` and one `app.json` become a native application. The framework
generates sibling sources and a private Blood workspace per target; it does not
rewrite your app, embed a browser, or fork the renderer. Start with the counter
or [Notes](examples/notes/app.blood). [Architecture](ARCHITECTURE.md) describes
the generator and host contract. Platform coverage is **not** uniform.

## Start on Linux x86-64

Install the official Blood **0.0.24** release in `~/.blood/bin`, including its
adjacent `std-store`. The CLI requires Bash, Python 3.10+ and the compiler.
Ubuntu 24.04 build and test dependencies:

```sh
sudo apt-get install clang-19 lld-19 patchelf squashfs-tools pkg-config libcurl4-openssl-dev libwayland-dev wayland-protocols libxcb1-dev 'libxcb-*-dev' libxkbcommon-dev libxkbcommon-x11-dev libfreetype-dev libharfbuzz-dev libfontconfig-dev mesa-vulkan-drivers xvfb xauth openbox dbus-x11 ibus ibus-hangul libibus-1.0-dev libatk-bridge2.0-dev python3-pyatspi at-spi2-core xdotool xclip fonts-noto-cjk imagemagick unzip zip patch curl
curl -fL https://github.com/gfx-rs/wgpu-native/releases/download/v29.0.1.1/wgpu-linux-x86_64-release.zip -o /tmp/wgpu.zip
echo '95a4d90c071005a98d03eab348beaa6b07e16eb00d1dcdb9f8348f75eb97ec5a  /tmp/wgpu.zip' | sha256sum -c -
sudo unzip -o /tmp/wgpu.zip 'include/*' 'lib/*.so' -d /usr/local
sudo ldconfig
```

Alternatively, `hosts/linux/install-wgpu.sh` builds the smaller Vulkan-only
library with Cargo. The first framework build downloads and verifies the pinned
Blood sources. Subsequent builds reuse the archive. From the framework checkout:

```sh
export PATH="$PWD/tools:$PATH"
cli doctor --json
cli new ../counter --template blank
cd ../counter
cli check --json
cli build --target headless --dev
cli ui see --on headless --json
cli dev --target linux
```

`tools/cli` bootstraps the Blood command in `tools/command`. To use the product
slug shown in generated guidance after first run, add the generated launcher
to PATH from the checkout: `export PATH="$PWD/.$(<tools/name)/bin:$PATH"`.
The slug lives in `tools/name`. Programs and agents can always call the
absolute `tools/cli` path instead. The default app
is the current directory if it contains `app.json`, otherwise the bundled Notes.
Pass `--app DIR` to select one explicitly. Relative paths use the caller's cwd.

## Commands

| Command | Behavior |
|---|---|
| `new DIR [--template blank\|notes]` | Create a new directory, source, descriptor, `AGENTS.md` and `.agents/skills/blood-app/SKILL.md`. Never overwrite. |
| `doctor [--target TARGET]` | Check compiler, host and core prerequisites. It does not attest signing, graphics or a connected device. |
| `build [--target TARGET] [--dev]` | Default is release for the current host. `--package` also produces the Linux AppImage. Returns the artifact path. |
| `dev` | Watch app files on Linux. Recompile while the old process runs. On success, transfer the private draft, wait for the replacement's first frame, then close the old app. `--target headless` uses the same loop. |
| `test` | Build and run headless assertions. Projects can add `test.blood` with `pub fn main() -> u8` in the app namespace. Otherwise checks draft round-trip or opt-out. The bundled Notes runs runtime tests. |
| `check` | As above plus Blood lint and a basic layout check for empty literal keys and negative fixed sizes. Quiet on success. Both require the Linux headless build dependencies. |
| `docs QUERY` | Search local guides and code declarations without network access. Try `docs state`, `docs api`, `docs testing`. |
| `ui see\|tap\|type\|activate\|wait\|back\|shot` | Run a dev action, or pass a [JSON trace](tests/notes.json) or `-` for stdin. Each invocation starts a fresh host. |
| `record TRACE --out FILE` | Capture expectations for scripted actions, not arbitrary human input. |
| `replay FILE --on headless,linux` | Compare steps and report the first mismatch per host. `all` requires every adapter; it never substitutes a headless host. |
| `mcp --on headless` | JSON-RPC on stdin/stdout. The `ui` tool keeps its process between calls. |

All commands accept `--json` and are non-interactive. The core response is
`{ok,command,error,message,fix}`. `dev` emits events; docs returns matches;
the agent uses versioned JSON lines; MCP uses its own JSON-RPC framing.
Exit codes: **0** success; **1** failed operation, no docs hits or test failure;
**2** invalid invocation; **3** missing toolchain or signing inputs; **4**
unsupported build/host combination; **130** interrupted watch. Agent failures
also carry protocol-specific codes. Never check signing material into a project.

## Targets and limits

- Linux builds `linux`, `headless`, `android` and unsigned `windows`. Keep
  `libwgpu_native.so` beside the Linux executable. X11 automation requires
  an isolated desktop, AT-SPI and system Python with `pyatspi`. Neither
  Wayland input automation nor headless screenshots are equivalent.
- Windows cross-build: LLVM 19, NSIS, ImageMagick and `XWIN` pointing to
  an absolute x64 xwin SDK/CRT splat. No Windows-native build or signing path.
- macOS and iOS require Apple Silicon with Xcode. Release builds create a
  disk image or archive. An archive is not a signed device IPA. Physical
  iPhone control and notarization are outside this preview.
- Android: JDK 21, `ANDROID_HOME` (default `~/android-sdk`) with SDK 35,
  build-tools 35.0.0 and NDK 29.0.14206865. The APK targets arm64. Use
  `--dev` for local debug signing. Release requires `ANDROID_KEYSTORE`,
  `ANDROID_KEY_ALIAS`, `ANDROID_STORE_PASSWORD` and optionally
  `ANDROID_KEY_PASSWORD`. A phone needs Vulkan.
- Use disposable data. Notes stores up to 64 KiB per note, with a separate
  index and read-only migration from the old document. See the
  [storage and shortcut guide](examples/notes/README.md).
  Development drafts are capped at 64 KiB, never a
  substitute for a save. Linux dev data lives under `.<slug>/data/<id>`;
  the release file service uses `APP_FILES_DIR` or the working directory.
  Recordings contain plaintext. Do not build two apps for the same target
  and mode concurrently in one checkout.

## Integration gate

Run from the checkout with a private X server. First shell:

```sh
xvfb-run -n 66 -s '-screen 0 1200x830x24' dbus-run-session -- bash tests/session.sh /tmp/notes.env
```

Second shell:

```sh
source /tmp/notes.env
for t in linux headless; do tools/build "$t" && tools/build "$t" dev || exit 1; done
tests/check /tmp/shots
```

The gate checks release isolation, byte-identical source, runtime assertions,
agent authentication, recording and replay, docs examples and the Linux
editor/IME/save/reopen/accessibility trace. It does not certify other hosts.
Run `python3 examples/notes/storage.py headless linux` in the same session
to test 1,000 nonempty notes, legacy import and the per-note limit.
