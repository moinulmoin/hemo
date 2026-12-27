# Messages benchmark runner

`bench/messages/run.py` is the single-command runner for the shared Messages app
(see [`SPEC.md`](SPEC.md)). It launches each release build in a fresh process,
rotates the app order per round, drives the UI through the real input path, and
records the seven metrics plus per-process memory breakdowns and build sizes.
`bench/messages/behaviour.py` is the shared behaviour test: one black-box script
that drives every app through the same clicks, typing, wheel and resize steps and
checks the seven required features on screenshots only.

The dataset is generated from Hemo's reference app, so all four apps show the
same chats, lines, timestamps and authors:

```sh
python3 bench/messages/gen_dataset.py   # examples/messages/data.blood -> dataset.json
python3 bench/messages/gen_assets.py    # dataset.json -> web/dataset.js + flutter/lib/dataset.dart
```

`dataset.json` is checked in; `gen_assets.py` regenerates the two assets the
Electron/Tauri web UI and the Flutter app embed, and the CI workflow runs it
before building so a stale asset fails the build.

The four apps are:

| App | Release executable (paths from repo root) | Build command |
|---|---|---|
| Hemo | Linux `.hemo/linux/release/messages/Messages`<br>macOS `.hemo/macos/release/messages/Messages.app/Contents/MacOS/Messages`<br>Windows `.hemo/windows/release/messages/Messages.exe` | `bash tools/build <linux\|macos\|windows> release examples/messages` |
| Electron | Linux `bench/messages/electron/dist/Messages-linux-x64/Messages`<br>macOS `bench/messages/electron/dist/Messages-darwin-arm64/Messages.app/Contents/MacOS/Messages` (also accepts `Messages-darwin-x64`)<br>Windows `bench/messages/electron/dist/Messages-win32-x64/Messages.exe` | `cd bench/messages/electron && npm ci && npm run build` |
| Tauri | Linux/macOS/Windows `bench/messages/tauri/target/release/messages` (`.exe` on Windows) | `cd bench/messages/tauri && cargo build --release --locked` |
| Flutter | Linux `bench/messages/flutter/generated/build/linux/x64/release/bundle/messages`<br>macOS `bench/messages/flutter/generated/build/macos/Build/Products/Release/messages.app/Contents/MacOS/messages`<br>Windows `bench/messages/flutter/generated/build/windows/x64/runner/Release/messages.exe` | `cd bench/messages/flutter && python3 prepare.py && cd generated && flutter build <linux\|macos\|windows> --release` |

For `.app` bundles the runner spawns the inner binary directly (not `open`), so
the root PID and its descendants can be tracked and terminated. Tauri, Flutter
and Electron helper processes are included by summing the whole process tree.

## Prerequisites

The runner needs **Python 3.11+** and **psutil**:

```sh
python3 -m pip install psutil mss
```

`mss` is strongly recommended for fast screenshots. If it is unavailable the
runner falls back to ImageMagick `import` on Linux, `screencapture -t bmp` on
macOS, and GDI `BitBlt` on Windows, which is slower and may make scroll FPS
approximate. No other Python packages are required (no Pillow, no pynput, no
cliclick).

### Linux

```sh
sudo apt-get install -y xdotool xvfb openbox dbus-x11 imagemagick \
  mesa-vulkan-drivers vulkan-tools mesa-utils fonts-dejavu-core fonts-noto-cjk
python3 -m pip install psutil mss
```

- `xdotool` (XTEST clicks/typing) and X11 `libX11`/`libXtst` (true client origin
  and 60 Hz wheel events) are used. `xwininfo` (x11-utils) is an optional
  fallback for window geometry.
- For headless runs: `xvfb-run`, `openbox`, `dbus-run-session`.
- Fonts: `fonts-dejavu-core` so the dataset's Latin, Greek, Cyrillic and
  symbol strings render (CJK and right-to-left text are not in the dataset yet).
