# Phase 1 boundaries

## Compilation model

`tools/name` is the product slug. Rename that file's value, the matching directory under
`pkg/` and the ignored output directory together. There is no branding in the app or ABI.
`tools/build TARGET [dev|release]` materializes `.<name>/TARGET/MODE/` from scratch:

* `workspace.blood`, `package.lock`, `pkg/**` — private copy of Blood's packages, not this
  repository's `pkg/`. The compiler must report 0.0.24; sources are pinned to
  `41b020de0f8213cccfbd1d538d937ca0eb4b9c1a` and archive SHA-256 in `tools/build`.
* `notes/` — one entry package assembled from `examples/notes/app.blood`, framework
  sources in `pkg/<name>`, exactly one editor and entry point, and target-local
  `package.blood`, native files and artifacts. Windows substitutes its file service.
  Headless reuses Linux's editor. Android gets Java/JNI and the upstream BloodView
  sources, **never** a desktop dependency. Apple should follow the same rule with
  `ios` and `macos` directories, not add Apple files to desktop common links.
* The app is copied byte-for-byte. This cut specializes generated siblings into the app's
  `namespace notes`, rather than relying on trait objects or a separate generic package
  for app-specific `State` and `Msg`. Do not edit generated files. The next generator
  must substitute the app namespace, IDs, source mapping, title and manifest identifiers
  from one descriptor. Do not rewrite the user source.
