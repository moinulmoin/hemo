# 0.1 preview

Start with the counter or Notes. Use disposable data: this preview is for
building and testing apps, not for distributing signed store releases.

| Target | What to expect |
| --- | --- |
| Linux x86-64 | Native window and AppImage. Automated desktop input needs X11. |
| macOS on Apple Silicon | An ad-hoc-signed app in a disk image. No notarization. |
| Windows x64 | Installed CLI, headless tests and native UI. Unsigned executable and installer. `dev` launches once without live reload. |
| iOS | Simulator app and an unsigned device archive, not an installable IPA. |
| Android | Arm64 APK for Vulkan devices. Release builds need your own signing key. |

The CLI runs on Windows, macOS and Linux. [Windows setup](../hosts/windows/README.md)
needs Python 3.10+, Git for Windows, Visual Studio 2022 C++ Build Tools with
the Windows SDK and LLVM. GUI builds need ImageMagick 7 and installers need
NSIS 3. The checkout path must fit the Windows system code page.

In-process live reload is limited to macOS and Linux. The phone watchers
reinstall the development build. Apple distribution signing requires your
own developer account. Android builds used an existing SDK; setup from an
empty SDK is untested.

Hosted iOS simulators can take 7–15 seconds or longer to focus the first
text field while UIKit loads selection controls. One measured stall was in
Search. The check fails at 15 seconds. We also saw `simctl launch` hang
and a first frame stall waiting for the Metal shader compiler. The first
`dev` screen read and cursor movement timed out in separate runs; we
haven't traced those failures to text focus.

The Windows ClearType renderer test can hang during teardown on both stock
and patched Blood; the matching timeout is reported as a warning.

`Event.Window` now carries the window height as well as its width and focus:
`.Host(.Window(w, h, focused))`. Apps receive it on every resize (desktop
and phones), so an app that matches the old two-field `.Host(.Window(w, focused))`
must add the height. The iOS and Android hosts also report focus through it:
`focused` is false while the app is paused, so a resize no longer resumes a
paused phone app.

Testing used hosted runners, the iOS Simulator and an Android emulator.
We did not test on a physical iPhone, ARM Android phone or physical Mac.
Windows tests used preinstalled tools and simulated non-English paths.
We did not test a PC without those tools, a non-admin account or a real
non-English Windows account.
No screen reader was tested on any platform. We exercised input-method
composition only on Linux in the shipped hosts. It is untested on macOS
and was tried only in early prototypes on iOS and Android. Non-English
input on Windows is untested.