- Mesa lavapipe/llvmpipe (`mesa-vulkan-drivers`) is enough for Hemo/Tauri;
  Electron/Flutter may use GL/EGL via Mesa too. The runner detects software
  renderers and marks `software_gpu: true` with a warning in the Markdown.
- Building Hemo additionally needs the packages from the root README
  (`clang-19`, `lld-19`, `patchelf`, `libcurl4-openssl-dev`, `libwayland-dev`,
  `wayland-protocols`, `libxkbcommon-dev`, `libfreetype-dev`, `libharfbuzz-dev`,
  `libfontconfig-dev`, `libibus-1.0-dev`, `libatk-bridge2.0-dev`, etc.) and
  `bash install` once to fetch the pinned Blood 0.0.24 toolchain and wgpu
  native library. Building Electron needs Node 24; Tauri needs a stable Rust
  toolchain plus the standard Tauri Linux prerequisites (GTK 3, WebKitGTK 4.1,
  `libsoup-3.0`, `librsvg2-dev`, `patchelf`); Flutter needs Flutter 3.50.4 and
  its Linux desktop dependencies (`clang`, `cmake`, `ninja-build`, `pkg-config`,
  `libgtk-3-dev`).

### macOS

```sh
python3 -m pip install psutil mss pyobjc-framework-Quartz
```

- `pyobjc-framework-Quartz` is optional but recommended: it makes window
  detection fast (`CGWindowListCopyWindowInfo`, 5 ms polling). Without it the
  runner falls back to `osascript` System Events (slower polling) and then a
  documented process heuristic.
- Grant **Accessibility** and **Screen Recording** permissions to the terminal
  application running the benchmark (System Settings → Privacy & Security).
  Accessibility is required for Quartz `CGEvent` clicks/keys and System Events
  window bounds; Screen Recording is required for `mss`/`screencapture`.
- `cliclick` is **not** needed: clicks, wheel scroll (`CGEventCreateScrollWheelEvent2`
  in pixel units, -200 per step), and keyboard input (US keycodes + Unicode
  key events) use Quartz `CGEvent` via ctypes.
- Building: Xcode Command Line Tools (and Xcode for Flutter), Node 24 for
  Electron, a stable Rust toolchain for Tauri, CocoaPods for Flutter macOS, and
  `bash install` + `bash tools/build macos release examples/messages` for Hemo.

### Windows

```powershell
py -3 -m pip install psutil mss
```

- No extra tools are required beyond Python (and `psutil`; `mss` optional).
  Clicks use `SetCursorPos` + `mouse_event`; the wheel uses
  `MOUSEEVENTF_WHEEL` with delta `-200` per step; text and Enter use `SendInput`
  (Unicode key events). Window detection uses `EnumWindows`, and placement uses
  `SetWindowPos` iterated against `GetClientRect`/`ClientToScreen` so the client
  origin is `(0, 0)` and the client size is `900x600` (`820x580` on macOS).
- Run from an interactive desktop session (not a Windows service/session 0) so
  screenshots and input injection work. For GDI screenshot fallback, no
  packages are needed.
- Building Hemo on Windows needs Git Bash (`bash`) for `tools/build`; Electron
  needs Node 24; Tauri needs Rust + MSVC build tools/WebView2; Flutter needs
  Flutter 3.50.4 + Visual Studio C++ desktop workload.

## Running a comparison

The runner never launches a window manager or Xvfb itself. On Linux headless:

```sh
xvfb-run -a -s '-screen 0 1280x800x24' dbus-run-session -- bash -c '
  openbox >/dev/null 2>&1 &
  sleep 0.6
  python3 bench/messages/run.py \
    --platform linux \
    --apps hemo,electron,tauri,flutter \
    --rounds 5 \
    --idle-seconds 5 \
    --out results-linux.json \
    --markdown report-linux.md \
    --machine "bench-linux"
'
```

