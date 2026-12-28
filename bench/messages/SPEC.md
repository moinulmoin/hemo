# Messages Benchmark Spec (v1)

This spec defines one shared Messages app built identically across **ONeg**, **Electron**, **Tauri**, and **Flutter**, plus the exact methodology for comparing them.

## 1. Visual Design & Layout

Clean, modern dark-first desktop/mobile messaging app inspired by iMessage / Linear / Signal:

- **Palette**:
  - Background / thread canvas: `#111318`
  - Sidebar / rail: `#171a21`
  - Surface / composer bar: `#1e222b`
  - Hairline divider: `#282d3a`
  - Incoming bubble: `#232834` (text `#f1f3f7`)
  - Outgoing bubble: `#2563eb` (text `#ffffff`)
  - Primary text: `#f1f3f7`
  - Secondary / muted text: `#8d96a8`
  - Accent: `#3b82f6`
  - Unread badge: `#3b82f6` (white text)
- **Window default size**: `900 × 600` logical pixels on Linux and Windows; `820 × 580` on macOS (the title bar sits above the app there); phone-sized on iOS and Android.
- **Responsive breakpoint**: `600` logical pixels width.
  - **Wide (`>= 600`)**: Split view — left sidebar `300 pt` (chat list + search + unread badges + timestamps + last-message preview), right pane fills remaining width (header with contact name, subtitle, message count, `Top` and `Latest` buttons; virtualized message timeline; bottom composer bar with text input + Send button).
  - **Narrow (`< 600`)**: Single-pane navigation — either the chat list OR the active conversation with a `‹ Chats` back button in the header.
- **No animations during benchmark measurements** (or instant scroll jumps) so frame timing reflects layout/paint throughput, not easing curves.

## 2. Deterministic Dataset (10,000 Messages in Primary Chat)

All four apps generate the exact same deterministic dataset locally at startup (no network, no disk write required for initial seed):

- **12 conversations** in the sidebar, launched on conversation `0` (`Alex Chen`, 20 messages):

  | # | Conversation | Messages | Avatar | Unread | Last timestamp |
  | --- | --- | --- | --- | --- | --- |
  | 0 | `Alex Chen` | 20 | `AC` | 0 | `09:42` |
  | 1 | `Engineering` | 10,000 | `EN` | 3 | `09:41` |
  | 2 | `Maya Patel` | 48 | `MP` | 1 | `09:18` |
  | 3 | `Design Review` | 64 | `DR` | 0 | `08:55` |
  | 4 | `Tokyo Trip 2027` | 36 | `TT` | 2 | `Yesterday` |
  | 5 | `Sara Lindqvist` | 18 | `SL` | 0 | `Yesterday` |
  | 6 | `Release Ops` | 120 | `RO` | 0 | `Mon` |
  | 7 | `Yuki Tanaka` | 24 | `YT` | 0 | `Mon` |
  | 8 | `Omar Hassan` | 15 | `OH` | 0 | `Sun` |
  | 9 | `Book Club` | 32 | `BC` | 0 | `Dec 22` |
  | 10 | `ONeg Core` | 72 | `OC` | 0 | `Dec 21` |
  | 11 | `Family` | 48 | `FM` | 0 | `Dec 19` |

  `Engineering` is row `1` in the sidebar and holds the 10,000 messages; opening it renders the latest messages first.

- **Message corpus** (realistic per-chat conversations, deterministic):
  - **No visible `(#N)` suffixes** in message text, **no duplicate previews** across the 12 sidebar chats, **no benchmark/meta self-references**, and **chronological timestamps** ending at each chat's latest sidebar timestamp.
  - Each message row carries a stable id exposed in the UI node/accessibility key (`msg-${m.id}`).
  - `Engineering` cycles 40 realistic varied-length templates (`i % 40`, matching `examples/messages/data.blood`): short and long English prose, accented Latin (French, Spanish, German), Greek, Cyrillic, and the symbols `✓`, `♻` and `⚠`. Right-to-left text (Arabic, Hebrew) is **not supported yet** and is left out of the shared dataset until it renders correctly on every target; CJK text (Japanese, Korean) returns once the Linux measurer and painter agree on fallback fonts.
  - The other 11 chats each have their own distinct conversation script (15 to 64 lines, cycling when the chat has more messages) and unique sidebar preview. `bench/messages/gen_dataset.py` extracts the exact lines, timestamps, authors and previews from `examples/messages/data.blood` into `dataset.json`; `gen_assets.py` turns that into `web/dataset.js` and `flutter/lib/dataset.dart`.
  - `sender`: `i % 3 == 0` is outgoing (`me`), else incoming (`them`).
  - `author`: for direct chats uses the contact's first name; for group chats cycles `["Alex", "Maya", "Yuki", "Omar", "Sara"]` by `(i / 2) % 5`.
  - Same templates and per-chat scripts verbatim in ONeg, Electron, Tauri, and Flutter.

