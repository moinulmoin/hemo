# Notes comparison · experimental data

[Recorded trials and limitations](results.md). Raw observations are public
for inspection, not validated framework rankings.

Use disposable profiles on dedicated machines. Each fixture opens the first of
1,000 blank notes, numbered Note 0001…1000. Filter on title or body, select a
row, edit the body (first line becomes the title), Save, force quit and reopen.
Below 600 logical pixels Notes returns to the list. Edit **one** row and Save
before switching; draft lifecycle and persistence granularity differ (Expo saves
one SQLite row; the others save a document). Keep the document below 64 KiB.
Use only this common workload, not extra features like delete, appearance or
restoration. Do not publish VM, simulator or software-rendered numbers.

## Release builds (run from `bench/`)

* Tauri 2.13.1: install the Tauri v2 desktop prerequisites and stable Rust.
  `cd tauri && cargo build --release --locked` → `target/release/notes`.
  The release profile uses `opt-level = "z"`, LTO, `panic = "abort"` and
  `strip`. Requires the OS webview (WebKitGTK 4.1, WKWebView or WebView2).
* Electron 45.8.2: Node 24, `cd electron && npm ci && npm run build` →
  `dist/Notes-<os>-<arch>/`. Includes Chromium. Both web apps package the
  same vanilla DOM UI with separate native persistence bridges.
* Flutter 3.50.4: `cd flutter && python3 prepare.py && cd generated` then
  `flutter build linux --release` (or windows, macos, apk, ios). Includes
  Flutter engine. The script creates standard hosts in `generated/`; change
  `lib/main.dart` outside that directory, then rerun the script.
* [Expo SDK 58](expo/README.md) uses React Native FlatList + SQLite.
  [Vein](vein/README.md) uses its virtual list and file commands; it has a
  separate, older Blood compiler pin. Use arm64 release builds, never Expo Go.
* Build this repo's Notes release via `tools/build TARGET release` from root.
  Linux needs the packaged Vulkan-only wgpu library, system Vulkan, X11,
  fonts, curl and accessibility libraries. Do not compare AppImage to a thin
  binary: desktop size below always uses the installed runtime payload.

## Desktop run

Use Python 3.11+, `pip install mss==10.2.0 psutil==7.2.2 pynput==1.8.2`.
Run commands below from **repo root**, with all four release toolchains, generated
hosts and dependency caches prepared. Use an otherwise idle test account, fixed
window placement and refresh rate, fixed power policy, no other apps, no personal
data. Run only trusted configs: these execute build commands, edit a source line,
inject real input and terminate processes. Use a clean disposable checkout.

```sh
python3 bench/desktop.py bench/linux.json --machine lab-x11 --disposable > linux.jsonl
python3 bench/report.py linux.jsonl phone.jsonl agent.jsonl > private.md
```

`linux.json` is for X11, Openbox, 1100×760, 1× scale, 900×600 clients. To smoke
test in an Xvfb session start Openbox and a session bus first. Redirect stdout
of **Python only**, not D-Bus logs. For a different machine copy the JSON and
change platform (`linux`, `macos`, `windows`), graphics description, executable,
payload and coordinates. `search` is an absolute screen point inside Search;
`list` is `[left,top,right,bottom]` around **only the first result**, including its
number, not a cursor, focus ring or overlay. Use a scale where input and capture
coordinates agree. The runner requires identical pixels after clearing the query.
Check visually that typing `9` makes Note 0009 the first result before starting.

On macOS allow screen recording and accessibility, pass each complete `.app` as
payload and its `Contents/MacOS` binary as executable. On Windows use complete
release folders and their `.exe` (for Tauri the exe, plus any sidecars). Use a
new account; HOME does not redirect native known folders. Use `--prebuilt` for
cross-builds or provide local commands per `linux.json` (Windows use `npm.cmd`,
`flutter.bat`). Paths resolve from repo root; `{out}` reads `tools/name`.
Only X11 has been exercised. macOS WebKit helper attribution is unsupported, so
Tauri on macOS returns CPU and memory gaps rather than a parent-only sample.