On macOS or Windows with a real desktop session:

```sh
python3 bench/messages/run.py --platform macos --rounds 5 \
  --out results-macos.json --markdown report-macos.md --machine "bench-macos"
```

### Shared behaviour test

`behaviour.py` builds nothing by default; pass `--build` to build each app first
(one command), or point `--apps-dir` at an extracted prebuilt artifact:

```sh
xvfb-run -a -s '-screen 0 1280x800x24' dbus-run-session -- bash -c '
  openbox >/dev/null 2>&1 & sleep 0.8
  python3 bench/messages/behaviour.py --platform linux --build \
    --apps hemo,electron,tauri,flutter \
    --out behaviour-linux.json --markdown behaviour-linux.md --shots behaviour-shots/linux
'

python3 bench/messages/behaviour.py --platform macos --build \
  --apps hemo,electron,tauri,flutter \
  --out behaviour-macos.json --markdown behaviour-macos.md --shots behaviour-shots/macos
```

Every app is launched fresh and checked identically (exit code 1 if any check
fails; a host that cannot resize a window reports those checks as skipped):

| Check | What it verifies |
|---|---|
| `launch` | window found, first frame painted, client size equals the platform default |
| `palette`, `unread_badge` | rail/surface/selected/header/accent colours and the unread badge |
| `thread_bubbles` | outgoing and incoming bubble colours and the thread background |
| `open_10k_chat` | tapping Engineering opens the 10k chat and changes header and subtitle |
| `newest_bubble_above_composer` | the newest row is unclipped and its bubble sits within 10 px of the composer |
| `top_button`, `wheel_scroll`, `latest_button` | Top jumps to the first message, wheel scrolls, Latest returns to the bottom |
| `send_message` | typing + Enter appends a bubble, updates preview and count, clears the input |
| `drafts_per_chat` | each chat keeps its own draft; switching swaps the composer text |
| `search_title`, `search_no_hash_shortcut`, `search_empty_state`, `search_clear_restores` | case-insensitive filter, no `#N` shortcut, "No matching chats", clearing restores 12 rows |
| `narrow_layout` | 420×620 shows the thread with `‹ Chats`; back shows the list; tapping a row returns to the thread |
| `resize_anchor`, `resize_tail_pin` | a height change keeps the top row anchored, or keeps the newest bubble pinned at the tail |

Screenshots for every check are written under `--shots` and uploaded by
`.github/workflows/messages-rivals.yml`. A host that refuses to resize another
app's window (a hosted macOS runner without Accessibility permission, where
System Events answers "not allowed assistive access") reports the narrow-layout
and resize checks as skipped with that reason; Linux (Xvfb + openbox) runs all
18 checks on all four apps, and the hosted macOS run passes the other 15 on all
four.

CLI options:

| Option | Meaning |
|---|---|
| `--platform {linux,macos,windows}` | Required. Refuses other values. |
| `--apps a,b,...` | Any subset of `hemo,electron,tauri,flutter`; default all four. Unknown names are refused. |
| `--rounds N` | Default 5. One fresh process per app per round. |
| `--out FILE` | Required results JSON. |
| `--markdown FILE` | Optional Markdown table + caveats line. |
| `--machine NAME` | Label recorded in metadata and reports (default hostname). |
| `--seed N` | Default 1. Seeded base permutation, rotated each round (Latin-square style). |
| `--build` | Run each app's documented build command before measuring. |
| `--prebuilt` | Require existing release executables; fail with the missing path and build command. Without `--build`, this check always runs. |
| `--apps-dir DIR` | Base directory for app paths (default repo root). Use with an extracted prebuilt artifact. |
| `--idle-seconds S` | Idle CPU window after a 3 s settle (default 5 s). |
| `--skip-scroll` | Skip the fast-scroll FPS/blank measurement (`scroll_fps` and `scroll_blank_pct` become `null`). |
| `--debug-dir DIR` | Save debug screenshots (launch, placed, 10k, before/after send) and app logs. |

