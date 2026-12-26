# Android arm64

Build on Linux or macOS with Blood 0.0.24, JDK 21, Python 3, zip/unzip, SDK
platform 35, build-tools 35.0.0, NDK 29.0.14206865 and platform-tools. Set
`ANDROID_HOME` (default `~/android-sdk`) and optionally `ANDROID_NDK_HOME`.
No Gradle project is involved. Target: Android 9+, arm64-v8a, Vulkan 1.1.

```sh
tools/build android dev examples/notes
adb install -r ".$(<tools/name)/android/dev/notes/view.apk"
```

`app.json` supplies `id` (Android application ID), `name` (launcher label),
`namespace` (Blood package) and optional `icon` (PNG). The Java entry point
stays `app.notes.Main`; start a custom app with `adb shell am start -n
your.application.id/app.notes.Main`. The dev signing key persists at
`~/.android/debug.keystore` (override with `ANDROID_DEBUG_KEYSTORE`).

For `tools/build android release examples/notes` supply `ANDROID_KEYSTORE`
(absolute path), `ANDROID_KEY_ALIAS` and `ANDROID_STORE_PASSWORD` via the
environment; add `ANDROID_KEY_PASSWORD` if different. The result is
`.<slug>/android/release/notes/view.apk`. The build verifies the signature,
16 KiB zip alignment, manifest and absence of the instrumentation and bridge
markers. It never signs a release with the default debug key. Different
signers cannot update the same installed app.

## Control and checks

Use a disposable, unlocked emulator with arm64 support and working Vulkan.
Set `ANDROID_SERIAL` if more than one device is connected. Run
`hosts/android/check` from the repository to rebuild, install, type, save,
force-stop, reopen, activate via accessibility, navigate Back, type Korean,
rotate and switch appearance. The check temporarily changes emulator rotation
and night mode. `tools/build android dev hosts/android/form` builds a separate
three-editor form: type `one`, `two`, `三`, then press Check fields.

`agent/ui.py ui tests/notes.json --on android` launches instrumentation via
adb. Use one agent session per device and app. It installs the dev APK,
force-stops the package, and uses a private cache sandbox per trace, preserved
only across that trace's reopens. Test documents may remain in app cache.
`run-as` delivers the ephemeral token and requests through private files, not
an exported component or network listener. The instrumentation enables Android
accessibility, reads semantic frames on BloodView's owner thread, injects
touch, commits text through the focused EditText and performs ACTION_CLICK.
Screenshots capture the device display; use test data only.

`tools/cli dev --target android` keeps a single sandbox for that watch
session. After a successful rebuild, the CLI requests an app snapshot before
stopping the old instrumentation. The replacement APK receives the same
sandbox and a one-shot draft of at most 65,536 bytes, passed through
`run-as` rather than command-line arguments. A failed compile leaves the
old app running; a failed install is a separate device error.

Run `hosts/android/check-watch` separately on a disposable, unlocked
emulator to test the real CLI loop. It installs a uniquely named counter,
taps it before and after a deliberate syntax error, and verifies that both
processes survive the failure. Repair must replace both processes and
restore both taps. The counter writes a diagnostic for the test to read but
never loads it; only the draft can restore the count. The test uninstalls
its own package and removes its temporary session on exit.

## Layout

The activity resizes the single BloodView around the union of system bars,
cutouts and the IME. Keep primary actions outside `v.scroll`; the surface
reveals a focused field inside its scrolling ancestor on focus or resize.
`Env.height` is usable height in dp. Configure each editor with a full
descriptor path. A single document editor fills the available height;
multiple editors have 144 dp rows and use `.Host(.Field(index, edit))`.
Android 14+ supplies predictive Back progress where enabled by the OS;
cancel restores the view, commit dispatches Back if the app can consume it.
The host applies font scale to the editor; app-authored typography must
consume `Env.text_scale` separately. OS recreation still requires an app
snapshot within the framework limit; transient IME composition is not saved.