* Default 20 randomized paired rounds per app per mode. Warm = fresh process
  directly after a verified priming run. Cold = fresh process after file cache
  eviction, only on dedicated Linux hosts with explicit `--drop-caches` and
  existing permission to write the **system-wide** cache control via sudo.
  Otherwise cold is a typed gap. Profile data persists between runs, edits do not.
  Clock starts before spawn; stops on the calibrated filtered row after a real
  click and key. This measures visible response, not window creation.
* After 30 s idle sum Linux PSS, macOS USS or Windows private bytes across descendants,
  then sample CPU over 5 s (100% = one core). `--sudo-pss` uses noninteractive
  `sudo cat` on Linux smaps_rollup for sandboxed webview helpers. Check PID
  maps against the OS. GPU allocations are **unavailable**, not zero.
* Scroll: wheel down at ~60 Hz for 2 s; sample changed row pixels, not engine
  timings. Missed polls, tearing and animations can distort frame intervals.
  Review traces with the system compositor before making claims.
* `installed_bytes` = logical payload file sizes, `download_bytes` = common
  tar.xz preset 6 transport, not store or installer sizes. Clean = local build
  outputs removed, SDK and downloaded dependencies warm. Change = rebuild after
  a single Save → Commit label change. Restore and rebuild outside timing. This
  includes each configured build command's own packaging work (Electron packages,
  Tauri uses Cargo only). Do not infer compiler speed. Interrupted runs may leave
  modified files or artifacts: inspect `git diff` and rebuild before retrying.
* `--rounds 1 --idle-seconds 4 --cpu-seconds 2` is a wiring check only. Always
  discard partial output after failure. Keep machine IDs unique per configuration.
  The report never pools machines, prints missing counts, nearest-rank p95 only
  for n≥20, and names losses without asserting significance. Record GPU,
  CPU, OS, display, power, commit, SDKs,
  distribution and shared prerequisites alongside raw data before a full run.

### Recorded wiring check (not a baseline)

`raw/linux-smoke.jsonl` used Blood 0.0.24 at `32beeed` **before** the
per-note storage change, the fixtures above, 4-vCPU Linux VM, Xvfb and
software graphics. Command above plus `--prebuilt --rounds 1 --idle-seconds 4
--cpu-seconds 2 --sudo-pss`. All four searches changed the expected first row.
No file-cache drops, GPU counts or build times in this file. Tauri needed two
attempts and consumed over one CPU core in the short idle sample; do not use
the launch or idle results for rankings. Tauri's compressed payload was smaller
than Blood's; Electron and Flutter showed less CPU activity. A zero CPU delta
means below counter resolution, not that the app never wakes. A previous run
stopped on WebKit calibration after compilation and was discarded. Calibration
now retries once in a fresh process. Run `python3 bench/check.py` for the
offline scoring and parser checks.

## Phones

See [Android](android.md) for its adb command. Both phone configs also accept
`cwd`, `source`, `edit`, `clean`, `build` per app using the desktop schema to
build and time locally before install. Leave these out for prebuilt packages.
For iPhone use a disposable **physical** device and a local Appium server with
XCUITest, provisioned WebDriverAgent and the appropriate signing team. Install
`Appium-Python-Client==6.7.12`. Use a fresh device without these bundle IDs,
signed release IPAs, same device architecture, no permission dialogs. Config
maps each of `blood`, `expo`, `vein`, `flutter` to an object like
`{"ipa":"Notes.ipa","editor":"type == 'XCUIElementTypeTextView'"}`. Confirm
the exact unique editor predicate in Appium Inspector. IPA paths resolve beside
the config. Installed apps remain on device.

```sh
python3 bench/ios.py phone.json --machine lab-iphone --udid "$UDID" --physical-disposable > phone.jsonl
```

The iOS probe measures host time through XCUITest typing, checks a unique token
in the editor and terminates between launches. It reports IPA and unpacked payload
separately. Installed size, file-cache control, process memory, CPU, scroll and
GPU require independent physical-device instrumentation and remain typed gaps.
Neither phone runner has been validated against a physical device. Do not compare
Appium time with adb time, or APK sizes with IPA sizes.

## Agent editing trials

