# 0.1.3

Changes since [0.1.2](release-0.1.2.md).

- Linux input fixes: IBus Hangul composition survives wrapped rows and stays
  with the edit that started it across app switches and clicks, with late
  commits landing once in the original field and replace, undo, or delete
  ending the composition without stale text.
- Double-click selects whole words across wrapped rows in the Notes editor and
  in single-line fields, dragging a double-click extends word selection in
  Notes and the Messages composer, screen-reader caret and selection follow
  Home/End and word selection, and long wrapped Notes keep main's typing speed.

## Known limits

- On Linux, emoji are grey.
- Right-to-left text is unsupported everywhere.
- Phones were tested only in the iOS Simulator and an Android emulator.
- The Windows installer is unsigned.

The input, simulator, signing and Windows setup limits in the
[0.1 release notes](release-0.1.md) still apply.
