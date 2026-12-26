# Native Notes · phase 1

One Blood app, four generated builds. Start with [ARCHITECTURE.md](ARCHITECTURE.md).
This repository is a source generator and a runnable reference, not a public SDK.
Run commands from its root. Only use disposable data: the default desktop location is
`note.txt` in the working directory; set `APP_FILES_DIR` to an existing private
directory on Linux. Installed Android builds use `getFilesDir()`.

## Reproduce on Ubuntu 24.04 x86-64

Install Blood 0.0.24 in `~/.blood/bin` from the official release. The previous release's
installer accepts `--version 0.0.24`. Use a disposable build machine with these packages:

```sh
sudo apt-get install clang-19 lld-19 libwayland-dev wayland-protocols libxcb1-dev 'libxcb-*-dev' libxkbcommon-dev libxkbcommon-x11-dev libfreetype-dev libharfbuzz-dev libfontconfig-dev mesa-vulkan-drivers xvfb xauth openbox dbus-x11 ibus ibus-hangul libibus-1.0-dev libatk-bridge2.0-dev python3-pyatspi at-spi2-core xdotool fonts-noto-cjk imagemagick unzip zip patch curl
curl -fL https://github.com/gfx-rs/wgpu-native/releases/download/v29.0.1.1/wgpu-linux-x86_64-release.zip -o /tmp/wgpu.zip
echo '95a4d90c071005a98d03eab348beaa6b07e16eb00d1dcdb9f8348f75eb97ec5a  /tmp/wgpu.zip' | sha256sum -c -
sudo unzip -o /tmp/wgpu.zip 'include/*' 'lib/*.so' -d /usr/local
sudo ldconfig
for t in linux headless; do tools/build "$t" && tools/build "$t" dev || exit 1; done
```

`tools/build` rematerializes the target source tree, including a local Blood workspace
and lock. `.<name>/<target>/<mode>/notes/Notes` is the resulting Linux binary.
Headless release runs assertions; headless dev runs the actual Notes UI over a pipe.
For X11 tests use a private session so keys cannot go to other windows. In one shell:

```sh
xvfb-run -n 66 -s '-screen 0 1024x768x24' dbus-run-session -- bash tests/session.sh /tmp/notes.env
```

In another shell:

```sh
source /tmp/notes.env
tests/check /tmp/shots
agent/ui.py record tests/notes.json --on headless --out /tmp/run.json
agent/ui.py replay /tmp/run.json --on all
```

## Android and Windows

* Android: JDK 21, `~/android-sdk/{platforms/android-35,build-tools/35.0.0,ndk/29.0.14206865}`.
  `tools/build android dev` produces `.<name>/android/dev/notes/view.apk` for arm64.
  The APK is locally debug-signed, including with the non-debuggable mode. Neither is
  suitable for distribution. Install on a fresh Android emulator supporting arm64/Vulkan:
  tap near the top of Note, type `red fox`, tap before `fox`, insert `big `, tap at the
  end and enter `\nnotes`. Save, check Saved, then use launcher → Notes → App info →
  Force stop → OK → Open. Require Ready, both lines in the text field and a new PID
  (`adb logcat -s Notes` when available). This is a manual phone trace, not an adb agent.
* Windows: use an x86_64 xwin 0.10.0 SDK/CRT splat and LLVM 19 on Linux.
  `XWIN=/absolute/path/to/splat tools/build windows` produces
  `.<name>/windows/release/notes/Notes.exe`. Run from a fresh private directory.
  The phase 1 binary has been cross-built and inspected, not executed on Windows.
