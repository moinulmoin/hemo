# Messages benchmark runner

`bench/messages/run.py` is the single-command runner for the shared Messages app
(see [`SPEC.md`](SPEC.md)). It launches each release build in a fresh process,
rotates the app order per round, drives the UI through the real input path, and
records the seven metrics plus per-process memory breakdowns and build sizes.
`bench/messages/behaviour.py` is the shared behaviour test: one black-box script
that drives every app through the same clicks, typing, wheel and resize steps and
checks the seven required features on screenshots only.

The dataset is generated from ONeg's reference app, so all four apps show the
same chats, lines, timestamps and authors:

```sh
python3 bench/messages/gen_dataset.py   # examples/messages/data.blood -> dataset.json
python3 bench/messages/gen_assets.py    # dataset.json -> web/dataset.js + flutter/lib/dataset.dart
```

`dataset.json` is checked in; `gen_assets.py` regenerates the two assets the
Electron/Tauri web UI and the Flutter app embed. The CI workflow runs it before
building to regenerate those assets; it does not diff them against the
checked-in copies.

The four apps are:

| App | Release executable (paths from repo root) | Build command |
|---|---|---|
| ONeg | Linux `.oneg/linux/release/messages/Messages`<br>macOS `.oneg/macos/release/messages/Messages.app/Contents/MacOS/Messages`<br>Windows `.oneg/windows/release/messages/Messages.exe` | `bash tools/build <linux\|macos\|windows> release examples/messages` |
| Electron | Linux `bench/messages/electron/dist/Messages-linux-x64/Messages`<br>macOS `bench/messages/electron/dist/Messages-darwin-arm64/Messages.app/Contents/MacOS/Messages` (also accepts `Messages-darwin-x64`)<br>Windows `bench/messages/electron/dist/Messages-win32-x64/Messages.exe` | `cd bench/messages/electron && npm ci && npm run build` |
| Tauri | Linux/Windows `bench/messages/tauri/target/release/messages` (`.exe` on Windows)<br>macOS `bench/messages/tauri/target/release/bundle/macos/Messages.app/Contents/MacOS/messages` | Linux/Windows `cd bench/messages/tauri && cargo build --release --locked`<br>macOS `cd bench/messages/tauri && npx --yes @tauri-apps/cli@2.13.1 build --bundles app --ci --no-sign` |
| Flutter | Linux `bench/messages/flutter/generated/build/linux/x64/release/bundle/messages`<br>macOS `bench/messages/flutter/generated/build/macos/Build/Products/Release/messages.app/Contents/MacOS/messages`<br>Windows `bench/messages/flutter/generated/build/windows/x64/runner/Release/messages.exe` | `cd bench/messages/flutter && python3 prepare.py && cd generated && flutter build <linux\|macos\|windows> --release` (macOS: `FLUTTER_MACOS_ARM64_ONLY=true`) |