The runner exits non-zero only if **no** app produced any successful run.
Per-app failures are recorded in `rows[].errors` (and `status: "failed"` or
`"partial"`) and the remaining apps continue. `--prebuilt`/CLI errors exit 2.

### Output JSON

Top-level keys: `runner_version`, `metadata`, `rows`, `summary`.

- `metadata` records timestamp, platform/OS/kernel/arch, CPU model, RAM,
  GPU renderer + source + `software_gpu`, virtualization, Python/psutil/mss
  versions, commit SHA + dirty flag, machine label, rounds, seed, idle window,
  the window-detection/placement/input/wheel/memory/size/screenshot methods
  actually used, and per-app build commands, executable paths and sizes.
- `rows` has one entry per round per app:
  `round`, `app`, `order_index`, `launch_to_first_frame_ms`,
  `launch_memory_mb`, `launch_memory_breakdown`, `open_10k_chat_ms`,
  `open_10k_verified`, `peak_memory_mb`, `peak_memory_at_ms`,
  `process_count_at_peak`, `idle_cpu_pct`, `scroll_fps`, `scroll_blank_pct`,
  `scroll_fps_approximate`, `scroll_capture_hz`, `scroll_send_hz`,
  `download_size_mb`, `download_bytes`, `unpacked_bytes`, `unpacked_mb`,
  `status`, `notes`, `errors` (and extra scroll/screenshot fields).
- `summary.apps[app].metrics[metric]` has `median`, `min`, `max`, `n` over
  successful runs with a non-null value; `successful_runs`/`failed_runs` count
  runs per app. Missing values are always `null` plus a reason in `errors` —
  the runner never synthesises numbers.

All MB values use **MB = 1,000,000 bytes** (decimal), including memory, download
size and unpacked size.

## What each metric measures and known limits

All memory and CPU metrics sum the entire app process tree: the root process,
`psutil.children(recursive=True)`, and (Unix) any process in the app's fresh
session/process group. On macOS, processes whose executable or command line
contains the `.app` bundle path are also included. Processes are terminated as a
tree between runs (`SIGTERM` → process group `SIGKILL` on Unix; `taskkill /T /F`
on Windows), so processes are never reused.

### 1. `launch_to_first_frame_ms`

`t0 = time.perf_counter()` immediately before `Popen`. The runner polls for a
top-level window (`xdotool search --pid` / `--name '^Messages$'` filtered by
`_NET_WM_PID` on Linux; Quartz `CGWindowListCopyWindowInfo`, then System Events
`osascript`, on macOS; `EnumWindows` on Windows), then requires **all** of:

- the window-region screenshot differs from a pre-launch full-screen baseline
  (mean abs RGB diff > 0.5 on a subsampled grid);
- the window region is non-blank (channel range > 6);
- the sidebar top-left crop `(8, 8, 284, 172)` is not uniform (channel range > 12).

Limits: polling adds ~5–10 ms quantization on Linux (each poll spawns
`xdotool`); macOS with `osascript` fallback polls at ~60 ms and is slower;
first-frame timing happens at the app's default launch size before the runner
moves/resizes to the platform content size (`900×600` on Linux and Windows,
`820×580` on macOS). The detection method actually used is recorded in
`metadata.first_frame_detection`.

### 2. `launch_memory_mb`

After the first frame, the runner moves the window to `(0, 0)` and resizes the
**client** area to the platform content size, then waits until 3 s after first frame and measures
the process tree before opening the 10k chat.

- **Linux**: `Pss:` from `/proc/<pid>/smaps_rollup` (fallback psutil `pss`).
- **macOS**: `footprint -p <pid>` parsing `phys_footprint`/`Footprint` bytes
  (fallback psutil `uss`).
