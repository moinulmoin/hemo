# Notes v2 — isolated Linux workflow

[60 measured attempts, results and limitations](results.md) · [Raw rows](attempts.jsonl)

[Behavior](SPEC.md) was written before the app changes. [Tasks](tasks.json)
and verifier were frozen at `fb582e9`; the [execution rules](RULES.md)
include the pre-run deployment amendment at `4e7cd92`, against Hemo main
`c791316a56850bbd05e6fdeedd69cd1de52bd02f`. This is not the v1 fixture:
the larger shipping Notes sample does much more. Do not combine results.

## Control results, not agent scores

[89 observations](controls.jsonl) for 84 distinct cases. Final disposition
on each of Hemo, Tauri, Electron and Flutter: baseline passed; all five
references and all five different correct edits passed; all five untouched
and all five subtly wrong edits failed at the required behavioral check.
That includes the badge and localStorage alternatives on **both** web apps.
The Hemo private-kit edit passed, and the separate original still rejected
the layout change and passed selection. Checked separate SDK file identities
and actual saved objects containing only 1,000 strings under `bodies` on
all four. These controls preceded the measured run.

Keep the initial rows: these development controls ran across frameworks
in parallel. Window lookup failed once each in Electron alternate priority
and Flutter reference layout. Both passed a separate replay; the reason
for the lookup failures was not isolated. Tauri's intentionally wrong
save-on-input probe restored `Oa` rather than `Birch` twice (also `Oa` on
disk), so the app was rejected correctly but the probe missed its exact
`Oak` expectation. At `796a620` only the **wrong web probe** was debounced
to let the last edit finish; reran both affected cells. Both restored `Oak`
and failed as intended. No task, grading threshold, good implementation
or rule changed. For each app/task/control take the last recorded phase,
not a count of all lines. Use serial execution for independent confirmation.

## Scope and remaining asymmetries

The starting file for **every** app is absent on first launch and, after
Save, is a JSON object with just `bodies`: 1,000 strings in stable order.
No schema version, flags, legacy branch or migration helper. Encoders,
type checking and handling missing optional fields still differ by language.
All four save the whole book. Electron and Tauri retain atomic write,
sync and portable-profile wiring; Flutter retains rename, portable wiring
and PopScope. Hemo provides durable writes and profile handling in the SDK.
This costs extra rival app source; removing those safety features would not
represent these apps. Hemo follows system color scheme; the others use dark.

| Authored tokens | App | App plus used local UI kit |
|---|---:|---:|
| Hemo | 1,531 | 2,794 |
| Tauri | 1,663 | 1,663 |
| Electron | 1,531 | 1,531 |
| Flutter | 1,201 | 1,201 |

[Per-file counts](sizes.jsonl). `o200k_base`, whole pristine files encoded
separately including whitespace, not model billing. Includes HTML/CSS and
hand-authored host/build source; excludes metadata, generated runners, docs,
assets, dependencies and SDKs. Second column adds theme.blood and the five
directly used Paper declarations (signature through closing brace and LF).
The other projects have no separate first-party sample kit; web styling is
already counted. This sensitivity check is **not** a transitive count of
Flutter Material or any framework's internals. Hemo has the largest second
count. Its stock row height is inside Paper, and the custom breakpoint
needs a width query not covered by its usual size-class guidance.

Each agent gets its own framework's official installed API source or
declarations, inline examples, standard generated guidance and normal tools.
No extra worked app, evaluator docs or task hints. Hemo's `new` runs against
a private allowlisted archive; remove examples/ and docs/notes.md before
handoff. Some stock pointers to that removed example no longer resolve.
Flutter gets both SDK and resolved `material_ui` API, without the top-level
example gallery. Cargo registry sources and pub packages can contain their
own generic examples. Electron uses its installed declarations. Hemo's
AGENTS.md, skill, offline guides, list advice and semantic UI driver remain:
these probably help Hemo. Removing its worked Notes may hurt it relative
to normal use. No assumption that these effects cancel.

## Reproducing the controls

Ubuntu 24.04, 1× software graphics, Xvfb/xauth, Openbox, D-Bus, xdotool,
xclip, ImageMagick 6, English Tesseract 5.3.4, Python 3.12 with Pillow 10.2.
Install repo Linux prerequisites and Blood 0.0.24 under `~/.blood`, Node
24.22.3, Flutter stable 3.50.4 and Cargo 1.99.0. Use clean distribution
copies without private files. Warm locked Cargo and pub packages and the
Hemo runtime archive; npm may download Electron during staging. Allow disk
for two complete SDKs per framework. From this directory:

```sh
set -eu
work=$(mktemp -d)
for app in hemo tauri electron flutter; do
  python3 controls.py "$app" "$work" baseline --side positive
  python3 controls.py "$app" "$work"
done
uv run --with tiktoken==0.14.0 python size.py "$work"
```

