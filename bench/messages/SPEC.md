# Messages Benchmark Spec (v1)

This spec defines one shared Messages app built identically across **Hemo**, **Electron**, **Tauri**, and **Flutter**, plus the exact methodology for comparing them.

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
- **Window default size**: `1080 × 720` logical pixels (desktop).
- **Responsive breakpoint**: `600` logical pixels width.
  - **Wide (`>= 600`)**: Split view — left sidebar `300 pt` (chat list + search + unread badges + timestamps + last-message preview), right pane fills remaining width (header with contact name, subtitle, message count; virtualized message timeline; bottom composer bar with text input + Send button).
  - **Narrow (`< 600`)**: Single-pane navigation — either the chat list OR the active conversation with a `‹ Chats` back button in the header.
- **No animations during benchmark measurements** (or instant scroll jumps) so frame timing reflects layout/paint throughput, not easing curves.

## 2. Deterministic Dataset (10,000 Messages in Primary Chat)

All four apps generate the exact same deterministic dataset locally at startup (no network, no disk write required for initial seed):

- **12 conversations** in the sidebar:
  1. `Engineering` (index `0`, **10,000 messages**, initially **not opened** on launch if testing "opening the 10k chat", or let's make chat list show all 12 chats and launch on a lightweight chat `Inbox` / `Notes to Self` with 24 messages OR an empty "Select a conversation" / chat list view? Wait: to measure **"opening the 10k chat"** cleanly on every framework, launch opens on Conversation `0` (`Welcome`, 20 messages) or the chat list, and **Conversation `1` (`Engineering`, 10,000 messages)** is the second row in the sidebar — clicking it opens the 10,000-message chat and renders the bottom/latest messages!).
  - Exact list of 12 conversations:
    0. `Alex Chen` (20 messages, avatar `AC`, unread 0, last timestamp `09:42`) — **selected by default on launch**
    1. `Engineering` (**10,000 messages**, avatar `EN`, unread 3, last timestamp `09:41`) — **the 10k chat**
    2. `Maya Patel` (48 messages, avatar `MP`, unread 1, last timestamp `09:18`)
    3. `Design Review` (64 messages, avatar `DR`, unread 0, last timestamp `08:55`)
    4. `Tokyo Trip 2027` (36 messages, avatar `TT`, unread 2, last timestamp `Yesterday`)
    5. `Sara Lindqvist` (18 messages, avatar `SL`, unread 0, last timestamp `Yesterday`)
    6. `Release Ops` (120 messages, avatar `RO`, unread 0, last timestamp `Mon`)
    7. `Yuki Tanaka` (24 messages, avatar `YT`, unread 0, last timestamp `Mon`)
    8. `Omar Hassan` (15 messages, avatar `OH`, unread 0, last timestamp `Sun`)
    9. `Book Club` (32 messages, avatar `BC`, unread 0, last timestamp `Dec 22`)
    10. `Hemo Core` (80 messages, avatar `HC`, unread 0, last timestamp `Dec 21`)
    11. `Family` (40 messages, avatar `FM`, unread 0, last timestamp `Dec 19`)

- **Message corpus** (realistic per-chat conversations, deterministic):
  - **No visible `(#N)` suffixes** in message text, **no duplicate previews** across the 12 sidebar chats, **no benchmark/meta self-references**, and **chronological timestamps** ending at each chat's latest sidebar timestamp.
  - Each chat has a hidden message index (`id`, `1..count`) exposed in the UI node/accessibility key (`msg-${m.id}`) and searchable with `#N` in the sidebar search box for automated tests.
  - `Engineering` (index `1`, 10,000 messages) cycles 16 realistic varied-length templates (`i % 16`) containing ASCII, short/medium/long prose, emoji (`👍`, `🚀`, `🎉🔥✨`, `✅`), Japanese, Arabic, Korean, Cyrillic, and accented Latin.
  - The other 11 chats each have their own distinct 6-line conversation script and unique sidebar preview.
  - `sender`: `i % 3 == 0` is outgoing (`me`), else incoming (`them`).
  - `author`: for direct chats uses the contact's first name; for group chats cycles `["Alex", "Maya", "Yuki", "Omar", "Sara"]` by `(i / 2) % 5`.
  - Same templates and per-chat scripts verbatim in Hemo, Electron, Tauri, and Flutter.

## 3. Required Features (Same Across All 4 Frameworks)

1. **Chat list**: Displays all 12 conversations with initials avatar, title, last timestamp, last message preview (truncated), and unread badge. Clicking a conversation opens it (and clears its unread badge).
2. **10,000-message chat**: Proper **list virtualization** in every framework:
   - Hemo: `ui.VList` + `v.list(...)` (Fenwick tree, O(log N) seeks, only visible window + overscan declared).
   - Electron / Tauri: windowed virtual scroller (absolute-positioned visible slice + dynamic measured height cache / ResizeObserver or exact row estimator updated on mount, keeping only visible rows + overscan in the DOM).
   - Flutter: `ListView.builder` (lazy SliverChildBuilderDelegate with variable heights, reverse or jumped to bottom).
3. **Sending**: Bottom composer text input + `Send` button (and Enter key). Appends an outgoing message with current/next timestamp, clears input, keeps scroll anchored to bottom, updates the sidebar preview.
4. **Search**: Sidebar search box that filters conversations by title and last message preview (case-insensitive). Clearing restores all 12 conversations. (Also optional in-chat search or message number jump? Spec keeps search cleanly as sidebar conversation search so every framework implements the identical simple contract; we can additionally support searching messages inside the active chat if `#num` or matching text is typed.)
   - Let's make search filter **both** conversation titles and message bodies within each conversation (pre-lowercased or direct case-insensitive scan). When a query has no matches, display a clear "No matching chats" empty state.
5. **Wide & narrow layouts**: Responsive at `600 pt` logical width. Narrow mode shows either chat list or conversation with `‹ Chats` back button.

## 4. Exact Benchmark Definitions (6 + 1 Metrics)

Runner: one command (`python3 bench/messages/run.py ...`).
All apps built in **release mode**, rotated order per round (Latin-square / shuffled deterministic seed), **at least 5 rounds**.
Every memory & CPU metric sums **the entire process tree** (parent + all child / web-engine / GPU / helper processes; on macOS, Tauri's WKWebView helper processes via `pgrep`/`ps` bundle/parent matching or `footprint` so WKWebView is never omitted).

| # | Metric | Exact Definition | Unit |
|---|---|---|---|
| 1 | **Launch to first frame** | Wall time from `subprocess.Popen` to first verified painted frame of the app window (default `Alex Chen` chat + sidebar visible, window non-blank). | ms (median) |
| 2 | **Launch memory** | Total physical footprint (macOS `phys_footprint` / Linux PSS / Windows private working set) of the app process **and all child/helper/web-engine processes** after launch settles (3 s post first frame, before opening the 10k chat). | MB (median) |
| 3 | **Open 10k chat** | Wall time from clicking the `Engineering` (10,000 messages) row to first verified painted frame displaying the 10k chat messages (bottom/latest messages visible). | ms (median) |
| 4 | **Peak memory** | Maximum total physical footprint across the entire process tree sampled every 100 ms from launch through opening the 10k chat, fast scrolling, and sending a message. | MB (median) |
| 5 | **Idle CPU** | Mean CPU % of one core across the entire process tree over a 5 s window while settled on the open 10k chat with no input (`100%` = 1 full core). | % (median) |
| 6 | **Fast scroll FPS & blank frames** | Programmatic wheel scroll at **200 pt per frame** (60 Hz target) through the 10k chat for 2 seconds (120 steps). Measures effective frame rate (distinct visual updates per second) and % of captured frames that show blank/unpainted message-pane background. *(Caveat: virtual Mac software compositor may cap or distort FPS; report and omit FPS on VMs if unreliable.)* | fps / % blank |
| 7 | **Download size** | Compressed release payload size (`tar.xz -6` on Linux, `ditto -c -k` ZIP on macOS, matching common transport). Also report unpacked installed bytes separately. Excludes OS-provided runtimes (WebView2, WKWebView, WebKitGTK). | MB |

## 5. Rules & Honesty

- Never mix external numbers (such as One's published 146.5 MB / 56.9 MB card) with our measured numbers.
- State exact machine, OS, CPU/RAM/GPU, virtualization status, commit SHA, and SDK versions in every report.
- Report every metric where Hemo loses.
- No renderer fork in Blood 0.0.24; any upstream Blood changes live in `patches/` with updated checksums in `patches/SHA256SUMS`.

## 6. Rival apps (Electron, Tauri, Flutter)

All three rivals implement the same dataset and layout as Hemo Messages (`examples/messages/`) from one generated source:

- `bench/messages/dataset.json` — canonical data: palette, timing rules, 12 chats (id, name, initials, accent, unread, sidebar time, count, end `[h, m]`, direct author or null, 6-line `script`, initial `preview`), and the 16 `engineering` templates.
- `bench/messages/gen_assets.py` — regenerates `bench/messages/web/dataset.js` (Electron + Tauri) and `bench/messages/flutter/lib/dataset.dart` (Flutter) from `dataset.json`. Run it after editing the JSON.
- Message rules (identical everywhere): `Engineering` body = `engineering[i % 16]`, other chats `script[i % 6]`; `fromMe = i % 3 == 0`; author = `You` if fromMe, else the chat's `direct` name, else `groupAuthors[(i / 2) % 5]`; time = `msg_time(i, count, end)` with step 4 min (2 min when `count > 200`), walking back from the chat's end time mod 1440; initial sidebar previews come from `chat.preview` (script chats show `preview_of(script[5])`, Engineering `preview_of(engineering[count-1])`); after sending, preview = first 42 grapheme clusters + `…`.
- Layout geometry (fixed so an external runner can click by coordinate in a 1080×720 content window): sidebar 300 px wide with rows 54 px tall and 5 px gaps, list top at y = 106 on Linux/Windows (macOS pads 16 px more for the traffic lights), so row 0 (`Alex Chen`) is centred at (150, 133) and row 1 (`Engineering`) at (150, 192) (149 / 208 on macOS). Thread header 64 px wide / 82 px narrow, composer 61 px, `Top` and `Latest` buttons at the right of the header, composer input centred at (400, 690), `Send` at (1010, 690).
- Virtualization: Hemo uses `ui.VList` + `v.list(...)`; Electron/Tauri use an absolutely positioned windowed scroller over a Fenwick tree of row heights (estimates `43 + 20 × ceil(graphemes / floor(wrap / 6.8))`, measured on mount and corrected); Flutter uses `ListView.builder(reverse: true)`.

| App | Source | Release build | Executable |
| --- | --- | --- | --- |
| Hemo | `examples/messages/` | `tools/build <target> release examples/messages` | `.hemo/<target>/release/messages/Messages` (macOS: `Messages.app/Contents/MacOS/Messages`; Windows: `Messages.exe`) |
| Electron | `bench/messages/electron/` | `npm ci && npm run build` | `dist/Messages-<platform>-<arch>/Messages` (macOS: `…/Messages.app/Contents/MacOS/Messages`; Windows: `Messages.exe`) |
| Tauri | `bench/messages/tauri/` | `cargo build --release --locked` | `target/release/messages` (`messages.exe` on Windows) |
| Flutter | `bench/messages/flutter/` | `python3 prepare.py && cd generated && flutter build <platform> --release` | Linux `generated/build/linux/x64/release/bundle/messages`; macOS `generated/build/macos/Build/Products/Release/messages.app`; Windows `generated/build/windows/x64/runner/Release/messages.exe` |

The shared web UI lives in `bench/messages/web/` (`index.html`, `style.css`, `messages.js`, generated `dataset.js`). Electron copies it into its package at build time; Tauri embeds it as `frontendDist`. Neither web shell uses IPC or native APIs — the app is plain DOM.

## 7. Runner

`python3 bench/messages/run.py` runs the comparison; usage, prerequisites and metric limits are in `bench/messages/README.md`. Rotated rounds, one fresh process per app per round, all seven metrics from section 4 plus metadata (OS, GPU, software-GPU flag, commit, sizes) in JSON and Markdown.