- **Windows**: psutil `memory_full_info().uss` (private working set).

Per-process breakdowns and the method per process are stored in
`launch_memory_breakdown`. Limits: on macOS, WKWebView XPC helper processes
launched by `launchd` may not be descendants, share the process group, or carry
the app bundle path in their command line; for Tauri (a plain binary with no
`.app` bundle) those helpers may be undercounted. Hemo/Electron/Flutter `.app`
helpers are matched by bundle path where possible. Linux/Windows values include
all descendant helper processes.

### 3. `open_10k_chat_ms`

The pointer is moved to the Engineering row — content-relative `(150, 193)` on
Linux/Windows, `(150, 209)` on macOS — offset by the **measured** client origin.
The click is sent through the real input path (`xdotool` XTEST, Quartz
`CGEvent`, `mouse_event`). The timer starts immediately before the click; the
runner polls the thread crop `(316, 80, 748, 560)` every ~5 ms until its mean
abs RGB diff from the pre-click crop exceeds 2.0. It then verifies that the
header subtitle crop changed (diff > 0.3 within 0.6 s) and the thread crop is
non-blank, and saves the 10k screenshot when `--debug-dir` is set. If
verification fails, `open_10k_chat_ms` is `null` with an error.

Limits: ~5–10 ms polling quantization; the screenshot-based check measures the
first visually changed frame, not the exact compositor timestamp. The Linux
`xdotool` click process spawn adds a few ms to the measured wall time.

### 4. `peak_memory_mb`

A background sampler sums the process-tree footprint every 100 ms from just
after `Popen` through opening the 10k chat, the 2 s fast scroll, clicking
Latest, sending `bench ping`, and a 1 s settle. The maximum, the time since
`t0` (`peak_memory_at_ms`), the process count at the peak
(`process_count_at_peak`), the achieved sampling interval and sample count are
recorded. Limits: sampling overhead is small on Linux/Windows; on macOS
`footprint -p` is spawned per process per tick and may not sustain 100 ms for
large Electron/WebKit trees — the achieved interval is recorded and noted when
it exceeds 150 ms. A process that exits between samples may be missed.

### 5. `idle_cpu_pct`

After the send + 1 s settle (and the peak sampler stops), the app is left
untouched for 3 s, then process-tree CPU time (`user + system` for every live
process) is sampled at the start and end of `--idle-seconds` (default 5 s):
`(delta_cpu_seconds / wall_seconds) * 100`, where 100% is one full core.
Limits: short-lived child processes that exit inside the window may lose their
CPU delta; OS tick resolution (10 ms Linux, ~15 ms Windows) makes near-zero
values quantized; a helper process spawned during the window contributes its
cumulative CPU at the end.

### 6. `scroll_fps` and `scroll_blank_pct`

The runner clicks **Top** (`(793, 32)` on Linux/Windows, `(713, 32)` on macOS)
to return to the start of the 10k chat
(open-10k opens at the bottom, where wheel-down would not move), moves the
pointer to the thread centre, and sends 120 wheel-down steps over 2 s at ~60 Hz
from a dedicated sender thread while capturing the thread crop at ~60 Hz on a
deadline schedule.

- **Linux**: `XTestFakeButtonEvent` button 5 press/release (fallback `xdotool
  click 5`). Each step is one X11 wheel notch; toolkits translate that to their
  own pixel delta, so it is **not** necessarily exactly 200 px. The Hemo Linux
  host maps one notch to its wheel step; this is a known cross-platform caveat.
- **macOS**: `CGEventCreateScrollWheelEvent2` in pixel units, `-200` per step.
- **Windows**: `mouse_event(MOUSEEVENTF_WHEEL, ..., -200, ...)` per step.

