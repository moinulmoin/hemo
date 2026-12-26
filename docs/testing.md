# Testing: check, record and replay

To locate a control before building, use `ui source ID` or pass several
IDs separated by spaces. This offline lookup needs no running session.
Each ID gets a version 1 JSON line with `id`, `file`, `line` and `function`
in `result`, or `UnknownSource` if the ID cannot be mapped. Read just the
named function first. For MCP, call `source` with an `ids` array of strings.
This resolves declarations; `ui see` shows what is actually visible.

Run the CLI's `check --app . --json` from the app. Build a development
target with `build --app . --target headless --dev` for control, not a
release. Start with `ui see --on headless` and prefer stable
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

Run `record TRACE --on headless --out RUN` then `replay RUN --on headless`.
Inspect the recorded expectations before trusting them. Replay on native
hosts too; stop at the first unexpected action and inspect its source and
the preceding frame. `--on all` requires available adapters. A simulated
action doesn't establish OS input, screen reader speech or keyboard behavior.
Recordings include plaintext. The repository's tests/notes.json is a full fixture.

For MCP use the CLI's `mcp --on headless` over stdio. The ui, record and
replay tools take the same `steps` array and optional `on` target. Unlike
independent CLI invocations, MCP ui keeps the host alive between calls.
Record returns a portable versioned trace in its last content item.
