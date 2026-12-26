# Apple hosts

Use Apple Silicon, macOS 15 or later, Xcode with the iOS SDK and a simulator
runtime, Python 3, and Blood 0.0.24. Run from the repository root:

```sh
hosts/macos/check
xcrun simctl list devices available
export APP_SIMULATOR=<booted-device-UDID>
hosts/ios/check
```

The checks build Notes, run the shared UI trace, package release apps and
verify artifacts. The simulator check installs and launches the dev app on
the selected simulator (default `booted`). Use a dedicated test simulator.
To build another app, run `tools/build ios dev path/to/app` or
`tools/build macos release path/to/app`. `app.json` accepts an optional local
PNG icon; use an opaque square 1024-pixel image. The generated package paths
are available by sourcing `.$(<tools/name)/<target>/<mode>/app.env` in Bash.

* Both targets produce `$APP_DEST/$APP_NAME.app` (macOS or arm64 Simulator).
  Release macOS also produces an ad-hoc-signed app inside a `.dmg` with an
  Applications shortcut. This is not notarized or Developer ID distribution.
* Release iOS also builds an arm64 `iphoneos` executable and `.xcarchive` with
  `Products/Applications/$APP_NAME.app`. No team, provisioning profile, device
  signature or exported IPA is included. Supply a unique ID, distribution
  artwork, entitlements, team and profile before signing for hardware.
* Each native field matches a manifest path, a session and a replacement
  revision. Use `replace_editor` to switch content; changing value without
  bumping the generation does not reset an in-flight native edit. One window
  or scene per process. UITextView/NSTextView are not WebViews. Host
  snapshots are bounded UI drafts on pause, not document commits; an
  active process killed without a pause can recover only saved data.
* Dev adapters receive a private stdin token and exchange local files with
  their own process or simulator app container. Use disposable fixtures.
  Mac taps post AppKit mouse events. Simulator taps use the Blood surface's
  UIKit down/up bridge or UITextView hit testing, not OS-wide touch injection.
  Accessibility activation uses the system action. Native editor `end` and
  `left` are supported; the single-line search adapter supports typing only.
  The release app does not compile the dev adapter.

`patches/apple/native-ax.patch` suppresses the duplicate Blood accessibility
element when an editable NSTextView is present. Related upstream multiline
tracking: [anomalyco/blood#3952](https://github.com/anomalyco/blood/issues/3952);
no dedicated AppKit AX issue is known. Checksum in `patches/SHA256SUMS`.
Remove it when upstream supports substituting native accessibility children
for platform fields. The renderer is unchanged.
