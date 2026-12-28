# 0.1.3

Changes since [0.1.2](release-0.1.2.md).

- On an M4 Pro Mac, the blank app and Messages used about 70 MiB less memory
  at the highest point during launch. Later work, such as opening a long
  chat, can still reach the old peak.
- Windows allocates the ClearType texture in smaller steps as text appears.
  Both desktop hosts skip editor work when there are no native editors.
- Linux loads fallback fonts on demand, avoids clearing an unused glyph cache
  and leaves generated sources out of release builds.
- On Linux with X11, IBus Hangul input stays in the original Notes field
  across line wraps, clicks and app switches. Double-click selects words,
  and AT-SPI reports the caret and selection after Home, End and word moves.

## Known limits

- Linux emoji are grey. The input fixes were tested on X11, not Wayland.
- Right-to-left text is unsupported everywhere.
- Phones were tested only in the iOS Simulator and an Android emulator.
- The Windows installer is unsigned.

The input, simulator, signing and Windows setup limits in the
[0.1 release notes](release-0.1.md) still apply.
