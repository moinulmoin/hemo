# ONeg setup and reference

The universal donor for apps. One Blood codebase. Every OS.

0.1.5 preview

Start with `app.blood` and `app.json`. Put supporting code in sibling `.blood`
files in the same namespace; reserve `test.blood` for headless tests. The framework
generates sibling sources and a private Blood workspace per target; it does not
rewrite your app, embed a browser, or fork the renderer. Start with the counter
or [Notes](../examples/notes/app.blood). [Architecture](../ARCHITECTURE.md) describes
the generator and host contract. Platform coverage is **not** uniform.
See the [0.1.5 release notes](release-0.1.5.md) for what changed, tested targets and limits.

## Start on an Apple Silicon Mac

Use Xcode with the macOS SDK and Python 3.10 or newer. On a fresh Mac run
`xcode-select --install` for the command-line tools. Install full Xcode from
the App Store for iOS. The checkout is the SDK: keep it where you install it.
Clone the SDK once, then run the installer from that checkout:

~~~sh
git clone https://github.com/moinulmoin/oneg.git
cd oneg
bash install
export PATH="$HOME/.local/bin:$PATH"
app=$(<tools/name)
"$app" doctor --json
"$app" new ../counter
cd ../counter
"$app" check
"$app" test
"$app" build --target headless --dev
"$app" ui see --on headless --json
"$app" dev --target macos
~~~