Tauri is built as a production bundle: `bench/messages/tauri/Cargo.toml` enables the
`custom-protocol` feature by default (as `tauri build` does) and sets
`opt-level = "z"`, matching ONeg's `--opt z` release build. On macOS it is
packaged as a real `Messages.app` through Tauri's own bundler (`tauri build
--bundles app --ci --no-sign`, with the generated `.icns`/`.ico` icons in
`tauri/icons/`), and that app bundle is what the runner launches and measures
for launch, memory and size. On Linux/Windows it is built with
`cargo build --release --locked`.
Flutter uses `SuperListView.builder(reverse: true)` from `super_sliver_list`
— an indexed variable-height sliver list with a `ListController` for exact Top
jumps and native platform scrolling — and rows are laid out and measured by
Flutter with the platform text scaler; on macOS `prepare.py` gives its window
a transparent hidden title bar with full-size content view so it draws under
the traffic lights like the other three apps. On Apple Silicon all four macOS
apps are arm64-only: Flutter release builds are forced with
`FLUTTER_MACOS_ARM64_ONLY=true` so its size is not inflated by a universal
binary. On macOS add `--split-debug-info=build/symbols` to the Flutter
release build so the Dart symbols are archived outside the measured `.app`.

For `.app` bundles the runner spawns the inner binary directly (not `open`), so
the root PID and its descendants can be tracked and terminated. Tauri, Flutter
and Electron helper processes are included by summing the whole process tree;
on macOS that includes WKWebView XPC helpers (WebContent, Networking, GPU)
matched to the app by responsible pid and creation time, so Tauri's web view is
counted and another app's helpers are not.

Every app scrolls the way its framework normally does (native wheel/trackpad
scrolling; no app-side wheel handlers or disabled scroll physics). ONeg's
Linux X11 host maps one notch to 24 pt while the web/Flutter apps map a notch
differently, so the runner calibrates pixels per wheel event per app and
scales wheel events per 60 Hz step to make every app travel 200 pt per step
(see the scroll metric below).

Download size for ONeg on macOS is the `Messages.app` bundle. The release
folder also contains `Messages.dmg` and generated sources, which are not part
of the installed app and are not counted. On Linux the ONeg release output
folder is measured as built (it includes the generated sources, about 22 KB
compressed).

## Prerequisites

The runner needs **Python 3.11+** and **psutil**:

```sh
python3 -m pip install psutil mss
```

`mss` is required on macOS: it captures at nominal resolution (1x logical
points), so row profiles and wheel calibration stay in points, and the runner
exits with an error instead of falling back to `screencapture`. On Linux and
Windows `mss` is strongly recommended; if it is unavailable the runner falls
back to ImageMagick `import` on Linux and GDI `BitBlt` on Windows, which is
slower and may make scroll FPS approximate. No other Python packages are
required (no Pillow, no pynput, no cliclick).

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
- Mesa lavapipe/llvmpipe (`mesa-vulkan-drivers`) is enough for ONeg/Tauri;
  Electron/Flutter may use GL/EGL via Mesa too. The runner detects software
  renderers and marks `software_gpu: true` with a warning in the Markdown.
- Building ONeg additionally needs the packages from the [Linux setup guide](../../docs/setup.md#start-on-linux-x86-64)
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
  window bounds; Screen Recording is required for `mss` (the required macOS screenshot backend).
- `cliclick` is **not** needed: clicks, wheel scroll (`CGEventCreateScrollWheelEvent2`
  in pixel units, -200 per step), and keyboard input (US keycodes + Unicode
  key events) use Quartz `CGEvent` via ctypes.
- Building: Xcode Command Line Tools (and Xcode for Flutter), Node 24 for
  Electron, a stable Rust toolchain for Tauri, CocoaPods for Flutter macOS, and
  `bash install` + `bash tools/build macos release examples/messages` for ONeg.

#### Background macOS no-input mode through cua-driver

On a Mac someone is using, the default Quartz path would move the real pointer
and could take keyboard focus. Pass `--input-backend cua-driver` (or `--no-input`
with `native` for validation) to measure only what needs no input: launch to
first painted frame, launch memory after launch settles, idle CPU, download size
and unpacked size. No clicks, typing or scrolling are sent; chat-open, peak
memory and scroll are omitted from the report rather than printed empty.

```sh
curl -fsSL https://cua.ai/driver/install.sh | bash   # once, then grant Accessibility + Screen Recording to CuaDriver.app
python3 bench/messages/run.py --platform macos --input-backend cua-driver   --apps oneg,electron,tauri,flutter --rounds 8   --out results-macos.json --markdown report-macos.md --machine "bench-macos"
```

- `--input-backend cua-driver` implies `--no-input`: it launches each `.app` with
  `launch_app` (no foreground activation), moves its window with
  `set_window_frame` onto a session-owned `agent_display` virtual display so it
  stays uncovered, and sends no input. All four apps draw under the title bar;
  the full frame is 820×580. The runner never moves the user's pointer
  or takes focus/clipboard; it ends only its own cua-driver session when done.
  If an app bundle is already running, the round fails before launch instead of
  attaching to or closing that instance.
- Launch to first frame starts at the app process's own OS start time
  (`psutil.Process.create_time`), so the `launch_app` handshake is not counted;
  the handshake and placement durations are recorded separately
  (`launch_handshake_ms`, `launch_place_ms`, `launch_driver_delay_ms`,
  `launch_start_method`, `process_start_wall`,
  `launch_process_start_offset_ms`). First-frame polling starts only after
  `launch_app` returns and `set_window_frame` places the window, so an app that
  paints during the handshake (for example ONeg or Flutter on hosted macOS 15)
  includes that unobservable interval in its launch time; the native path polls
  immediately after `Popen`. cua-driver 0.86.0 `launch_app` has no
  display/position option, so each window appears on the main display briefly
  before `set_window_frame` moves it to `agent_display`.
- Launch memory sums the whole process tree (including WebKit XPC helpers such
  as `com.apple.WebKit.GPU`) after a 3 s settle. Idle CPU samples the same
  process tree after a further 7 s settle (at least 10 s after paint, past
  macOS launch tracking) with no input sent; nothing is focused
  by the runner. The optional accessibility-tree focus check runs only after the
  idle sample when Accessibility permission is granted; without permission it is
  skipped and recorded in `idle_focus_check`. Both are sampled before any AX
  read.
- The runner checks cua-driver `list_windows` `is_on_screen` /
  `on_current_space` / virtual-display bounds at placement and after idle;
  metrics affected by throttled or missing window state are marked `‡` and
  excluded.
- `--no-input` is macOS-only and also works with `--input-backend native` for
  validation against the native launch path; native no-input leaves the window
  at its default position without activating it.
- No-input mode still needs the driver's Accessibility and Screen Recording
  grants: the default daemon proxy uses `CuaDriver.app`'s grants and
  `--cua-driver-direct` uses the calling host's. The mode sends no input, but
  the driver refuses every tool call with `permissions_pending` until the grant
  exists.
- `--cua-driver-bin PATH` and `--cua-driver-socket PATH` override the binary or
  daemon socket. By default the runner proxies through the installed
  `CuaDriver.app` daemon, which uses its own Accessibility and Screen Recording
  grants. `--cua-driver-direct` runs `mcp --direct` in-process instead and
  attributes TCC to the calling host; use it where the host already holds those
  grants (such as GitHub's hosted macOS runner), where the auto-launched daemon
  refuses with `permissions_pending`. cua-driver is macOS-only here.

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
- Building ONeg on Windows needs Git Bash (`bash`) for `tools/build`; Electron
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
    --apps oneg,electron,tauri,flutter \
    --rounds 8 \
    --idle-seconds 5 \
    --out results-linux.json \
    --markdown report-linux.md \
    --machine "bench-linux"
'
```

