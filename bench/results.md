# Notes measurements, not framework rankings

`blood` identifies Hemo in the raw files. Dashes mean unmeasured. Best
observed values below are descriptive, not significance tests. **No row is
cleared for a general performance claim.** Package byte counts are reproducible
facts about the identified archives only, not full installation requirements.

## Windows desktop

[Raw samples](raw/windows.jsonl) · one reserved AMD Radeon laptop, no
system changes. Hemo `c465588` (`--opt z`), three unchanged fixtures
`d9e227a`. All 80 timed launches and their 80 immediately preceding primes
verified the first result changing after typing `9`. Twenty rounds, shuffled
within each round, seed 42. Times include process creation, window activation,
input and pixel observation. No cold-cache eviction or GPU allocation counter.

| Measurement | Hemo | Tauri | Electron | Flutter | Lowest observed |
|---|---:|---:|---:|---:|---|
| Warm median ms | 242.3 | 652.1 | 545.8 | 1208.8 | Hemo |
| Warm p95 ms | 250.7 | 689.9 | 599.9 | 1307.0 | Hemo |
| ZIP bytes | 739831 | 1129616 | 158522178 | 11487799 | Hemo |
| Unpacked bytes | 1757696 | 2727936 | 375018437 | 27593848 | Hemo |
| Private bytes, MiB | 137.1 | 158.6 | 180.9 | 107.6 | Flutter |
| CPU, % of one core | 0 | 0.312 | 0.624 | 0 | Hemo / Flutter |
| Visible change median ms | 16.68 | 16.77 | 16.73 | 16.64 | Flutter |
| Visible change p95 ms | 17.18 | 50.03 | 49.94 | 17.18 | Hemo / Flutter rounded |

Tauri package sizes use the release profile's `opt-level = "z"` and replace
an earlier `1,618,309` ZIP / `4,256,768` unpacked build without that setting,
which is what [raw/windows.jsonl](raw/windows.jsonl) records. Tauri's other
rows in this table were measured on that earlier build and were not rerun. On
the same hosted Windows runner, `opt-level = "s"` gave `1,279,114` ZIP /
`3,140,096` unpacked, and the default build gave `1,618,310` ZIP / `4,256,768`
unpacked.

One idle sample after 30 seconds; zero CPU means below counter resolution.
Private committed memory is not resident memory. One two-second scroll trace
per app; polling changed pixels cannot resolve small frame-time differences.
Power and background activity were not independently controlled. System
components such as WebView2 are excluded from the ZIPs. Expo and Vein are
phone fixtures, not entries in this desktop run.

### Windows fairness audit