Edit `app.blood` while the app is running. Stop the watcher with Ctrl+C.
From the app directory, run `dmg=$("$app" build --target macos)` and
`open "$dmg"` to mount the release disk image, then open the app inside it.
On Linux and macOS, `dev` swaps the compiled app inside the running window.
Compatible edits keep live state, scroll and focus. Changing the state layout
or descriptor restarts from the app's draft instead. A compiler error leaves
the last good app running. Simple labels and spacing in `draw` can preview
before compilation finishes. See [limits](../ARCHITECTURE.md#development-reload).
For a phone simulator, install an iOS runtime in Xcode and boot a simulator:

~~~sh
open -a Simulator
"$app" doctor --target ios
"$app" dev --target ios
~~~

If several simulators are running, set `APP_SIMULATOR` to a booted UDID.
After stopping `dev`, `"$app" build --target ios` produces a device
archive and an adjacent simulator `.app`. Drag the `.app` into Simulator
and tap its icon. The device archive is not an installable IPA.
If no simulator exists, list installed runtimes and substitute an available
runtime ID for the example below:

~~~sh
xcrun simctl list runtimes
export APP_SIMULATOR=$(xcrun simctl create NotesPhone com.apple.CoreSimulator.SimDeviceType.iPhone-16 com.apple.CoreSimulator.SimRuntime.iOS-18-5)
xcrun simctl boot "$APP_SIMULATOR"
xcrun simctl bootstatus "$APP_SIMULATOR"
~~~

### Android from Mac or Linux

Install JDK 17 or 21 (`brew install --cask temurin@21` on Mac or
`sudo apt-get install openjdk-21-jdk` on Ubuntu). Use an existing Android
SDK or install its command-line tools from the framework checkout. On Linux,
install the Ubuntu dependencies below first. Review Google's licenses yourself
when `sdkmanager` asks. The build needs no device; `dev` reinstalls the app
on an unlocked arm64-capable Vulkan device or emulator with USB debugging
authorized. Set `ANDROID_SERIAL` if several are connected.

~~~sh
export ANDROID_HOME="${ANDROID_HOME:-$HOME/android-sdk}"
bash install --android-tools
export PATH="$HOME/.local/bin:$ANDROID_HOME/platform-tools:$PATH"
app=$(<tools/name)
"$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" --sdk_root="$ANDROID_HOME" \
  'platform-tools' 'platforms;android-35' 'build-tools;35.0.0' 'ndk;29.0.14206865'
"$app" doctor --target android
"$app" new ../mobile --template notes
cd ../mobile
"$app" check
"$app" test
"$app" build --target android --dev
adb devices
"$app" dev --target android
~~~

Omit `--template notes` for the counter. For a release, set the signing
variables under [Targets and limits](#targets-and-limits), then run
`apk=$("$app" build --target android)` and `adb install "$apk"`.
Open the app from the launcher. A debug build with a different signing key
must be removed first; uninstalling deletes its local data.

## Start on Linux x86-64

Use Ubuntu 24.04 with Git, Bash, Python 3.10+, `xz-utils` and a graphical session.
Start in a fresh directory. Skip the clone if already in the SDK checkout.

~~~sh
git clone https://github.com/moinulmoin/oneg.git
cd oneg
sudo apt-get update
sudo apt-get install clang-19 lld-19 patchelf squashfs-tools pkg-config libcurl4-openssl-dev libwayland-dev wayland-protocols libxcb1-dev 'libxcb-*-dev' libxkbcommon-dev libxkbcommon-x11-dev libfreetype-dev libharfbuzz-dev libfontconfig-dev mesa-vulkan-drivers xvfb xauth openbox dbus-x11 ibus ibus-hangul libibus-1.0-dev libatk-bridge2.0-dev python3-pyatspi at-spi2-core xdotool xclip fonts-noto-cjk imagemagick unzip zip patch curl
bash install
export PATH="$HOME/.local/bin:$PATH"
app=$(<tools/name)
"$app" doctor --json
"$app" new ../journal --template notes
cd ../journal
"$app" check
"$app" test
"$app" dev --target linux
~~~

After Ctrl+C, run `image=$("$app" build --target linux --package)` and
`"$image"` to open the release. Without FUSE, use
`"$image" --appimage-extract-and-run`. For the counter instead, omit
`--template notes` when creating a new directory.

## Start on Windows x64

Install Python 3.10+ (`python` on PATH), Git for Windows, Visual Studio 2022
Build Tools with Desktop development with C++ and the Windows SDK, and LLVM.
Windows GUI builds also need ImageMagick 7; release installers need NSIS 3.
In PowerShell:

~~~powershell
git clone https://github.com/moinulmoin/oneg.git
cd oneg
python -X utf8 hosts/windows/cli.py
$env:Path = "$HOME\.local\bin;$env:Path"
oneg doctor
oneg new ..\counter
cd ..\counter
oneg check
oneg test
oneg ui run --build --on windows see
oneg dev
~~~

Keep the checkout. The PATH change lasts for this shell. Add `--template notes`
to `new` for Notes. `dev` opens a window, without live reload. Close it and
run `oneg build` to produce an unsigned installer and adjacent portable
executable. See [Windows setup](../hosts/windows/README.md) for details.

## What the installer changes

`bash install` needs no sudo. It verifies a pinned Blood **0.0.24** archive,
installs it in `~/.local/share/<slug>`, and symlinks the product command into
`~/.local/bin`. If necessary it adds that directory to Bash or Zsh startup
files once. Use the export above for the current shell. It leaves existing
Blood installations alone. On Linux it also installs the pinned wgpu-native
library locally, including the static archive used to shrink release builds.
The [Linux guide](../hosts/linux/README.md) explains how to build it from source
instead. Toolchain URLs and hashes live in
`tools/downloads`; the product slug lives in `tools/name`. Run the installer
again after moving the checkout. An existing `hemo` or `hemo.cmd` launcher from
an earlier install is left in place; it keeps pointing at this checkout and
working after the new install. Remove it yourself if you no longer want the
old name. The first build downloads and verifies Blood
sources; subsequent builds reuse that archive.

The default app is the current directory if it contains `app.json`, otherwise
the bundled Notes. Pass `--app DIR` to override it. Relative paths use the
caller's cwd. Without a PATH entry, use the absolute path to `tools/cli` on
Mac or Linux, or `& "$HOME\.local\bin\oneg.cmd"` in PowerShell.

## Commands

| Command | Behavior |
|---|---|
| `new DIR [--template blank\|notes]` | Create a new directory, source, descriptor, `AGENTS.md` and `.agents/skills/blood-app/SKILL.md`. Never overwrite. |
| `doctor [--target TARGET]` | Check compiler, host and core prerequisites. It does not attest signing, graphics or a connected device. |
| `build [--target TARGET] [--dev]` | Default is release for the current host. `--package` also produces the Linux AppImage. Returns the artifact path. |
| `build --target all [--dev]` | Try all five OS targets on this machine. Prints each artifact, missing prerequisite or failure. Start with `--dev` to avoid release signing. `docs platforms` explains differences. |
| `dev` | Launch once on Windows. Watch on Mac or Linux. Swap compatible Linux and macOS apps in process. Headless restarts from a draft; Android and iOS simulator adapters reinstall before restoring. |
| `test` | Build and run headless assertions. Projects can add `test.blood` with `pub fn main() -> u8` in the app namespace. Otherwise checks draft round-trip or opt-out. The bundled Notes runs runtime tests. |
| `check` | As above plus Blood lint and a basic layout check for empty literal keys and negative fixed sizes. Quiet on success. Both use the host's headless build. |
| `docs QUERY` | Find signatures and examples offline by task (`docs screen size`, `docs keyboard shortcut`, `docs read file`), symbol (`docs v.row`) or guide (`docs testing`). `docs api` is a short overview; `docs api all --json` lists the full reference. |
| `ui source ID [ID ...]` | Locate controls in source without a build or session. Returns the file, line and enclosing function, or `UnknownSource`. |
| `ui see\|tap\|type\|activate\|wait\|back\|shot` | Run a dev action, or pass a [JSON trace](../tests/notes.json) or `-` for stdin. Each invocation starts a fresh host. |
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

`build --target all --json` adds a `targets` array with `target`, `status`
(`built`, `skipped` or `failed`) and `message`. It returns **0** if at least
one built and none failed, **3** if all were skipped, **1** if any failed.
Use a specific target for a required CI artifact. `all` does not include
headless or install platform SDKs. Normal target-specific signing rules
still apply to configured builds.

The Linux `--dev` executable can run directly as an ordinary window. Use
`dev` to watch edits, or `ui see --on linux` to open an agent-controlled
session. A headless dev binary requires the agent.

## Targets and limits

- Linux builds `linux`, `headless`, `android` and unsigned `windows`. Keep
  `libwgpu_native.so` beside the Linux executable. X11 automation requires
  an isolated desktop, AT-SPI and system Python with `pyatspi`. Neither
  Wayland input automation nor headless screenshots are equivalent.
- Windows x64 builds `windows` and `headless`. The portable executable
  and installer are unsigned. To cross-build, use LLVM 19 on
  Linux, or `brew install xwin llvm lld makensis imagemagick`
  on Mac. Set `XWIN` to an absolute x64 SDK/CRT splat. Review the Microsoft
  terms in xwin before downloading. See [Windows](../hosts/windows/README.md).
- macOS and iOS require Apple Silicon with Xcode. Release builds create a
  disk image or archive. An archive is not a signed device IPA. Physical
  iPhone control and notarization are outside this preview.
- Android: JDK 17 or 21, `ANDROID_HOME` (default `~/android-sdk`) with SDK 35,
  build-tools 35.0.0 and NDK 29.0.14206865. The APK targets arm64. Use
  `--dev` for local debug signing. Release requires `ANDROID_KEYSTORE`,
  `ANDROID_KEY_ALIAS`, `ANDROID_STORE_PASSWORD` and optionally
  `ANDROID_KEY_PASSWORD`. A phone needs Vulkan.
- Use disposable data. Notes stores up to 64 KiB per note, with a separate
  index and read-only migration from the old document. See the
  [storage and shortcut guide](../examples/notes/README.md).
  Development drafts are capped at 64 KiB, never a
  substitute for a save. Linux dev data lives under `.<slug>/data/<id>`;
  the release file service uses `APP_FILES_DIR` or the working directory.
  Recordings contain plaintext. Do not build two apps for the same target
  and mode concurrently in one checkout.

## Integration gate

[Native checks](../.github/workflows/check.yml) builds on Windows, exercises the
installed command and Notes on macOS, runs the Linux gate below and replays
its headless recording on an iPhone simulator and an Android emulator via adb.

Run from the checkout with a private X server. First shell:

~~~sh
xvfb-run -n 66 -s '-screen 0 1200x830x24' dbus-run-session -- bash tests/session.sh /tmp/notes.env
~~~

Second shell:

~~~sh
source /tmp/notes.env
for t in linux headless; do tools/build "$t" && tools/build "$t" dev || exit 1; done
tests/check /tmp/shots
~~~

The gate checks release isolation, byte-identical source, runtime assertions,
agent authentication, recording and replay, docs examples and the Linux
editor/IME/save/reopen/accessibility trace. It does not certify other hosts.
Run `python3 examples/notes/storage.py headless linux` in the same session
to test 1,000 nonempty notes, legacy import and the per-note limit.

## License

[MIT](../LICENSE). Blood and other third-party work: [THIRD-PARTY-NOTICES.md](../THIRD-PARTY-NOTICES.md).
