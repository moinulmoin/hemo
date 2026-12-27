# 0.1.1

Fixes and additions since [0.1](release-0.1.md). The target table, setup notes
and limits there still apply.

- The Mac editor no longer stays stale after a theme or size change. Windows
  and Linux got the same fix.
- The new starter app is the styled counter: a Paper palette in light and dark,
  a centered layout and a styled Increment button.
- On macOS, root content now starts below the title bar by default. Apps made
  with 0.1.0 can add `"underTitlebar": true` to app.json to keep the old
  edge-to-edge layout.
- API search accepts plain words (`docs screen size`, `docs read file`) and
  compiler errors suggest the matching API and docs.
- `build --target all` tries every OS target on the current machine and reports
  each artifact, missing prerequisite or failure.
- Agent screenshots on Retina Macs are captured at full Retina resolution.
- `Event.Window` now carries the window height as well as its width and focus:
  `.Host(.Window(w, h, focused))`. Apps receive it on every resize (desktop
  and phones), so an app that matches the old two-field `.Host(.Window(w, focused))`
  must add the height. The iOS and Android hosts also report focus through it:
  `focused` is false while the app is paused, so a resize no longer resumes a
  paused phone app.

Known limits: v0.1.0 was run on one physical Mac (M4 Pro); there are still no
physical phones. Testing used hosted runners, the iOS Simulator and an Android
emulator. Long Chinese, Japanese or Korean text can be cut off on Linux. The
input, simulator, signing and Windows setup limits in the
[0.1 release notes](release-0.1.md) still apply.
