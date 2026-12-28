# 0.1.4 (unreleased)

Changes since [0.1.3](release-0.1.3.md).

- Android single-line fields, including Notes search and the Messages composer,
  keep rapid edits and keyboard corrections that arrive before the next frame.
- On unified-memory Macs, the renderer writes new glyphs directly when no
  submitted frame or screenshot replay is using the atlas. If the GPU is
  busy, it keeps the ordered GPU upload instead of waiting.
