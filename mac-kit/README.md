# Messages · macOS arm64 · v0.1.4

In this directory, with the installed cua-driver host already running and permitted, run:

```sh
python3 compare.py
```

Use native arm64 Python 3.9+ with its standard library. No setup or network fetches. The script verifies SHA-256 and the ad hoc signatures, joins the four `electron.zip.a`–`.d` transport parts and unpacks all apps into a fresh temporary directory here. It leaves `results.json`. Move any previous result first. Expect about eleven minutes. Let the Mac stay awake. No input, foreground fallback, clipboard or desktop capture. An app may appear briefly **behind** the current app before the driver can move it to the private display. If a required permission, background state, window check or process is missing, stop; do not grant anything or bring an app forward mid-run.

One unmeasured warm-up per app, then eight rounds, rotating the first app one step each round. Every accepted row is retained. A failed run has no final `summary`; do not quote a partial run. The runner ends only its own session, terminates only bundles extracted here and removes its temporary files and newly created app profiles. Reserved app data that already exists stops the run before launch.

* Fresh background launch via `launch_app`, activation suppression required, on-screen 820×580 on the session's 1440×900 virtual display. All four draw beneath the title bar. Check a window-only image for painted sidebar and conversation, then discard it. Default Alex Chen, 20 messages, not the 10,000-message chat. No launch time or interaction metrics.
* Memory: summed macOS physical footprint (`proc_pid_rusage`, decimal MB) 3 s after paint validation. Idle: delta of user + kernel Mach ticks converted with `mach_timebase_info`, as percent of one core over 5 s starting at least 10 s after paint validation. Verify session placement and check focus after the sample. The display is virtual, not native Retina.
* Include descendants, own-bundle processes and WebKit XPC services matching responsible PID and process birth. Require Chromium helpers and WebKit WebContent, Networking and GPU on hardware. `results.json` includes per-process data. A changed process set invalidates the run. Summaries are median, minimum and maximum; no outlier removal.
* Sizes: actual identical `ditto -c -k --sequesterRsrc --keepParent` ZIP procedure and sum of regular files inside each `.app` (bytes, symlinks not double counted). Not an installer, notarized download, or disk-block allocation. Tauri uses OS WebKit, excluded; Electron and Flutter ship their engines.

Source: [v0.1.4](https://github.com/moinulmoin/oneg/tree/9d3b32e149e65d80155e16d595387595476f2612), GitHub-hosted macOS 15 arm64. Both generation steps ran from the reference dataset; no benchmark app logic changes. Each uses a distinct comparison bundle identifier and the same Tauri Messages icon. The host strips local/debug symbols, signs inside out and checks every Mach-O for arm64 only. `build.json` records the original release sizes, selected variants, final sizes and binary audit.

* ONeg: Blood 0.0.24, `tools/build macos release examples/messages`, `--opt z`, no agent.
* Tauri 2.13.1: production custom protocol, locked Cargo, release app bundle, 1 codegen unit, LTO, panic abort and strip. Compare [documented size settings](https://v2.tauri.app/concept/size/) (`s`) with the tag's `z`, take the smaller ZIP.
* Electron 45.8.2, Packager 20.3.1: native arm64 production distribution, [ASAR](https://www.electronjs.org/docs/latest/tutorial/application-distribution), dev dependencies pruned. The `production` variant excludes the entire dev-only node_modules tree (including its hidden npm lockfile), reserves a clean product profile and keeps English Chromium locale packs for the English app. The Electron and Chromium licenses ship inside the ZIP. No renderer switches or sandbox changes.
* Flutter 3.50.4, Dart 3.14.4: native arm64 SDK and `FLUTTER_MACOS_ARM64_ONLY=true`, release AOT. `split` uses [separate debug symbols](https://docs.flutter.dev/perf/app-size), outside the app. The final package strips the Swift host too, drops Xcode's local debugger entitlement, retains the app sandbox and replaces the template's icon-only asset catalog with the shared icon.

Build runs: [release variants](https://github.com/moinulmoin/oneg/actions/runs/52358386526), [Tauri s](https://github.com/moinulmoin/oneg/actions/runs/52358683186). Hosted smoke results are for validation only, not comparisons.