On macOS or Windows with a real desktop session:

```sh
python3 bench/messages/run.py --platform macos --rounds 8 \
  --out results-macos.json --markdown report-macos.md --machine "bench-macos"
```

Defaults: 8 rounds, 1 warm-up launch per app, 1 retry per failed round. Rounds
below 4 are allowed for smoke tests and are labelled `SMOKE TEST (not for
publication)` in JSON and Markdown; do not publish them. On a virtualised or
software-rendered host (for example a CI VM with llvmpipe) the report omits
scroll FPS and blank % and says why; run on real hardware for those two
numbers. On a Linux software-GPU host the report also marks launch memory, peak
memory and idle CPU as not publishable (WebKitGTK's DMABuf renderer without a
GPU distorts Tauri's memory and idle CPU).

### Shared behaviour test

`behaviour.py` builds nothing by default; pass `--build` to build each app first
(one command), or point `--apps-dir` at an extracted prebuilt artifact:

```sh
xvfb-run -a -s '-screen 0 1280x800x24' dbus-run-session -- bash -c '
  openbox >/dev/null 2>&1 & sleep 0.8
  python3 bench/messages/behaviour.py --platform linux --build \
    --apps oneg,electron,tauri,flutter \
    --out behaviour-linux.json --markdown behaviour-linux.md --shots behaviour-shots/linux
'

python3 bench/messages/behaviour.py --platform macos --build \
  --apps oneg,electron,tauri,flutter \
  --out behaviour-macos.json --markdown behaviour-macos.md --shots behaviour-shots/macos
```

Every app is launched fresh and checked identically (exit code 1 if any check
fails; a host that cannot resize a window reports those checks as skipped):

| Check | What it verifies |
|---|---|
| `launch` | window found, first frame painted, client size equals the platform default |
| `palette`, `unread_badge` | rail/surface/selected/header/accent colours and the unread badge |
| `thread_bubbles` | outgoing and incoming bubble colours and the thread background |
| `open_10k_chat` | tapping Engineering opens the 10k chat: selected row 1, header title/subtitle widths match Engineering (`10000 messages`) |
| `newest_bubble_above_composer` | the newest row is unclipped and its bubble sits within 10 px of the composer |
| `top_button`, `wheel_scroll`, `latest_button` | Top jumps to the first message, wheel scrolls, Latest returns to the bottom |
| `send_message` | typing + Enter appends a bubble, updates preview and count, clears the input |
| `drafts_per_chat` | each chat keeps its own draft; switching swaps the composer text |
| `search_title`, `search_no_hash_shortcut`, `search_empty_state`, `search_clear_restores` | case-insensitive filter, no `#N` shortcut, "No matching chats", clearing restores 12 rows |
| `narrow_layout` | 420×620 shows the thread with `‹ Chats`; back shows the list; tapping a row returns to the thread |
| `resize_anchor`, `resize_tail_pin` | a height change keeps the top row anchored, or keeps the newest bubble pinned at the tail |

Screenshots for every check are written under `--shots` and uploaded by
`.github/workflows/messages-rivals.yml`. If a host refuses to resize another
app's window, `narrow_layout`, `resize_anchor` and `resize_tail_pin` are reported
as skipped with the OS reason; on the hosted Linux (Xvfb + openbox) and macOS 15
runners all four apps pass all 18 checks.

CLI options:

| Option | Meaning |
|---|---|
| `--platform {linux,macos,windows}` | Required. Refuses other values. |
| `--apps a,b,...` | Any subset of `oneg,electron,tauri,flutter`; default all four. Unknown names are refused. |
| `--rounds N` | Default 8 (two full rotations for four apps); minimum 1. Values below 4 are allowed only as a labelled smoke test (`smoke_test: true`, `SMOKE TEST (not for publication)` in Markdown) and must not be published. One fresh process per app per round. A count that is not a multiple of the app count is flagged as unbalanced. |
| `--warmup N` | Unmeasured warm-up launches per app before round 1 (default 1, `0` disables). |
| `--retries N` | Retries for a round whose status is not `ok` (default 1, `0` disables). |
| `--out FILE` | Required results JSON. |
| `--markdown FILE` | Optional Markdown table + caveats line. |
| `--machine NAME` | Label recorded in metadata and reports (default hostname). |
| `--seed N` | Default 1. Seeded base permutation, rotated each round (Latin-square style). |
| `--build` | Run each app's documented build command before measuring. |
| `--prebuilt` | Require existing release executables; fail with the missing path and build command. Without `--build`, this check always runs. |
| `--apps-dir DIR` | Base directory for app paths (default repo root). Use with an extracted prebuilt artifact. |
| `--idle-seconds S` | Idle CPU window (default 5 s) after a 3 s settle; in no-input mode it starts at least 10 s after paint. |
| `--skip-scroll` | Skip the fast-scroll FPS/blank measurement (`scroll_fps` and `scroll_blank_pct` become `null`). |
| `--debug-dir DIR` | Save window-only debug screenshots (content crops, never the desktop; launch, placed, 10k, before/after send, scroll_start), real app/runner logs and `cua-driver.log`. |
| `--input-backend {native,cua-driver}` | macOS only; default `native` (Quartz/launch). `cua-driver` is the background no-input path: launch_app + set_window_frame on an `agent_display` virtual display, no clicks/typing/scrolling, no pointer or focus changes. |
| `--no-input` | macOS only. Measure only launch to first frame, launch memory, idle CPU and package sizes; send no clicks, typing or scrolling. Implied by `--input-backend cua-driver`; with `native` it is for validation. |
| `--cua-driver-bin PATH` | cua-driver executable (default `cua-driver` on PATH). |
| `--cua-driver-socket PATH` | Optional explicit daemon socket passed to `mcp --socket`. |
| `--cua-driver-direct` | Run `mcp --direct` in-process and attribute TCC to the calling host instead of proxying through the installed `CuaDriver.app` daemon; for hosts that already hold Accessibility and Screen Recording grants (hosted CI validation). |

The runner exits non-zero if any requested app has no usable run (neither
`ok` nor `partial`) or if no runtime metric is publishable; partial runs count
as usable. Per-app failures are recorded in `rows[].errors` (and `status:
"failed"` or `"partial"`) and the remaining apps continue. `--prebuilt`/CLI
errors exit 2.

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
  `open_10k_verified`, `open_10k_identity`, `peak_memory_mb`, `peak_memory_at_ms`,
  `process_count_at_peak`, `idle_cpu_pct`, `scroll_fps`, `scroll_blank_pct`,
  `scroll_fps_approximate`, `scroll_capture_hz`, `scroll_send_hz`,
  `download_size_mb`, `download_bytes`, `unpacked_bytes`, `unpacked_mb`,
  `status`, `notes`, `errors` (and extra scroll/screenshot fields). No-input
  rows carry `no_input: true`, `launch_start_method`, `process_start_wall`,
  `launch_process_start_offset_ms`, `idle_settle_s`, `idle_focus`,
  `idle_focus_check`, `window_client_size` and null omitted metrics. In
  `cua-driver` mode rows also carry `input_backend`, `launch_handshake_ms`,
  `launch_place_ms`, `launch_driver_delay_ms`, `cua_launch_state`,
  `cua_launch_self_activation_suppressed`, `window_state_checks`,
  `throttled_frames`, `frame_throttle_reasons` and `unpublishable`
  (metric → reason); `input_events` contains only the launch_app call.
- `summary.apps[app].metrics[metric]` has `median`, `min`, `max`, `n` and
  `sufficient` over every run that produced a non-null value; `ok_runs`,
  `partial_runs`, `failed_runs` and `retried_runs` count runs per app.
  `summary.min_n` is the minimum n for a metric to be reported
  (`ceil(0.75 * rounds)`, at least 3; for a smoke test below 4 rounds it is all
  requested rounds); metrics below it keep their raw stats with
  `sufficient: false` and show `— (n=X)` in Markdown. On a virtualised or
  software-rendered host, `summary.scroll_omitted_reason` is set and the scroll
  metrics carry `omitted` (raw row values stay in the JSON). In no-input mode,
  `metadata.no_input`, `no_input_metrics` and `no_input_omitted` list the
  measured and omitted metrics; omitted metrics carry `omitted` in the summary
  and are left out of the Markdown table instead of printed empty. In
  `cua-driver` mode, `metadata.unpublishable_by_app` and per-metric `omitted` /
  `unpublishable_reason` mark metrics that could not be measured fairly in the
  background path; Markdown shows `— ‡` and a “Not publishable” list. Missing
  values are always `null` plus a reason in `errors` — the runner never
  synthesises numbers.

All MB values use **MB = 1,000,000 bytes** (decimal), including memory, download
size and unpacked size.

## Run rules

- **Warm-up**: one unmeasured launch per app before round 1 (default), so cold
  start-up cost does not land on whichever app runs first.
- **Order**: seeded base permutation rotated each round; 8 rounds = two full
  rotations for four apps, so every app occupies every position twice.
- **Retries**: a round whose status is not `ok` is retried once (same app,
  same round/order slot). The better attempt is kept; the first attempt's
  errors and the retry attempt are recorded on the row (`retried`, `attempts`,
  `first_attempt_errors` / `retry_errors`).
- **Partial runs**: a round that fails after measuring some metrics keeps those
  metrics with `status: "partial"`; a failed round with no metric is
  `"failed"`. Every metric's `n` is its own count of runs with a value.
- **Minimum n**: a metric is reported only when `n >= ceil(0.75 * rounds)`
  (at least 3). Otherwise the table shows `— (n=X)`.
- **Medians**: median with min–max over every run with a value; no outlier
  trimming and no substitution of failed runs.
- **Failures**: listed per app and round in the Markdown `## Errors` section
  and in each row's `errors`.

## What each metric measures and known limits

All memory and CPU metrics sum the entire app process tree: the root process,
`psutil.children(recursive=True)`, and (Unix) any process in the app's fresh
session/process group. On macOS, processes whose executable or command line
contains the `.app` bundle path are also included, plus WebKit XPC helpers
(`com.apple.WebKit.*`) whose `responsibility_get_pid_responsible_for_pid` equals
the app's and whose creation time is at/after launch (so Safari's helpers are
never matched). Processes are terminated as a tree between runs (`SIGTERM` →
process group `SIGKILL` on Unix; `taskkill /T /F` on Windows), so processes are
never reused.

