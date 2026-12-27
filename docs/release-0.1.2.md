# 0.1.2

Changes since [0.1.1](release-0.1.1.md).

- `Event.Window` now carries the window height as well as its width and focus:
  `.Host(.Window(w, h, focused))`. Apps receive it on every resize (desktop
  and phones), so an app that matches the old two-field `.Host(.Window(w, focused))`
  must add the height. The iOS and Android hosts also report focus through it:
  `focused` is false while the app is paused, so a resize no longer resumes a
  paused phone app.

Known limits: Long Chinese, Japanese or Korean text can be cut off on Linux.
The input, simulator, signing and Windows setup limits in the
[0.1 release notes](release-0.1.md) still apply.
