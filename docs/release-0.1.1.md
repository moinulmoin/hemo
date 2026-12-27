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

Known limits: v0.1.0 was run on one physical Mac (M4 Pro); there are still no
physical phones. Testing used hosted runners, the iOS Simulator and an Android
emulator. The input, simulator, signing and Windows setup limits in the
[0.1 release notes](release-0.1.md) still apply.