### 1. `launch_to_first_frame_ms`

`t0 = time.perf_counter()` immediately before `Popen`. The runner polls for a
top-level window (`xdotool search --pid` / `--name '^Messages$'` filtered by
`_NET_WM_PID` on Linux; Quartz `CGWindowListCopyWindowInfo`, then System Events
`osascript`, on macOS; `EnumWindows` on Windows), then requires **all** of:

- the window-region screenshot differs from a pre-launch full-screen baseline
  (mean abs RGB diff > 0.5 on a subsampled grid);
- the window region is non-blank (channel range > 6);
- the sidebar top-left crop `(8, 8, 284, 172)` is not uniform (channel range > 12);
- the thread pane crop is not uniform (channel range > 8), so the default chat
  is painted, not just the sidebar.

Limits: polling adds ~5–10 ms quantization on Linux; macOS with `osascript`
fallback polls at ~60 ms and is slower; first-frame timing happens at the app's
default launch size before the runner moves/resizes to the platform content
size (`900×600` on Linux and Windows, `820×580` on macOS). The detection method
actually used is recorded in `metadata.first_frame_detection`.

### 2. `launch_memory_mb`

After the first frame, the runner moves the window to `(0, 0)` and resizes the
**client** area to the platform content size, then waits until 3 s after first
frame and measures the process tree before opening the 10k chat.

