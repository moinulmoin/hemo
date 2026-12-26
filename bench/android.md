# Android Notes benchmark

Use **only a disposable physical phone** with USB debugging authorized, owner profile
active, screen unlocked and kept awake, fixed orientation, stable refresh rate and
the same keyboard, font scale and power conditions across apps. No emulator, hosted
device booking, publishing or uploads. The operator attests to physical hardware;
the script also rejects common emulator fingerprints, not a proof of hardware.

Install Python 3.11+ and recent Android platform-tools (`adb` on PATH). Supply
signed, standalone, non-debuggable **release** APKs of the same Notes fixture,
same ABI, no dev servers, no first-run dialogs. Confirm release optimization and
record framework versions, shared dependencies and build settings separately;
package flags cannot prove optimization. All packages must be absent at start.
The script installs the APKs, **clears their app data repeatedly**, injects input
and force-stops them. It leaves them installed. Reset the disposable phone before
repeating. Do not use a phone with private data.

## Run

Create `phone.json` with paths relative to that JSON file. Keys pass through as
`app`; substitute actual package/activity pairs and screen pixels. `editor` taps
inside the initial blank note, `notes` returns from that editor to the list, and
`swipe` is `[startX, startY, endX, endY]`. Ensure a fresh install seeds enough
distinctly named rows to scroll. `layer_contains` (default `BLAST`) should select
exactly one **content-producing** layer under `adb -s SERIAL shell dumpsys
SurfaceFlinger --list` while the list is open. Prefer the actual SurfaceView for
apps that render into one, not the window decoration.

```json
{
  "blood":   {"apk":"blood.apk",   "activity":"org.example.blood/.MainActivity",   "editor":[400,480], "notes":[90,150], "swipe":[500,1700,500,400], "layer_contains":"SurfaceView"},
  "expo":    {"apk":"expo.apk",    "activity":"org.example.expo/.MainActivity",    "editor":[400,480], "notes":[90,150], "swipe":[500,1700,500,400]},
  "vein":    {"apk":"vein.apk",    "activity":"org.example.vein/.MainActivity",    "editor":[400,480], "notes":[90,150], "swipe":[500,1700,500,400]},
  "flutter": {"apk":"flutter.apk", "activity":"org.example.flutter/.MainActivity", "editor":[400,480], "notes":[90,150], "swipe":[500,1700,500,400], "layer_contains":"SurfaceView"}
}
```

```sh
python3 bench/android.py phone.json --serial SERIAL --machine lab-phone-01 \
  --physical-disposable --seed 42 > android.jsonl
```

Only if the existing adb shell is already authorized to evict the **whole phone’s**
file cache, add `--drop-caches`. No privilege escalation is attempted. Otherwise
each cold slot records `cache_unavailable`, never a force-stop mislabeled cold.

## Reading the raw data

Each of 20 rounds shuffles all app × cache-mode pairs. `order` is the global slot,
`trial` the round. Rows include APK SHA-256, build fingerprint, seed and
`publishable:false`. A missing measurement is `value:null` with `error.code` and
`error.message`. Setup failures and inability to force-stop abort the command;
discard partial files on nonzero exit. Review all errors before comparing anything.

- `download_bytes` is the supplied APK, not a store delta. `installed_bytes` is
  allocated bytes (`du -sk` × 1024) in the package code directory immediately after
  install, excluding app data, external compilation caches and shared runtimes.
  Unreadable code directories are gaps. GPU attribution is unavailable. Build
  timings require local build commands as described in [README.md](README.md).
- `warm_ms` and `cold_ms` both start **new processes** after clearing data,
  priming the app once, checking its hierarchy and force-stopping. Cold also runs
  `sync` and drops filesystem caches before measurement. Time runs on the host
  from before `am start` to completion of the tap and unique text injection whose
  token is subsequently found in the app's accessibility tree. This is an
  **input-probe upper bound**, not first frame or exact readiness. It includes
  adb transport, and on retry includes earlier UI Automator checks (`attempts`,
  up to four). No visible token means no latency, not a fallback to launch time.
- Each warm slot also gets a separate fresh launch without typing. After five
  seconds `idle_pss_bytes` sums package `dumpsys meminfo` totals by PID, checking
  the main UID and package-named processes against `ps`. Android may not attribute
  isolated helpers to a package; audit the process map before treating a total as
  complete. `idle_cpu_pct` uses user + system tick deltas from those processes
  over five seconds, one core = 100%. Process churn or restricted `/proc` can
  prevent measurement.
- `scroll_frame_ms` is one interval between consecutive actual SurfaceFlinger
  presentation timestamps during a 600 ms list swipe. The script clears the
  selected layer's history first and checks that visible row labels changed.
  This is not render CPU time. An ambiguous layer, absent timestamps, static
  labels or lack of accessibility support can yield a gap. Inspect the chosen
  layer and list visually before a comparison.
