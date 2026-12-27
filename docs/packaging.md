# Packaging a native app

From the app directory, `oneg build --target all --dev` builds for each
OS supported by this host and its installed SDKs. No device is required.
Drop `--dev` for releases; Android then requires `ANDROID_KEYSTORE`,
`ANDROID_KEY_ALIAS` and `ANDROID_STORE_PASSWORD`. Keep signing keys private.
Missing tools, signing inputs and unsupported hosts are reported as skipped.
A compiler or packaging error fails the command without stopping the other
targets. With `--json`, inspect each entry in `targets`, even on success.
Use `build --target linux --package` separately for the AppImage.

Verify the app.json name, namespace, ID and any icon first. Run the CLI's
`doctor --target TARGET`, then `check --app .` and `build --app . --target TARGET`.
On Linux add `--package` for the AppImage; a plain build is the executable.
Use the normal release build on other hosts. `--dev` is for control and
testing only, not packaging.
Use the reported artifact path, not a stale file under the generated directory.
Never ship a dev build, debug signing key, control token or test data.

Choose the build host before chasing toolchain errors:

| Target | Build host | Check before distribution |
| --- | --- | --- |
| linux | Linux x64 | AppImage dependencies, GPU driver, clean-machine launch |
| windows | Windows x64, or Linux/macOS with XWIN | unsigned installer and portable exe; review Microsoft terms yourself |
| macos | Apple Silicon Mac | disk image and signing identity |
| ios | Mac with Xcode | simulator app is not a signed device IPA; team required |
| android | Linux or Mac with SDK, NDK and JDK | arm64 APK, release key and Vulkan device |

These are distribution checks, not a promise that every package or signing
mode is available. Report Unsupported or missing credentials explicitly.
Install on the target, edit, save, force-quit, reopen and verify the bytes.
Check orientation or resize, non-Latin input, Back and accessibility there.