- **Linux**: `Pss:` from `/proc/<pid>/smaps_rollup` (fallback psutil `pss`).
- **macOS**: `proc_pid_rusage(pid, RUSAGE_INFO_V4)` `ri_phys_footprint` per
  process (fast, no subprocess); fallback `footprint -p <pid>` parsing
  `phys_footprint`, then psutil `uss`.
- **Windows**: psutil `memory_full_info().uss` (private working set).

Per-process breakdowns and the method per process are stored in
`launch_memory_breakdown`. Limits: on macOS the WebKit XPC helpers are matched
by responsible pid + creation time (requires `responsibility_get_pid_responsible_for_pid`
to be available; the method string in metadata says what ran); a helper that
is reparented and has a different responsible process would be missed.

### 3. `open_10k_chat_ms`

The pointer is moved to the Engineering row — content-relative `(150, 193)` on
Linux/Windows, `(150, 209)` on macOS — offset by the **measured** client origin.
The click is sent through the real input path (in-process XTest via libXtst on
Linux, Quartz `CGEvent` on macOS, `mouse_event` on Windows), and the timer
starts when the press event is delivered to the OS (not when an input helper
process starts). The runner then polls the thread crop `(316, 80, 568, 443)`
every ~4 ms until:

1. the crop differs from the pre-click crop (mean abs RGB diff > 2.0) — this
   marks the first change (`open_10k_first_change_ms`), and