`python3 bench/agent.py --model MODEL` emits JSONL requests, shuffled with a
fixed seed, for all six UI sources and five common tasks (Save button, default
title, search hint, editor label, and row height including virtualization
offsets). Default `--runs 3`. Electron and Tauri share UI source. This tests exact source edits only,
not general agent productivity or end-to-end UI control. Each request requires a
fresh context, no tools, one response, ≤40k total tokens and ≤90 s. Use the
same model, reasoning level, tool policy, host and budget. Never include tests
or expected answers. `--driver bench/local_model.py` runs against an existing
local Chat Completions server on port 8000 (exact model ID, temperature 0,
1,024 completion token cap). Or pass a trusted executable reading one request
from stdin, writing `{"machine":"lab","model":"MODEL","tokens":123,"turns":1,
"answer":[["file",12,"entire changed line"]]}` to stdout using actual usage.
Score is exact changed lines, order independent; no generated code executes.
Malformed answers count as failures; missing driver telemetry is a gap.

`raw/agent-edits.jsonl` records 90 independent one-turn attempts on the UI
source from `f47b3fc`. For this run the driver was six isolated agents per
batch on the same host. Each received only the task and its framework's
file contents with `1|`-style line numbers, no answers or other apps. Model
`openai/gpt-6.3-astra`, medium effort, no tools except returning the patch.
We rotated the framework order, running the same task concurrently for the six.
Token counts include the platform instructions, source, response and cached
input. Seconds are rounded from submission to completion timestamps with
one-second resolution, including scheduling. A one-second difference is not
strong evidence of a speed difference. `request_sha256` covers the structured
request before formatting. Source lengths are UTF-8 bytes, not billed tokens.
The full Blood app and UI helpers include features the fixtures lack (e.g.
per-note storage migration and recovery). This is a comparison of these
templates, not of language verbosity. No claims about multi-turn correctness
or developer productivity can be inferred.

`raw/agent-pilot.jsonl` is **one pair**, title task only, at `09e5586`.
Two isolated concurrent agents on the same VM, same model and medium reasoning,
no tool use except returning the answer. Total tokens include platform context;
elapsed wall time from batch submission to completion rounded to seconds,
including scheduling. Both passed; Blood required four lines rather than one,
more tokens and more time on this pair. This is not a ranking.

## Hosted desktop builds and a reserved Windows run

`python bench/ci.py` is the entry point for the manual desktop workflow on
fresh Windows x64 and macOS arm64 VMs. It records clean and label-change
times for the release commands, restores the original source, rebuilds, and
packages just the runtime payload with ZIP. These times include different
packaging steps and may include first dependency downloads. Do not pool with
tar.xz runs. On Mac the runner records when a window appears as `window_ms`
if actual input is unavailable; never compare that to `warm_ms`. Window-server,
screen-capture and input permissions are not changed. A VM is not a GPU result.
For macOS, the probe locates each new window, requests foreground activation,
and compares a grayscale crop of the first row to the original and filtered
states. Calibration requires at least four levels of RMS separation and a
round trip back to the original. A launch counts only after the original row,
real input, then a match within 20% of the calibrated separation to the filtered
row. Earlier exact-pixel runs frequently timed out. Per-process RSS summed over
a tree can double count shared pages; never substitute it for USS or PSS.

For Windows, extract the **outer** CI artifact into a fresh reserved folder.
Leave `blood.zip`, `electron.zip`, `tauri.zip`, and `flutter.zip` zipped.
Verify the trusted source revision and use Python 3.12 with `psutil==7.2.2`
and `mss==10.2.0`. On a dedicated unlocked desktop without other users,
run `python windows.py --reserved --revision FULL_SHA` with `windows.py`
copied beside the archives. Set `--fixture-revision OTHER_SHA` if the three
unchanged competitor apps came from a different run. It injects actual mouse and keyboard events.
The runner sets temporary and app profile paths below the working directory.
It raises only the benchmark window, checking the click target before using
a real click for activation when a background launch did not acquire focus.
It rejects loss of foreground, unverified search or unexpected input. Discard
an interrupted run, never resume its partial data. `windows.jsonl` is produced
only after all 20 shuffled rounds. The same caveats on observed scroll and
process accounting apply as above. No cache eviction or OS setting changes.
Remove the working directory after exporting the raw data.
