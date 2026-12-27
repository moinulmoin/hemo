# 0.1.2

Changes since [0.1.1](release-0.1.1.md).

- Renamed from Hemo to ONeg: the command and slug are `oneg`, the build
  workspace is `.oneg/`, and a fresh install creates the `oneg` launcher.
  Apps made with 0.1.0 and 0.1.1 build unchanged; existing `hemo` launchers
  are left in place and keep working.
- New Messages example: a chat app with conversation search, a scrollable
  thread and a multiline composer.
- Linux text is faster and correct: fallback glyphs for CJK and emoji are
  cached and drawn whole, wrapped Notes rows keep their layout across edits,
  and cursor, selection and click positions in single-line fields follow the
  shaped glyphs.
- `Event.Window` now carries the window height as well as its width and focus:
  `.Host(.Window(w, h, focused))`. Apps receive it on every resize (desktop
  and phones), so an app that matches the old two-field `.Host(.Window(w, focused))`
  must add the height. The iOS and Android hosts also report focus through it:
  `focused` is false while the app is paused, so a resize no longer resumes a
  paused phone app.

Known limits:

- On Linux, IBus Hangul composition breaks in a wrapped row, screen-reader
  caret and selection go stale after Home/End or word select, double-click does
  not select a word, and emoji are grey.
- Right-to-left text is unsupported everywhere.
- Phones were tested only in the iOS Simulator and an Android emulator.
- The Windows installer is unsigned.

The input, simulator, signing and Windows setup limits in the
[0.1 release notes](release-0.1.md) still apply.