2. the crop is **settled**: the first non-blank frame (no unpainted background
   band ≥ 20% of the pane) followed by another non-blank frame within 1.0 diff.

`open_10k_chat_ms` is measured from click delivery to the settled frame, with
the same rule for every app, so a transitional empty pane (for example
Flutter's first changed frame) is skipped rather than failing or winning. The
runner then verifies **which chat opened**, within 2 s: the selected sidebar
row must be row 1 (Engineering; row backgrounds sampled at neutral x=16, accepting
the hover surface ONeg Linux paints over the selected row) and
the header title/subtitle ink widths must be wider than the initial Alex Chen
(`20 messages`) header by at least 1.10× and 1.15× respectively, matching
Engineering (`10000 messages`). The measured widths, ratios, selected rows and
row RGB values are recorded in `open_10k_identity`. This runs on every path
using the app's true content origin (the window frame origin on macOS hidden-
titlebar apps, client origin elsewhere); a wrong chat fails the round with
`open_10k_verified: false` and `open_10k_chat_ms: null`. The runner saves the
10k screenshot when `--debug-dir` is set and fails the round with
`open_10k_chat_ms: null` if no settled painted frame appears within 6 s.

Limits: ~4–5 ms polling quantization; the screenshot-based check measures
visually settled frames, not the exact compositor timestamp.

