# Windows x64

## Install the CLI on Windows

Use x64 Python 3.10+ on PATH, Visual Studio 2022 or Build Tools with
Desktop development with C++ (including the Windows SDK), Git for Windows
with Git Bash and LLVM (`clang`, `lld-link`, `llvm-rc`). For Windows GUI
builds install ImageMagick 7 (`magick` on PATH); for release installers
also install NSIS 3. Use the default
installation directories for Git and Visual Studio Installer. Windows
provides `curl.exe` and `tar.exe`. You do not need WSL or a separate Blood
installation.

From the checkout in PowerShell:

```powershell
python -X utf8 hosts/windows/cli.py
$env:Path = "$HOME\.local\bin;$env:Path"
oneg doctor --package
oneg new ..\journal --template notes
cd ..\journal
oneg check
oneg test
oneg ui run --build --on headless see
oneg ui run --build --on windows see
oneg dev
```

Keep the checkout and Python installation. The installer downloads
checksum-pinned Blood 0.0.24, builds the shared command and writes
`$HOME\.local\bin\oneg.cmd`. Add that directory to your user PATH for
future sessions. The installer refuses to overwrite a different launcher.
If you move the checkout or Python, move the old `oneg.cmd` aside first.
An existing `hemo.cmd` from an earlier install is left in place and keeps
working against this checkout; delete it if you no longer want the old name.

`check` and `test` use native Windows headless executables. `dev` opens
the app once; close its window or press Ctrl+C before rebuilding. There is
no Windows live reload or headless watcher. Use `oneg ui run --build --on
headless see` for a one-off headless run. `oneg build --dev` just builds
the agent-enabled executable.
`oneg build` prints the path to the unsigned installer; the portable
executable is beside it. For the counter, omit `--template notes`.

## Portable build without installing the CLI

From the repository root on Windows x64, using Python 3.10+, Git for Windows,
Visual Studio 2022 with C++ desktop tools and the Windows SDK, LLVM and
ImageMagick 7:

```powershell
python -X utf8 hosts/windows/native.py release
```

This is the Windows Server 2025 CI path. It uses the installed x64 development
environment and downloads checksum-pinned Windows Blood and package sources.
It does not use xwin. The portable executable is in the generated
`windows/release/notes` directory under the hidden build root.
Use `--app DIR` for another app. Use `dev` instead of `release` for agent
control, or add `--installer` with NSIS 3 installed to package a release.
The hosted Windows check launches the portable release and replays UI tests
on the development build. It does not test the installer.

## Cross-build

Cross-build with Blood 0.0.24 and an xwin 0.10.0 x86_64 SDK/CRT splat.
Linux requires LLVM 19 (clang, lld, llvm-rc), ImageMagick and NSIS 3.
On Apple Silicon macOS, install the Homebrew tools and prepare the SDK
once (after reviewing the Microsoft license):

```sh
brew install xwin llvm lld makensis imagemagick
export XWIN="$HOME/.cache/xwin/splat"
xwin --accept-license --arch x86_64 splat --disable-symlinks --output "$XWIN"
```

Omit `--disable-symlinks` on case-sensitive filesystems. The build hook
locates Homebrew LLVM and LLD without changing the system compiler. Blood
0.0.24 recognizes `INCLUDE` for Windows targets; no sysroot workaround for
[blood#1668](https://github.com/anomalyco/blood/issues/1668) is needed.
On either host, from the repository root:

```sh
export XWIN=/absolute/path/to/splat
tools/build windows release
tools/build windows dev
ls -lh ."$(cat tools/name)"/windows/release/notes/*.exe
```

The release package contains a GUI executable with the static CRT and
`Notes-Setup.exe`. Set `icon` in app.json to a local PNG or use the bundled
default. The installer uses `%LOCALAPPDATA%\Programs\<app id>` and the current
user's Start menu and uninstall registry. Uninstall removes the program and
shortcut, not documents in `%LOCALAPPDATA%\<app id>`. `APP_FILES_DIR` overrides
the latter and must name an existing directory.

For the Windows smoke test, copy `check.ps1` and `Notes-Setup.exe` to an
empty folder on a disposable Windows account. Run in PowerShell:

```powershell
.\check.ps1 -Install
```

It refuses an existing installation, tests the installed program and removes
it in `finally`. Alternatively, copy only `Notes.exe` and `check.ps1`, and run
`.\check.ps1` without `-Install`. The script writes a note and captures PNGs
in that folder. It checks `file-note-1` and `file-note-index` rather than
the legacy import file `note.txt`. It targets the app HWND, not the keyboard of the foreground
user. It checks multiline input, insertion, click save, process kill/reload,
UI Automation Invoke, theme, selection replacement and resize.

For dev control, copy the generated dev executable to the same relative path
in a Windows checkout. Run with Python 3.10+ on Windows:

```powershell
python agent/ui.py ui tests/notes.json --on windows
python agent/ui.py ui shot --on windows --out notes.png
```

The adapter authenticates on inherited pipes, gets semantics from the live
scene and sends window messages only to the app. A Python helper calls native
UI Automation Invoke; PowerShell handles PrintWindow screenshots. Only dev links `dev.c`. There is no
network listener. The native editor accepts up to 131072 UTF-16 units including
CRLF; the runtime's separate 65536-byte durable document cap still applies.

Known limits: unsigned x64 only; no Windows live-restart path.
Tested on an existing Windows 11 system, not a pristine VM or Windows 10.
Only a US keyboard was available. Non-English IME, Narrator and transitions
between monitors with different DPI are unverified. Clipboard read/write
passed on an unlocked desktop but returned access denied while Windows
was locked. UIA supports invoking
buttons; upstream semantic ValuePattern is read-only. Use native editing to
change text. The app follows Windows app theme; the system scrollbar may
remain light. The composition host workaround is pinned in
`patches/SHA256SUMS`; remove with upstream multiline support (blood#2249).

`patches/windows-atlas.patch` keeps the 2048 × 2048 grayscale GPU texture and
triple buffering. The CPU copies of the grayscale and ClearType glyph
atlases start at 128 rows and grow with the glyphs. D3D12 upload buffers
grow to fit the dirty rows only, after the previous upload fence completes.
`patches/windows-cleartype.patch` starts the companion GPU texture at 128 rows
and doubles as needed. Growth waits for the last frame, not just the last upload,
before replacing the descriptor. The GPU copies the previous texture before
applying dirty rows; the old texture lives through that upload fence.
`patches/windows-gray.patch` applies the same rule to the R8 texture, keeping
a row for the glyph gutter. Text and icon draws rescale vertical UVs for the
texture actually sampled, including on shader replay. Retire these patches
when Blood grows the atlases.

`patches/windows-demand.patch` allocates each frame's D3D12 upload slot on
first use and grows its sections only after that slot's fence completes.
Triangle scratch and shared triangle, vibrancy and image pipelines are created
on first use. Stroke stays eager to avoid a first-draw stall on WARP.
Retire this patch when Blood handles these resources lazily.

`patches/windows-frame.patch` starts Blood's frame vectors empty; its existing
encoder grows them before drawing. The live-resize box is allocated on the
first eligible poll, avoiding a process-wide 4 MiB table in windows that never
use it.
