# 0.1.2

Changes since [0.1.1](release-0.1.1.md).

- Renamed from Hemo to ONeg: the command and slug are `oneg`, the build
  workspace is `.oneg/`, and a fresh install creates the `oneg` launcher.
  Existing `hemo` launchers are left in place and keep working.
- New Messages example: a chat app with conversation search, a scrollable
  thread and a multiline composer.
- Linux text fixes: fallback glyphs for CJK and emoji are cached and drawn
  whole, wrapped Notes rows keep their layout across edits, and long Notes
  typing no longer reshapes every row on each key.
- Linux input fixes: IBus Hangul composition survives wrapped rows,
  double-click selects words in the Notes editor and single-line fields, and
  screen-reader caret and selection follow Home/End and word selection.
- Single-line fields across desktop and mobile now place the caret, selection
  highlight and clicks on the shaped glyphs. Notes search and Messages search
  and composer get this without calling `TextField.layout`.
- `Event.Window` now carries the window height as well as its width and focus:
  `.Host(.Window(w, h, focused))`. It arrives on every resize on desktop and
  phones; on iOS and Android `focused` is false while the app is paused, so a
  resize no longer resumes a paused phone app.

## One change you may need to make

Untouched apps from the 0.1.0 and 0.1.1 blank and Notes templates build as they
are. If your own app matches the `Window` event, add the window height:

Before:

    .Host(.Window(w, focused)) => ...

After:

    .Host(.Window(w, h, focused)) => ...

## Known limits

- On Linux, emoji are grey.
- Right-to-left text is unsupported everywhere.
- Phones were tested only in the iOS Simulator and an Android emulator.
- The Windows installer is unsigned.

The input, simulator, signing and Windows setup limits in the
[0.1 release notes](release-0.1.md) still apply.