### 4. `peak_memory_mb`

A background sampler sums the process-tree footprint every 100 ms from just
after `Popen` through opening the 10k chat, the 2 s fast scroll, clicking
Latest, sending `bench ping`, and a 1 s settle. The maximum, the time since
`t0` (`peak_memory_at_ms`), the process count at the peak
(`process_count_at_peak`), the achieved sampling interval
(`peak_memory_interval_ms`), sample count and the sampling method
(`peak_memory_method`) are recorded. On macOS the per-process value is
`proc_pid_rusage` `ri_phys_footprint`, which is fast enough to sample
multi-process apps (Electron) near 100 ms; `footprint -p` remains the fallback.
Limits: a process that exits between samples may be missed; if the achieved
interval exceeds 150 ms a note is added to the row.

### 5. `idle_cpu_pct`

After the send + 1 s settle (and the peak sampler stops), the runner clicks a
neutral spot in the sidebar header (the "Messages" title) so no text input has
focus — a blinking caret is then excluded for every app — waits 3 s, and
samples process-tree CPU
time (`user + system` for every live process) at the start and end of
`--idle-seconds` (default 5 s): `(delta_cpu_seconds / wall_seconds) * 100`,
where 100% is one full core. `idle_focus` is recorded on the row.
Limits: short-lived child processes that exit inside the window may lose their
CPU delta; OS tick resolution (10 ms Linux, ~15 ms Windows) makes near-zero
values quantized; a helper process spawned during the window contributes its
cumulative CPU at the end.

### 6. `scroll_fps` and `scroll_blank_pct`

The runner clicks **Top** (`(793, 32)` on Linux/Windows, `(713, 32)` on macOS)
to return to the start of the 10k chat, moves the pointer to the thread centre,
and **calibrates** the wheel: it sends one wheel event, waits for the thread to
settle, and measures the vertical shift of the row-luminance profile by
cross-correlation (`scroll_px_per_notch`). It then sends fractional wheel
events per 60 Hz step (`scroll_notches_per_step = 200 / px_per_notch`) so every
app travels `scroll_expected_px_per_step` ≈ 200 px per step: 120 steps over 2 s
from a dedicated sender thread while capturing the thread crop at ~60 Hz on a
deadline schedule. The shift is in logical points: on macOS `mss` captures at
nominal resolution (1x points) and is required. `scroll_settle_ms` records how
long one wheel event kept repainting after it moved (native framework
scrolling may animate for 100+ ms). If calibration fails, the raw FPS/blank
values are kept in the row as `scroll_fps_uncalibrated`/
`scroll_blank_pct_uncalibrated` and excluded from the summary.

- **Linux**: `XTestFakeButtonEvent` button 5 press/release, repeated per step
  (fallback `xdotool click 5`).
- **macOS**: `CGEventCreateScrollWheelEvent2` in pixel units, `-200` per event.
- **Windows**: `mouse_event(MOUSEEVENTF_WHEEL, ..., -200, ...)` per event.

`scroll_fps` = consecutive captured frames whose mean abs RGB diff exceeds 1.0,
divided by elapsed capture seconds. A frame counts as **blank** when the
longest contiguous band of unpainted `#111318` rows (≥ 90% of sampled pixels in
the row within 12 per channel) covers at least 20% of the pane height
(`scroll_blank_max_band_pct` records the worst band in the round). The achieved
capture rate and notch rate are recorded (`scroll_capture_hz`, `scroll_send_hz`);
if the capture loop is below 55 Hz (or fewer than 100 frames are captured),
`scroll_fps_approximate` is `true`, the Markdown value gets a `*`, and a note is
added. **On a virtualised host or a software GPU, scroll FPS and blank % are
omitted** from the summary and Markdown (raw values remain in the rows) and the
report states why. Limits: capture and send scheduling are best-effort Python
threads; the calibration measures one event, so a non-linear wheel response
would not be caught.

### 7. `download_size_mb` and `unpacked_bytes`

Sizes are measured once per app after build:

- **ONeg**: Linux `.oneg/linux/release/messages` and Windows
  `.oneg/windows/release/messages`; macOS the `Messages.app` bundle
  (`.oneg/macos/release/messages/Messages.app`), not the folder with the DMG.