## 3. Required Features (Same Across All 4 Frameworks)

1. **Chat list**: Displays all 12 conversations with initials avatar, title, last timestamp, last message preview (truncated), and unread badge. Clicking a conversation opens it (and clears its unread badge).
2. **10,000-message chat**: Proper **list virtualization** in every framework, each in that framework's idiomatic form:
   - ONeg: `ui.VList` + `v.list(...)` (Fenwick tree, O(log N) seeks, only visible window + overscan declared).
   - Electron / Tauri: windowed virtual scroller (Fenwick tree of row heights, absolute-positioned visible slice + measured height replacement, keeping only visible rows + overscan in the DOM).
   - Flutter: `SuperListView.builder(reverse: true)` (`super_sliver_list`) — an indexed variable-height sliver list with a `ListController` for exact Top jumps, lazy rows laid out by Flutter with the platform text scaler, and native platform scrolling (the reverse list opens at the newest message).
   - Rows are laid out at **measured heights**, not a fixed estimate: ONeg and the web apps start from estimates and correct realized rows to their measured heights; Flutter's indexed list measures each laid-out row and corrects its extents. Opening a chat shows the newest message with its last line fully above the composer, never clipped behind it.
   - **Scrolling**: every app scrolls the way its framework normally does (native wheel/trackpad scrolling, no app-side wheel handlers). The runner calibrates pixels per wheel event per app and scales wheel events per step so every app travels 200 pt per step.
3. **Sending**: Bottom composer text input + `Send` button (and Enter key). Appends an outgoing message, clears the input, keeps scroll anchored to the bottom, and updates the sidebar preview. Each conversation's timestamps advance one minute per send.
4. **Drafts**: Each conversation keeps its own unsent draft. Switching chats swaps the composer text; sending clears only the active conversation's draft.
5. **Search**: Sidebar search box that filters conversations by title, last-message preview, and loaded message bodies (case-insensitive). Clearing restores all 12 conversations. A query with no matches shows a clear "No matching chats" empty state.
6. **Wide & narrow layouts**: Responsive at `600 pt` logical width. Narrow mode shows either chat list or conversation with `‹ Chats` back button.
7. **Scroll anchoring**: Resizing keeps the message row at the top of the timeline anchored (same row and offset), and the bottom stays pinned when the newest message was showing.

## 4. Exact Benchmark Definitions (6 + 1 Metrics)

