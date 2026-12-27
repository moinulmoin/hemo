# Dev: run an app and reload changes

From the directory with app.json, run `doctor --target TARGET` first.
Use the installed CLI for each command. Keep the SDK checkout in place;
if the command isn't found, add `~/.local/bin` to PATH. Run `bash install`
from the checkout to install the pinned tools, not inside your app.

| Build machine | Command | Before starting |
| --- | --- | --- |
| Apple Silicon Mac | `dev --target macos` | Install Xcode and the macOS SDK. |
| Linux x64 | `dev --target linux` | Use a graphical session with a GPU driver. For automated input use X11. |
| Mac or Linux | `dev --target headless` | No window; use a dev build and `ui see --on headless` for inspection. |
| Mac | `dev --target ios` | Install an iOS runtime in Xcode and boot Simulator. Set APP_SIMULATOR to its UDID if several are booted. |
| Mac or Linux | `dev --target android` | Install JDK 21 and the Android SDK/NDK. Check `adb devices` for an unlocked, authorized arm64-capable Vulkan device. Use ANDROID_SERIAL to select one. |

For live reload, run `hemo dev` from the app directory and edit app.blood.
On Linux and macOS, compatible edits swap into the running window. A new
state layout or descriptor restarts from a draft. Compiler errors leave
the last good app running. Headless restarts; iOS Simulator and Android
reinstall the development build. Windows launches once; close and rerun
`hemo dev` after changes. `build --dev` alone never starts the watcher.
Use disposable data. Implement `save` and `load` for draft restoration;
restart is not durable storage. Stop with Ctrl+C. Building a phone target
with `build --target TARGET --dev` alone doesn't require a running device.

For repeatable testing, run a versioned trace. A separate `ui` invocation
starts a new host, not an attachment to the window the watcher opened.