- **Electron**: `bench/messages/electron/dist/Messages-<platform>-<arch>` (nothing excluded).
- **Tauri**: the macOS `Messages.app` bundle; the single release binary on Linux/Windows.
- **Flutter**: the release bundle directory (`bundle`, `Release`, or `messages.app` on macOS).

`download_size_mb` is the compressed payload: `tar -C <parent> -cJf` (xz
preset 6) on Linux, `ditto -c -k --sequesterRsrc [--keepParent]` (ZIP) on
macOS, `zip -r` on Windows (Python zipfile deflate fallback if the CLI is
missing). `unpacked_bytes` sums regular file sizes (symlinks skipped); both
bytes and MB (`1e6` bytes) are stored in the JSON and per-app metadata. OS
provided runtimes (WebView2, WKWebView, WebKitGTK, system libraries) are not
included because only the app folder/binary is archived; Tauri's download
excludes the OS web engine, Electron bundles Chromium and Flutter bundles its
engine. Build leftovers inside the measured folder (e.g. ONeg's generated
sources in the Linux release directory, about 22 KB compressed) are included.

## Running prebuilt apps with `--prebuilt`

The `.github/workflows/messages-rivals.yml` workflow builds all four apps and
uploads the behaviour test results and screenshots; it does **not** upload
release tarballs. To measure on another machine, build the apps there (or make
your own archive from a build with the paths below) and point `--apps-dir` at
the extracted tree. The built app paths relative to the repository root are:

```
.oneg/<platform>/release/messages/...                    # oneg
bench/messages/electron/dist/...                         # electron
bench/messages/tauri/target/release/messages[.exe]       # tauri (Linux/Windows)
bench/messages/tauri/target/release/bundle/macos/Messages.app  # tauri (macOS app bundle)
bench/messages/flutter/generated/build/...               # flutter
```

For example, after building on Linux (or in CI) from the repository root:

```sh
tar -cf ~/messages-linux-prebuilt.tar \
  .oneg/linux/release/messages \
  bench/messages/electron/dist/Messages-linux-x64 \
  bench/messages/tauri/target/release/messages \
  bench/messages/flutter/generated/build/linux/x64/release/bundle
```

Then on a machine with the **same OS and CPU architecture**:

```sh
mkdir -p ~/messages-prebuilt
tar -xf messages-linux-prebuilt.tar -C ~/messages-prebuilt
python3 bench/messages/run.py \
  --platform linux \
  --apps oneg,electron,tauri,flutter \
  --prebuilt \
  --apps-dir ~/messages-prebuilt \
  --rounds 8 \
  --out results.json --markdown report.md
```

`--apps-dir` is resolved to an absolute path and prepended to the documented
relative paths, so an archive extracted with its repo-relative layout works
directly. `--prebuilt` checks every requested executable up front and exits 2
with the missing path and its build command if anything is absent. Executable
bits must survive the copy (tar preserves them). The target machine still needs
the platform runtime dependencies (Mesa/Vulkan and fonts on Linux, etc.) and
the runner's Python dependencies (`psutil`; `mss` is required on macOS, where
the runner refuses to fall back to `screencapture`). Build for the matching
platform/arch: on Apple Silicon all four macOS apps are arm64-only, including
Flutter (`FLUTTER_MACOS_ARM64_ONLY=true`).

## Linux Xvfb example used for local verification

```sh
bash tools/build linux release examples/messages
xvfb-run -a -s '-screen 0 1280x800x24' dbus-run-session -- bash -c '
  openbox >/dev/null 2>&1 & sleep 0.6
  python3 bench/messages/run.py --platform linux --apps oneg --rounds 4 --warmup 0 \
    --retries 0 --idle-seconds 3 --out /tmp/r.json --markdown /tmp/r.md \
    --debug-dir /tmp/messages-debug
'
```

With `--debug-dir`, inspect `r1_oneg_10k.png` (Engineering, 10000 messages) and
`r1_oneg_after_send.png` (10001 messages, sidebar preview `bench ping`) to
confirm the real clicks and typing landed. Debug PNGs are window content crops
only, never full-desktop captures; `r*.log` and `cua-driver.log` contain real
runner/app/driver lines rather than empty files.
