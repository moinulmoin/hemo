# Windows x64

Cross-build on Linux with Blood 0.0.24, LLVM 19 (clang, lld, llvm-rc),
ImageMagick `convert`, NSIS 3 and an xwin 0.10.0 x86_64 SDK/CRT splat.
From the repository root:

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
scene, sends window messages only to the app, and uses Windows PowerShell
for UI Automation Invoke and PrintWindow. Only dev links `dev.c`. There is no
network listener. The native editor accepts up to 131072 UTF-16 units including
CRLF; the runtime's separate 65536-byte durable document cap still applies.

Known limits: unsigned x64 only; no Windows-native build or live-restart path.
Tested on an existing Windows 11 system, not a pristine VM or Windows 10.
Only a US keyboard was available. Non-English IME, Narrator and transitions
between monitors with different DPI are unverified. The device probe's
clipboard read/write returned access denied while Windows was locked;
the unlocked case needs retesting. UIA supports invoking
buttons; upstream semantic ValuePattern is read-only. Use native editing to
change text. The app follows Windows app theme; the system scrollbar may
remain light. The composition host workaround is pinned in
`patches/SHA256SUMS`; remove with upstream multiline support (blood#2249).
