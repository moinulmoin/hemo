# 0.1.5

Changes since [0.1.4](release-0.1.4.md).

- On Linux, the Messages `.tar.xz` download shrank from 1.18 MB to 0.90 MB.
  Tauri’s was 0.99 MB. All were built and packed on the same Ubuntu VM.
- On one hosted Windows machine with software graphics, median private
  memory fell from 47.3 to 30.3 MiB for Messages and from 45.2 to 32.4 MiB
  for the counter. Launch time was unchanged. We didn’t test a physical GPU.
- The macOS Messages comparison now packages Flutter debug symbols separately,
  sets the window to 820 × 580 and waits seven more seconds before measuring
  idle CPU use.
- The Android typing test now waits for the typed text to appear in the
  search field. In 4 of 35 emulator runs, the first frame showed an empty field
  even though Android had kept the text. No app code changed for this fix.

The [known limits in 0.1.3](release-0.1.3.md#known-limits) still apply.