* All three measured rival ZIP SHA-256 hashes in [raw/windows.jsonl](raw/windows.jsonl) match the [Windows build
  job](https://github.com/moinulmoin/hemo/actions/runs/52011687967/job/160815318209)
  artifacts. Flutter used `flutter build windows --release` (x64 `Release`,
  AOT `data/app.so`); Tauri used locked `cargo build --release` (optimized with
  LTO, default `opt-level = 3` at that revision; the current `Cargo.toml` sets
  `"z"` and the package rows above use that size-probe build); Electron
  packaged the win32-x64 production runtime with ASAR.
  None used a debug server. Hemo used [this release build](https://github.com/moinulmoin/hemo/actions/runs/52012377227).
* Extraction, profile directory creation, calibration sleeps, priming and
  teardown are outside each timed interval. All four reuse per-app local
  profiles, including WebView2 and Chromium data. Flutter directly constructs
  a directory instead of asking the platform for one; Tauri joins a local
  path. Neither copies a profile or adds a startup timer. App-specific file
  checks, engine initialization and any crash recovery after forced exits are
  **inside** the interval. No default-profile control was run on the laptop.
  See the separate hosted control below.
* [One probe](windows.py) starts just before spawn, polls for a visible window
  (5 ms sleep), activates it if necessary, waits for the calibrated initial
  row, clicks Search, types `9` once and waits for the exact filtered crop
  (2 ms sleep between polls). The logical crop is 135 × 24 for all apps at
  layout-specific offsets. No app-specific delay or one-second retry. Flutter
  filters synchronously and builds visible rows lazily; both web fixtures
  rebuild matching DOM rows synchronously. No fixture debounces search.
* Identical rules do **not** guarantee identical overhead. Focus, scheduling,
  capture and pixel settling can differ. Only total times were saved, so the
  1,209 ms Flutter and 652 ms Tauri medians cannot be attributed separately
  to startup, input processing or observation. These are fixture-level
  end-to-end measurements, not time to first frame or intrinsic engine costs.

### Windows Server 2025 hosted control (VM only)

[Run](https://github.com/moinulmoin/hemo/actions/runs/52020868134) at
`dec33ab` · [raw data](raw/windows-control.jsonl). Ten shuffled pairs per
app, each mode primed immediately before measurement. Default uses normal
OS data and temporary paths; portable redirects them as in the laptop run.
Both use the same local executable and working directory per app. All 80
timed searches verified. The first Tauri default calibration did not restore
the initial row; a fresh calibration succeeded before timing. An [earlier
run](raw/windows-control-first.jsonl) without calibration retries missed that
mode entirely. It is retained separately and not pooled.

| Warm ms | Default median | Portable median | Median paired portable − default | Portable slower |
|---|---:|---:|---:|---:|
| Hemo | 307.2 | 315.7 | −3.7 | 5/10 |
| Tauri | 554.7 | 562.9 | −4.1 | 4/10 |
| Electron | 344.4 | 326.8 | −14.0 | 2/10 |
| Flutter | 764.0 | 802.7 | +4.2 | 6/10 |

Differences are calculated within pairs before taking the median. Neither
Flutter nor Tauri shows a consistent large portable-path penalty on this VM.
This does not prove zero overhead on a different machine.

| Stage medians, ms | Window | Activation | Initial row | First change | Further settling | Input to exact result |
|---|---:|---:|---:|---:|---:|---:|
| Hemo default | 45.1 | 111.0 | 32.5 | 109.3 | 0.0 | 109.3 |
| Hemo portable | 46.2 | 136.9 | 32.0 | 101.7 | 0.0 | 101.7 |
| Tauri default | 23.6 | 28.8 | 436.5 | 74.6 | 0.0 | 74.6 |
| Tauri portable | 24.8 | 27.5 | 436.7 | 76.1 | 0.0 | 76.1 |
| Electron default | 109.8 | 27.9 | 133.8 | 70.7 | 0.0 | 70.7 |
| Electron portable | 111.9 | 21.3 | 124.7 | 65.1 | 0.0 | 65.1 |
| Flutter default | 446.4 | 1.7 | 49.4 | 162.2 | 137.6 | 267.6 |
| Flutter portable | 435.9 | 1.6 | 51.1 | 130.7 | 170.5 | 317.0 |

Window is spawn to a visible client; activation includes raising and checking
focus. Initial row ends when the original pixels match. First change is from
the search action to **any** changed pixels, not necessarily legible results.
Further settling is the remainder until the exact filtered crop matches.
The last column includes both; separate medians need not add. Zero rounded
settling means the same capture generally met both conditions. Flutter took
longer to meet the exact-pixel test after motion began. Tauri spent most of
its interval waiting for the original list after activation. Hemo spent
substantial time acquiring focus. The common check does not impose equal
delay; do not subtract these VM observations from the laptop results.

Separate [Windows VM builds](raw/windows-build.jsonl), all `d9e227a`
before Hemo size optimization, one observation each:

| Seconds | Hemo | Tauri | Electron | Flutter | Lowest observed |
|---|---:|---:|---:|---:|---|
| Clean | 54.15 | 212.90 | 10.09 | 68.72 | Electron |
| Label edit | 18.80 | 80.95 | 8.63 | 29.82 | Electron |

Electron packages an existing engine; these are not equal compilation tasks.

## macOS 15 arm64 virtual machine

[Raw samples](raw/macos.jsonl) · [hosted run](https://github.com/moinulmoin/hemo/actions/runs/52015284162)
at `4e40619`. All four apps verified 20/20 filtered results. One Hemo and
three Tauri timed launches needed a second input attempt within the same
process; elapsed times include those waits. This uses a calibrated grayscale
threshold rather than exact pixels. Do not pool with Windows or draw physical
Mac conclusions. Earlier exact-pixel probes timed out and are excluded.

| Measurement | Hemo | Tauri | Electron | Flutter | Lowest observed |
|---|---:|---:|---:|---:|---|
| Warm median ms | 395.7 | 2146.6 | 696.0 | 500.3 | Hemo |
| Warm p95 ms | 524.7 | 3064.4 | 812.0 | 661.1 | Hemo |
| ZIP bytes | 671041 | 1192561 | 120323986 | 17170891 | Hemo |
| Unpacked bytes | 1367306 | 2334000 | 265117316 | 42221127 | Hemo |
| Clean build s | 27.85 | 158.88 | 2.78 | 97.73 | Electron |
| Label edit s | 16.25 | 76.59 | 2.24 | 53.57 | Electron |
| Visible change median ms | 16.81 | 17.41 | 16.14 | 17.09 | Electron |
| Visible change p95 ms | 27.99 | 29.95 | 31.56 | 31.34 | Hemo |
| CPU, % of one core | 0.153 | — | 1.080 | 0.366 | Incomplete |
| Sum of RSS, bytes | 86851584 | — | 341884928 | 111116288 | Incomplete |

Tauri package sizes use `opt-level = "z"` and replace an earlier `1,532,608`
ZIP / `3,842,768` unpacked build without that setting, which
[raw/macos.jsonl](raw/macos.jsonl) records. Tauri's timing and memory rows in
this table were measured on that earlier build and were not rerun. On the same
hosted macOS runner, `opt-level = "s"` gave `1,293,561` ZIP / `3,102,896`
unpacked, and the default build gave `1,532,609` ZIP / `3,842,768` unpacked.

WebKit helper accounting was unavailable. Only Flutter exposed unique memory;
RSS double-counts shared pages. No cold-cache or GPU memory data.

## Source edits

[Raw responses scored](raw/agent-edits.jsonl) · five tasks × three runs
per fixture, same model and budget. No phone runtime numbers inferred.

| Measurement | Hemo | Tauri | Electron | Flutter | Expo | Vein | Best observed |
|---|---:|---:|---:|---:|---:|---:|---|
| Single-turn passes / 15 | 15 | 15 | 15 | 15 | 15 | 15 | All |
| Median total tokens | 23256 | 15914 | 15913 | 16103 | 16186 | 16105 | Electron |
| Median seconds | 6 | 5 | 5 | 5 | 6 | 6 | Tauri / Electron / Flutter |

Hemo provided 25,722 source bytes including UI helpers, migration and restore
logic versus Flutter's 5,490 and the web fixtures' 4,080. Its default title
prefix edit touched four locations. This measures whole-template context and
exact line replacement, not agent productivity. The web fixtures share source;
one-token and one-second differences are not meaningful.

### Repeat after CLI lookup and documentation integration

[90 fresh attempts](raw/agent-repeat.jsonl), revision `0c474c7`, same
task order, model, budget and scoring. All six again passed 15/15.

| Measurement | Hemo | Tauri | Electron | Flutter | Expo | Vein | Best observed |
|---|---:|---:|---:|---:|---:|---:|---|
| Median total tokens | 23256 | 15914 | 15913 | 16134 | 16186 | 16105 | Electron |
| Median seconds | 6 | 6 | 6 | 6 | 6 | 7 | Five-way tie |

The new `ui source` lookup and guides are outside this no-tools protocol.
Hemo's 15 request hashes were unchanged, including the four title branches;
there was no reduction in median context cost. Only Flutter's requests
changed, due to portable-path handling. This repeat cannot measure a workflow
that uses lookup to avoid reading whole files.

## Shell-agent pilot (not part of the full set)

[Frozen protocol](workflow/README.md) · [raw data](raw/workflow-pilot.jsonl).
One new medium-effort agent per framework worked from the symptom alone on
Linux with a shell, a warmed project and its own X display. All four agents
ran the app, repaired filtered selection and demonstrated it. The independent
grader passed unmodified controls, rejected all four seeded defects, then
passed all four rebuilt candidates on fresh profiles. It selected two
filtered results, edited one, saved, killed and reopened the application,
then checked both bodies using the unfiltered list.

| One selection task | Hemo | Tauri | Electron | Flutter |
|---|---:|---:|---:|---:|
| Pass | 1/1 | 1/1 | 1/1 | 1/1 |
| Total tokens including cached context | 706187 | 414321 | 295844 | 492517 |
| Model turns | 23 | 20 | 15 | 23 |
| Seconds to first final report | 168 | 173 | 105 | 153 |
| Metered agent USD | 0.68 | 0.35 | 0.27 | 0.48 |

The pilot excludes post-run display cleanup, preparation and grading from
agent usage. It cost $1.78 metered, $0 charged. A simple 15× extrapolation
is $26.70 metered for 60 new attempts, not a cost ceiling. This one defect
does not establish a ranking. Hemo used a standalone build because its
development binary exits without an authenticated control channel. Its
agent also ran headless recording and replay. Actual agent choices, build
times and repeated context all contribute to the totals.