Runner: one script drives every built app through the same steps (real OS input and screenshots, window bounds and process tree from the OS). It ships with the comparison harness, not with the app. All apps built in **release mode**, rotated order per round (Latin-square / shuffled deterministic seed), **8 rounds** (two full rotations for four apps; minimum 1, with fewer than 4 rounds allowed only as a labelled smoke test that is not publishable), one unmeasured **warm-up launch per app**, and a round that is not fully ok is **retried once**. Medians use every run that produced a metric; a metric is reported only when n ≥ ceil(0.75 × rounds) (at least 3; for a smoke test, all requested rounds); partial runs keep the metrics they measured; no outlier trimming; failures and retries are listed in the report.
On macOS, `--no-input` (implied by `--input-backend cua-driver`) measures only metrics 1, 2, 5 and 7: launch to first frame, launch memory, idle CPU and package sizes. No clicks, typing or scrolling are sent; chat-open, peak memory and scroll are omitted from the report rather than printed empty.
Every memory & CPU metric sums **the entire process tree** (parent + all child / web-engine / GPU / helper processes). On macOS this includes WKWebView XPC helpers (WebContent, Networking, GPU) matched by `responsibility_get_pid_responsible_for_pid` (same responsible process as the app) and a creation time at/after launch, plus bundle-path helpers; so Tauri's web view is never omitted and another app's (e.g. Safari's) helpers are never included.

| # | Metric | Exact Definition | Unit |
| --- | --- | --- | --- |
| 1 | **Launch to first frame** | Wall time to the first verified painted frame of the app window: sidebar **and** thread pane painted (non-uniform), default `Alex Chen` chat visible, window non-blank. On the full native path the timer starts at `subprocess.Popen`. In no-input mode it starts at the app process's own OS start time (`psutil` `create_time`), so the cua-driver `launch_app` handshake is not counted; the window move onto `agent_display` and first paint are included, and handshake/placement times are recorded separately. First-frame polling starts after `launch_app` returns and the window is placed, so an app that paints during the handshake includes that unobservable interval in its launch time. | ms (median) |
| 2 | **Launch memory** | Total physical footprint (macOS `proc_pid_rusage` `ri_phys_footprint` / Linux PSS / Windows private working set) of the app process **and all child/helper/web-engine processes** after launch settles (3 s post first frame, before opening the 10k chat). | MB (median) |
| 3 | **Open 10k chat** | Wall time from the click press being delivered to the first **settled** non-blank thread frame displaying the 10k chat messages (two consecutive painted frames within 1.0 diff; a transitional empty pane is skipped, same rule for all apps), verified as **Engineering (`10000 messages`)**: sidebar row 1 selected and the header title/subtitle ink widths match the expected wider text, checked on every path using the app's content origin. A wrong chat is not verified and yields no value. | ms (median) |
| 4 | **Peak memory** | Maximum total physical footprint across the entire process tree sampled every 100 ms (fast per-process `proc_pid_rusage` on macOS) from launch through opening the 10k chat, fast scrolling, and sending a message. Not measured in no-input / cua-driver background mode and left out of its report. | MB (median) |
| 5 | **Idle CPU** | Mean CPU % of one core across the entire process tree over a 5 s window with **no text input focused** (`100%` = 1 full core). On the full native path the app is settled on the open 10k chat and the sidebar header is clicked first so caret blinking is excluded. In no-input mode no input is sent: the tree is sampled after the launch-memory settle plus 7 s (at least 10 s after paint), with nothing focused by the runner; the optional AX focus check runs after the sample and idle CPU is marked not publishable if it reports a text input focused. | % (median) |
| 6 | **Fast scroll FPS & blank frames** | Programmatic wheel scroll at **200 pt per step** (60 Hz target) through the 10k chat for 2 seconds (120 steps), calibrated per app (px per wheel event measured from one event, then fractional wheel events per step so every app moves 200 pt per step). Measures effective frame rate (distinct visual updates per second) and % of captured frames with a blank/unpainted message-pane band covering ≥20% of the pane. **Omitted** (reported as `—`, raw values in JSON) when the host is virtualised or uses a software GPU; not measured and left out of the report in no-input / cua-driver background mode. | fps / % blank |
| 7 | **Download size** | Compressed release payload size (`tar.xz -6` on Linux, `ditto -c -k` ZIP on macOS, matching common transport). ONeg macOS is the `Messages.app` bundle; ONeg Linux is the release output folder (includes generated sources, ~22 KB compressed); Electron/Flutter are their release folders; Tauri is its macOS `Messages.app` bundle (built with `tauri build --bundles app`) and its single binary on Linux/Windows. Also report unpacked installed bytes separately. Excludes OS-provided runtimes (WebView2, WKWebView, WebKitGTK). | MB |

## 5. Rules & Honesty

- Never mix external numbers (such as One's published 146.5 MB / 56.9 MB card) with our measured numbers.
- State exact machine, OS, CPU/RAM/GPU, virtualization status, commit SHA, and SDK versions in every report.
- Report every metric where ONeg loses.
- Report scroll FPS and blank % only on real hardware; omit them on virtualised or software-rendered hosts. On Linux software-GPU hosts, mark memory and idle CPU as not publishable (WebKitGTK's DMABuf renderer without a GPU distorts Tauri's memory and idle CPU).
- On the background cua-driver macOS path (`--no-input`, implied by `--input-backend cua-driver`), send no clicks, typing or scrolling and measure only launch to first frame, launch memory, idle CPU and package sizes; omit chat-open, peak memory and scroll rather than printing empty values. Start the launch timer at the app process's own OS start time so the `launch_app` handshake is not counted, record handshake and placement times separately, and use the driver's `agent_display` virtual display so windows stay uncovered; check `list_windows` `is_on_screen` / `on_current_space` / bounds and mark metrics not publishable (`‡`) when throttled or missing. Count the entire process tree including WebKit XPC/GPU helpers. Sample idle CPU before any accessibility-tree read; the optional focus check runs after the sample only when permission is granted, and no input is sent so nothing is focused by the runner. No-input mode still requires the driver's Accessibility and Screen Recording grants (CuaDriver.app's grants for the daemon proxy, or the calling host's with `--cua-driver-direct`); it avoids input actions and leaves the user's pointer and focus untouched. First-frame polling starts after `launch_app` returns and the window is placed, so fast-painting apps include that unobservable interval in launch time. cua-driver 0.86.0 `launch_app` has no display option, so windows open on the main display briefly and are moved to `agent_display` afterwards.
- Every open-10k verification checks that the Engineering (`10000 messages`) chat actually opened, on every path and in the shared behaviour test.
- Rounds below 4 are smoke tests only: label them as smoke/not publishable in JSON and Markdown and do not publish their numbers.
- With `--debug-dir`, save only window content crops (never the full desktop), and write real log lines to the per-round app/runner logs and `cua-driver.log`.
- Disclose that Electron is launched with `--no-sandbox` on Linux CI (packaged `chrome-sandbox` is not setuid there).
- Disclose that Tauri uses the OS-provided WebKit (WKWebView/WebKitGTK) and its download size excludes the web engine; Electron bundles Chromium; Flutter bundles its engine.
- No renderer fork in Blood 0.0.24; any upstream Blood changes live in `patches/` with updated checksums in `patches/SHA256SUMS`.