* Patches are checked before use. `linux-host.patch` adds X11 IBus, AT-SPI and native
  links; generate Wayland bindings after patching. Retire when upstream supports X11
  preedit/commit and accessible activation (anomalyco/blood#173, #174 for bindings,
  no known dedicated X11 issue). `composition.patch` puts DirectComposition below
  Win32 children; remove with native multiline support (#2249; no layering issue found).
  The LLVM wrapper is temporary until #4796, #1470 and #2077. No renderer patches.

## App and effects

`init(Launch) -> State`, `draw(State, Env, mut ui.View<Msg>)`,
`on(mut State, Msg, mut ui.Cmds<Msg>, mut Vec<Request>)`, `can_back(State) -> bool`,
`save(State) -> Vec<u8>`, `load([u8]) -> Option<State>`. See `examples/notes/app.blood`.
Messages are owned, cloneable and storable: no retained borrows, pointers or native
handles. Reserve `Msg.Host(Event)` for lifecycle, editor and request replies. The
specialization requires `State.session`, `entry` and `focus`; the Notes dev projection
also reads `status`. `Launch` carries one document or a read error; never overwrite
unreadable data. The host applies insets once. `Env` carries platform, width class
(600 logical pixels), dark mode, text scale and reduced motion. Defaults are dark,
1× and motion enabled; OS theme tracking and desktop accessibility preferences remain
platform work. Window focus maps to paused/resumed on desktop; Android uses Activity
callbacks. Only opt into Escape/Back when `can_back` is true. Notes delegates Back.

1. `draw` declares UI, not effects. `on` mutates state and appends owned requests.
   IDs increase strictly from 1 per runtime, not per text revision. Use
   `Ticket { session: s.session, id }`. Never persist tickets or in-flight state.
2. `next_batch` detaches the FIFO after dispatch. `Cancel(ticket)` in the same batch
   suppresses its write and yields `Failed(Cancelled)`. Wrong sessions and late or
   duplicate completions are ignored. Reused IDs fail `InvalidId`. `admit`/`complete`
   reserve and consume one ticket; result messages also need app-level relevance checks
   (Notes only acknowledges the latest, still-saving version).
3. Phase 1 writes synchronously on the host owner thread, one at a time. Cancellation
   cannot roll back an executing rename. `Storage.write` writes a sibling, flushes,
   replaces, then syncs the directory on POSIX or uses write-through replacement on
   Windows. `Failed(Io)` can mean durability is uncertain even after a rename.
   No worker invokes Blood UI code. Dispatch results with `Runner.send`/`wake_now`
   or `ui.dispatch` before `Surface.requests`; draw Android only on tick. Future async
   adapters must hold the FIFO until completion, post a wake to the owner and revalidate
   the ticket there, never discard later FIFO entries as busy.
4. `save/load` mean UI draft only. Reject malformed UTF-8/JSON and unknown schema
   versions. `draft_bytes` and `start` enforce 65,536 encoded bytes; the document
   separately allows 65,536 UTF-8 bytes. Android snapshot callbacks restore selection
   and focus and rebind the fresh session. Desktop restart currently loads only the
   durable file. Pause is **not** a commit. Desktop dev hot reload is not implemented.

## Editor port

One public component; the app never imports a host. Each target supplies `Editor`,
`Edit`, `editor(text, anchor, caret)`, `editor_text`, `editor_selection`,
`editor_revision`, `set_editor_revision`, `show_editor(e, mut v, key, label)` and
`apply_edit(mut e, change, mut cmds) -> bool` (true only for content changes).
`replace_editor(mut e, text, selection)` bumps the model generation. Selection offsets
are UTF-8 byte boundaries; newlines are LF. `editor_id()` is root/text in this
one-field binding; generated multi-field bindings must use the full declared key path.

Native hosts must map `(session, field ID, generation)` to their view. A native edit
does not itself bump the model generation. Reject a stale basis, deduplicate identical
buffers while preserving selection-only changes, and suppress echoes during model
replacement. Android uses `receive_checked` and the BloodView overlay. Windows uses
EDIT with CRLF conversion and an owner-thread read before draining saves; its selection
mirror and fixed bounds still need work. Linux owns a scrollable vector of hard lines,
selection-aware splitting, joins and vertical movement over Blood TextField. It does
not yet have continuous selection, soft wrapping, document undo or multiline paste.
For Apple, map each UITextView by field ID, use semantic bounds and replace the static
AX element. Keep marked text local until commit. Convert UTF-16 selection to byte
offsets. Use the same generation checks, snapshot cap and FIFO as Android. Do not
adopt the phase 0 singleton or LIFO save loop.

## Agent protocol v1

`agent/ui.py ui|record|replay TRACE --on headless|linux|all [--out FILE]`.
Public input: `{"version":1,"steps":[...]}`; output JSON lines with version, host,
1-based step, op and result. `see` returns visible semantic nodes, text/status and
pending count; other steps return changed fields. Targets: stable app ID string,
`{"ref":"session:uid"}` from the current process, or exact `{"role":…,"name":…}`.
Reject missing/ambiguous matches. `tap` uses the visible center; `type` requires focus,
accepts `text`, optional `end:true` then `left:N`, and splits LF into Return events.
`activate` is a button action. `back` sends Escape. `wait` requires a nonempty `until`
subset of text/status/pending and `timeout_ms` 1–60000. `reopen` kills the child
and starts another against the same temporary directory. See `tests/notes.json`.
Recording adds semantic `expect` values, not geometry, to each step. Replay fails
on the first mismatch, including the action and mapped source if present. This records
scripted commands, not arbitrary human input. Traces contain plaintext: use fixtures.

Only dev packages link `agent/dev`. The Python parent owns a fresh 256-bit token,
authenticates the private stdin pipe and reads JSON replies; no port or global daemon.
The inner transport is implementation-private. Headless feeds the live scene inside
a Runner slot, restores it and drains effects. X11 uses XTEST and AT-SPI on the
child PID. Use an isolated display. Only Notes' Save is projected for real AT-SPI.
No mobile control, MCP, screenshot command, dynamic source map or full CLI yet.

## Parallel work map

Keep the six app functions, ticket rules, editor port, JSON v1 and folder layout fixed.
One writer per row. Add target-local test fixtures under the owner's directory. Submit
interface changes to the integration owner before changing a shared signature.

| Owner | Exclusive writes | Consumes / delivers |
|---|---|---|
| CLI / integration | `tools/`, `hosts/desktop/`, root, `tests/check` | Assemble packages, pin compiler, CLI, orchestrate release gate |
| Agent control | `agent/`, `hosts/headless/`, `tests/protocol.py`, `tests/notes.json` | Semantic frames, dev-only transports and replay |
| UI / Notes | `examples/`, `kit/` | State, Msg, declared IDs, design and app-level tests |
| Device/runtime | `pkg/`, `tests/main.blood` | Shared types, FIFO, file service, async services, test doubles |
| Agent docs | `docs/`, `skills/` | Offline docs, compiled examples and scaffolding content |
| Benchmarks | `bench/` | Consume packaged outputs and public traces only |
| Apple | `hosts/ios/`, `hosts/macos/`, `patches/apple/` | Surface and Runner bindings, native editor, signing |
| Windows | `hosts/windows/`, `patches/composition.patch` | EDIT, file ABI, installer and clean-machine script |
| Linux | `hosts/linux/`, `patches/linux-host.patch`, `tests/linux.py`, `tests/session.sh` | Document editing, IME, AT-SPI, Wayland, AppImage |
| Android | `hosts/android/`, `patches/android/` | BloodView, Activity lifecycle, packaging and device script |

Integration owns `patches/SHA256SUMS`; platform owners propose the new digest with
each patch. Keep per-platform build hooks local; only integration edits `tools/build`.