`scroll_fps` = consecutive captured frames whose mean abs RGB diff exceeds 1.0,
divided by elapsed capture seconds. `scroll_blank_pct` = percentage of captured
frames whose thread crop is a single uniform colour matching `#111318`
(channel range ≤ 3, mean within 12 per channel). The achieved capture rate and
wheel send rate are recorded (`scroll_capture_hz`, `scroll_send_hz`); if the
capture loop is below 55 Hz (or fewer than 100 frames are captured),
`scroll_fps_approximate` is `true`, the Markdown value gets a `*`, and a note is
added. Limits: software compositors (llvmpipe/Xvfb, virtual GPUs) cap or distort
frame rate — treat FPS as a lower bound on such machines; capture and send
scheduling are best-effort Python threads.

### 7. `download_size_mb` and `unpacked_bytes`

Sizes are measured once per app after build:

- **Hemo**: the release output directory `.hemo/<target>/release/messages`.
- **Electron**: `bench/messages/electron/dist/Messages-<platform>-<arch>` (nothing excluded).
- **Tauri**: the single release binary.
- **Flutter**: the release bundle directory (`bundle`, `Release`, or `messages.app` on macOS).

`download_size_mb` is the compressed payload: `tar -C <parent> -cJf` (xz
preset 6) on Linux, `ditto -c -k --sequesterRsrc [--keepParent]` (ZIP) on
macOS, `zip -r` on Windows (Python zipfile deflate fallback if the CLI is
missing). `unpacked_bytes` sums regular file sizes (symlinks skipped); both
bytes and MB (`1e6` bytes) are stored in the JSON and per-app metadata. OS
provided runtimes (WebView2, WKWebView, WebKitGTK, system libraries) are not
included because only the app folder/binary is archived. Build leftovers
inside those folders (e.g. Hemo's generated sources in the release directory)
are included by design.

## Copying prebuilt apps from CI and running with `--prebuilt`

The `.github/workflows/messages-rivals.yml` workflow builds all four apps and
uploads a tarball per platform (`messages-<platform>-prebuilt`) containing the
built app paths **relative to the repository root**:

```
.hemo/<platform>/release/messages/...                    # hemo
bench/messages/electron/dist/...                         # electron
bench/messages/tauri/target/release/messages[.exe]       # tauri
bench/messages/flutter/generated/build/...               # flutter
```

On another machine with the **same OS and CPU architecture**:

```sh
mkdir -p ~/messages-prebuilt
tar -xf messages-linux-prebuilt.tar -C ~/messages-prebuilt
python3 bench/messages/run.py \
  --platform linux \
  --apps hemo,electron,tauri,flutter \
  --prebuilt \
  --apps-dir ~/messages-prebuilt \
  --rounds 5 \
  --out results.json --markdown report.md
```

`--apps-dir` is prepended to the documented relative paths, so an artifact
extracted with its repo-relative layout works directly. `--prebuilt` checks
every requested executable up front and exits 2 with the missing path and its
build command if anything is absent. Executable bits must survive the copy
(tar preserves them). The target machine still needs the platform runtime
dependencies (Mesa/Vulkan and fonts on Linux, etc.); the runner's Python
dependencies (`psutil`, ideally `mss`) are still required. Build the artifact
for the matching platform/arch (e.g. do not copy a `Messages-darwin-arm64`
Electron build to an Intel Mac).

## Linux Xvfb example used for local verification

```sh
bash tools/build linux release examples/messages
xvfb-run -a -s '-screen 0 1280x800x24' dbus-run-session -- bash -c '
  openbox >/dev/null 2>&1 & sleep 0.6
  python3 bench/messages/run.py --platform linux --apps hemo --rounds 1 \
    --idle-seconds 3 --out /tmp/r.json --markdown /tmp/r.md \
    --debug-dir /tmp/messages-debug
'
```

With `--debug-dir`, inspect `r1_hemo_10k.png` (Engineering, 10000 messages) and
`r1_hemo_after_send.png` (10001 messages, sidebar preview `bench ping`) to
confirm the real clicks and typing landed.
