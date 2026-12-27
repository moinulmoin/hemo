# Testing: check, record and replay

For a live check, build and verify in one session. From a blank counter
project on Linux, pass the CLI these arguments:
`ui run --on linux --build 'tap increment' 'expect value Count: 1' shot --out proof.png`.
Replace the IDs and expected accessible name for your app. Tap before
typing. Use `ui run see` for a compact listing or `--json` for full output.
Skip `--build` only when the dev binary is current.

For a small edit, `ui source --find TEXT [TEXT ...]` shows up to 40 lines
containing any of the literal terms, ignoring case. It searches app sources
(not `test.blood`), including comments, without building. The name beside
each result is a hint: the nearest preceding unindented function, struct
or enum declaration. No matches exits 1. This text search is not JSON.

To locate controls before building, run `ui source` for a one-line-per-function
outline, or `ui source ID [ID ...]` for exact line numbers. This offline lookup
needs no running session.
Each ID gets a version 1 JSON line with `id`, `file`, `line` and `function`
in `result`, or `UnknownSource` if the ID cannot be mapped. Read just the
named function first. For MCP, call `source` with an `ids` array of strings.
This resolves declarations; `ui see` shows what is actually visible.

Run `check` from the app. Use one target for the changed flow unless
comparing hosts. For headless testing, run `build --target headless --dev`
then `ui see --on headless`. Prefer stable
IDs or an exact role and name. A session reference expires on restart.
Do not resolve ambiguous controls by guessing screen coordinates.
Use one literal key per line and indent children under their parent.
For a control the generator cannot infer, map a unique agent ID to its
full slash-separated key path in ids.json. Interpolated row keys may
need role and name or a fresh session reference instead.

Create a version 1 trace with a `steps` array. Use `see`, `tap` with
`target`, `type` with the focused target and `text`, then `wait` with
`until` (expected status, text or pending count) and `timeout_ms` from
1 to 60,000. Keep dependent steps together. Use `activate` separately
to test semantic actions. For persistence, `reopen` and wait for the
saved text, not just a success label before shutdown.

For reusable tests run `record TRACE --on TARGET --out RUN`. Inspect
expectations, then `replay RUN --on OTHER_TARGET` when comparing platforms.
Stop at the first unexpected action and inspect its source and
the preceding frame. `--on all` requires available adapters. A simulated
action doesn't establish OS input, screen reader speech or keyboard behavior.
Recordings include plaintext. The repository's tests/notes.json is a full fixture.

For MCP use the CLI's `mcp --on headless` over stdio. The ui, record and
replay tools take the same `steps` array and optional `on` target. Unlike
independent CLI invocations, MCP ui keeps the host alive between calls.
Record returns a portable versioned trace in its last content item.