Use new roots for a full gate. Controls alone reuse a baseline and a scratch
build per app, restoring every modified source and kit file between probes.
These are never trial roots. `reference.py` and `probes.py` are evaluator
inputs only. Compare the four cases for every app and task:

* `positive`: reference implementation (pristine app for selection).
* `negative`: untouched trial (seeded visible-index bug for selection).
* `alternate`: a different valid implementation, including web red badges,
  localStorage flags, alternative layout sizing and editing private Paper.
* `wrong`: duplicate-title lookup, selected-only urgency, tall desktop rows
  only, last-reviewed ID only, or autosave without the shortcut.

Require all correct cases to pass, incorrect ones to fail at the intended
assertion and every baseline to pass. A missing window, tool crash, lost
input or OCR ambiguity is not a successful negative. The grader tests
actual windows, exact clipboard contents and persistence, not agent claims.
It normalizes single-row crops and uses a second channel separation for
colored urgency. Visual checks are fallible; the blind rubric governs
equivalent appearances. Migration allows storage flush and normal close;
shortcut deliberately kills the process.

## Worker provisioning

Unmeasured deployment smoke: one fresh **Medium** worker (2 CPUs, 8 GiB)
with an explicit empty repository list had an empty workspace. Shared
platform folders were present. Installed the prerequisites below, then
transferred the four pristine prebuilds one at a time, removing each before
the next. This reuse was for deployment testing **only**. All four
`start build` commands succeeded and each app exposed a visible Notes window
on Xvfb. Electron has no build step. This tests warm rebuild and launch,
not cold compiler memory limits or agent scores. The first Hemo build found
missing IBus headers and WGPU; installation and staging now cover both.
The command audit matched 18 calls to results including failed setup checks.
Its review flags are prompts for human inspection, not verdicts.

On a disposable Ubuntu 24.04 worker with the standard base tools, install
the same dependencies for all four frameworks before handing off:

```sh
sudo apt-get update -qq
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  clang-19 lld-19 patchelf pkg-config libcurl4-openssl-dev libwayland-dev \
  wayland-protocols libxcb1-dev 'libxcb-*-dev' libxkbcommon-dev libxkbcommon-x11-dev \
  libfreetype-dev libharfbuzz-dev libfontconfig-dev libgtk-3-dev libwebkit2gtk-4.1-dev \
  libayatana-appindicator3-dev librsvg2-dev libvulkan1 mesa-vulkan-drivers ninja-build \
  cmake clang xdotool tesseract-ocr imagemagick libsecret-1-dev libibus-1.0-dev \
  python3-pyatspi at-spi2-core xvfb xauth openbox xclip dbus-x11 zstd
```

On an off-worker staging machine use a **new**, empty destination each time:

```sh
trial=/tmp/notes-trial-000
python3 prepare.py hemo selection "$trial"
"$trial/start" build
```

Transfer only that directory, preserving absolute path and internal links,
to a fresh worker satisfying RULES.md. `prepare.py` creates a private home,
SDK and project. Hemo gets a pinned archive and Blood copy; Flutter its
own SDK and pub cache; Tauri its own Cargo registry and Rust toolchains;
Electron a private Node binary and npm-installed Electron SDK/runtime.
They use base OS libraries and compilers. Copy the Hemo WGPU runtime from
`WGPU_PREFIX` (default `/usr/local`) at staging time. Do not expose the
staging checkout, controls or other trials. Check mounts and workspace
before every handoff. For the platform-mount exception, follow the
contamination rules in RULES.md; do not modify the task prompt.

Start the agent display from outside its project (`bash display.sh "$trial"`
using only the display helper on that worker); wait for `display`, send
only `prompt`, then `touch "$trial/stop"` on completion. Transfer edits
and events, including `commands.private`, back to the off-worker evaluator.
Stop the worker immediately. Run `python3 audit.py "$trial"` and inspect
every command privately; do not publish this file. Run
`python3 telemetry.py "$trial/events.jsonl"` there. The synchronous shell wrapper counts calls
by self-declared category and combined stdout/stderr UTF-8 bytes returned
after truncation to first/last 8,000 bytes plus marker. Compound commands
count once. Direct tools can bypass it: report missing/incomplete telemetry,
not platform totals. **No build-wait statistic**; alternate SDK build
paths were not logged consistently.

Rebuild independently and grade on a fresh display as specified in RULES.md:

```sh
"$trial/start" build
EVIDENCE="$work/failure.png" GRADE=1 xvfb-run -a -s '-screen 0 1100x760x24' \
  dbus-run-session -- bash -c \
  'openbox >/dev/null 2>&1 & python3 verify.py hemo selection "$1"' check "$trial"
```

For migration append `--baseline` and a separate pristine same-app root
to the verifier command. Never run it against personal files: it replaces
the disposable profile. Recheck the gate after environment changes.
