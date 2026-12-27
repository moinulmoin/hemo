# Development control v1

Run from the repo root with disposable app data. Use the system Python with
`pyatspi` on Linux and a private X11 display (see `tests/session.sh`).

```sh
agent/ui.py ui see --on headless
agent/ui.py ui run --on linux --build see 'tap text' 'type text field notes' 'tap save' 'expect status Saved' shot --out /tmp/saved.png
agent/ui.py ui source save text note-1
agent/ui.py ui type text 'First line'
agent/ui.py ui shot --on linux --out /tmp/notes.png
agent/ui.py record tests/notes.json --out /tmp/notes.run
agent/ui.py replay /tmp/notes.run --on headless,linux
agent/ui.py mcp
```

`ui source` prints a compact one-line-per-function outline (plus `on`).
`ui source ID [ID ...]` works offline without building or launching the app.
It returns one row per ID in order: file, one-based line and enclosing function.
Missing or ambiguous declarations yield `UnknownSource` and a nonzero exit;
other IDs still return results. MCP `source` takes `{"ids":["save","text"]}`.
These are widget declarations in the app's `.blood` files (excluding
`test.blood`), not event handlers or runtime visibility checks.

`ui run` executes quoted steps in a single dev app and stops on the first
failure. `--build` builds that target once before launch; omit to use an
existing dev build. `expect ID NAME` waits for an exact visible accessibility
name (default 2500 ms, override with `--timeout-ms`); in a trace or MCP, use
`{"op":"wait","until":{"control":"status","name":"Saved"},"timeout_ms":2500}`.
Use `shot` once with `--out FILE`. `run` prints compact changes by default;
`--json` returns full protocol rows. `ui see --compact` lists IDs, roles and
names only, with `*` indicating focus. On Linux, `KeyboardBusy` means the
display has held keys. Release them or use a fresh private X display. The
controller will not clear another application's key state.

Other UI invocations start a fresh dev app. `ui TRACE` accepts JSON v1 (or `-` for
stdin); put dependent steps in a single trace. Direct `ui type ID TEXT` taps
first; in a trace, tap explicitly. `reopen` starts a new process with the same
data and invalidates references. Use one literal widget key per line; for
nonliteral container paths provide `ids.json` mapping control ID to slash-separated
key path. A mapped sibling can anchor the parent path of other literal keys
in the same helper; explicitly map controls under ambiguous parents. Rebuild
after changing these declarations. An optional `fn dynamic_id(s: State, id: ui.Id) -> str` can resolve row
keys at runtime; return `""` for unknown keys. Role and name must match exactly.

`see` gives the visible frame. Other steps report changed app text, status,
pending count and changed controls. For long documents `text_delta` contains
`at`, `remove` and `insert` in Unicode code points. `shot` returns a base64 PNG
unless given `--out` directly. No
pixels exist headless. Recordings contain plaintext, not just assertions; never
record secrets. Replay compares app text, status, pending count and resolved
controls and editor focus after a tap, not coordinates, screenshots or
platform-specific chrome. Before comparing an action, record and replay
allow two seconds for pending work to finish so transient states like
“Saving” do not turn timing differences into failures. Record
scripted steps, not human gestures. Wait for an explicit condition (`until`
subset of text/status/pending and `timeout_ms` 1–60000). Each host stops at
its first failure; missing hosts fail, never silently skip. A mapped failure
includes the action, control, source file and line.

`--on all` requests headless, Linux, Windows, Android, iOS simulator and macOS.
For SDKs on other machines, set `APP_AGENT_RUNNERS` to a JSON map of trusted
command prefixes **on the controller**, not in the trace. Example:

```sh
export APP_AGENT_RUNNERS='{"windows":["ssh","win","run-notes"],"ios":["ssh","mac","run-notes"],"macos":["ssh","mac","run-notes"]}'
agent/ui.py replay /tmp/notes.run --on all
```

Each remote `run-notes` must change to the matching checkout with its dev app
built, run `python3 agent/ui.py` forwarding arguments, and keep stdout clean.
The controller appends `replay - --on TARGET`, sends JSON via stdin, validates
every returned step and rejects incomplete runs. This delegates replay only.
Use an authenticated channel. Remote commands are operator configuration,
never MCP input. For MCP stdio use tools `ui`, `record`, `replay` with `steps`
and optional `on`. `ui` retains its host between calls. Record returns the trace
in its last content item. Replay uses fresh hosts.

## Platform adapter contract

Windows, Android, iOS and macOS supply `hosts/TARGET/agent.py`, started with
unbuffered Python from the repo root. Verify the first stdin line against
`APP_AGENT_TOKEN` (64 hex digits). Only use dev apps. `APP_FILES_DIR` is private
to a run. `APP_AGENT_REOPEN=1` means retain its data. EOF means stop the app.
Use stderr for diagnostics; stdout has one UTF-8 JSON line per request:

* Input `{op,uid,id,x,y,text}`. `uid` is a lossless unsigned 64-bit integer;
  x/y are the visible center. The host owns coordinate conversions.
* `see`: `{nodes,text,status,pending}`; nodes have `id,uid,name,role,x,y,w,h,focused`.
  Role may be a string or numeric 5 heading, 6 label, 7 button, 8 editor.
* `tap`, `type`, `left`, `end`, `enter`, `activate`, `back`: `{"ok":true}`
  after native input. Activate is an accessibility action, not a pointer tap.
* `shot`: `{"png":"<base64>"}`. Failure: `{"error":"Unsupported","message":"..."}`.

Linux and headless use the private Blood pipe in `agent/dev` instead. No daemon,
listening port or token is needed in release. The development snapshot operation
returns at most 65,536 bytes, restored via an absolute `APP_DRAFT_FILE`.
