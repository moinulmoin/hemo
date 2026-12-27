# 0.1 preview

Start with the counter or Notes. Use disposable data: this preview is for
building and testing apps, not for distributing signed store releases.

| Target | What to expect |
| --- | --- |
| Linux x86-64 | Native window and AppImage. Automated desktop input needs X11. |
| macOS on Apple Silicon | An ad-hoc-signed app in a disk image. No notarization. |
| Windows x64 | Unsigned executable and installer. Use the native Python build script; there is no Windows watcher. |
| iOS | Simulator app and an unsigned device archive, not an installable IPA. |
| Android | Arm64 APK for Vulkan devices. Release builds need your own signing key. |

In-process live reload is limited to macOS and Linux. The phone watchers
reinstall the development build. Apple distribution signing requires your
own developer account.

Hosted iOS simulators can take 7–15 seconds or longer to focus the first
text field while UIKit loads selection controls. The check fails at 15 seconds.
The simulator also timed out on the first `dev` screen read and on cursor
movement. Those timeouts have not been traced to text focus.
The Windows ClearType renderer test can hang during teardown on both stock
and patched Blood; the matching timeout is reported as a warning.

Testing used hosted runners, the iOS Simulator and an Android emulator.
We did not test on a physical iPhone, ARM Android phone or physical Mac.
Screen reader speech and non-English input on Windows are untested.
