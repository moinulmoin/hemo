# Native application framework

## Compilation model

The Blood command in `tools/command` parses options, scaffolds apps and dispatches
to local build, filesystem, watcher and agent adapters. `tools/cli` is the
bootstrap. `tools/build TARGET [dev|release] [APP_DIR]` assembles one isolated
workspace under `.<slug>/TARGET/MODE`. The slug comes from `tools/name`.

- The compiler must report 0.0.24. The Blood source archive is pinned to
  `41b020de0f8213cccfbd1d538d937ca0eb4b9c1a` and verified by SHA-256 before
  extraction. Its private `pkg/` is distinct from this repository's runtime.
- The generator reads [app.json](examples/notes/app.json), copies `app.blood`
  and sibling `.blood` helpers byte-for-byte, and specializes the framework's namespace, package entry,
  platform sources and generated bindings. The native package lives in
  `NAMESPACE/`. Never edit this output. The CLI maps compiler positions to
  the original app; the workspace also contains `sources.json`.
  Keep the optional `restore` and `started` hooks in `app.blood`. UI key
  lookup also scans helpers. `test.blood` is only a headless test entry point.
  `check` and `test` share an incremental headless test workspace, with no
  agent sources or release link-time optimization. They never replace the
  dev or release executable.
- Required descriptor keys: lowercase Blood `namespace`, display `name` and
  reverse-DNS `id`. A local PNG `icon` and `editors` are optional.
  `session`, `status`, `focus` optionally name State fields. Without them
  session binding and focus updates do nothing and status is empty.
- Optional `launchFiles` selects a nonempty prefix of file keys. Before
  `init`, the runtime synchronously enumerates matching UTF-8 files into
  `Launch.files`. Each is capped at 65,536 bytes; the whole set must fit
  in memory. Omit it for ordinary apps. See the runtime's `services.md`.
- Headless uses the Linux editor. Windows replaces the file service.
  Apple and Android builds skip the shared desktop runner. Each native
  platform has its own build hook and agent adapter; see [targets and limits](docs/setup.md#targets-and-limits).
- Verify `patches/SHA256SUMS` before use. The Linux host patch adds editor,
  IBus and AT-SPI support; retire when upstream supports those flows on X11
  (anomalyco/blood#173, #174 for bindings; no dedicated X11 issue known).
  The Windows composition patch puts DirectComposition below native children;
  remove with native multiline support (#2249; no layering issue known).
  The temporary LLVM wrapper tracks #4796, #1470 and #2077. No renderer fork.

## App and effects

`docs/search.py` reads the ONeg declarations from source. To make offline lookup
work even before a first build, `docs/ui.tsv` holds signatures and locations
in Blood's `pkg/ui` (`ui`, `ui.kit`, `ui.canvas`). Regenerate after a pin
change with `python3 docs/index_ui.py .oneg/headless/dev/pkg --write` after
`tools/build headless dev` on Linux. `docs/check` compares the snapshot
and runs the examples from `docs/recipes.py` in the Blood guide app.

[Notes](examples/notes/app.blood) and the [counter](tools/blank/app.blood)
implement six functions: `init`, `draw`, `on`, `can_back`, `save`, `load`.
Messages are owned and cloneable. Reserve `Msg.Host(Event)` for lifecycle,
editor and request replies. `draw` declares UI, not effects. The host applies
insets once. The environment carries the platform, size class (600 logical
pixels), theme, text scale and reduced motion; OS preference coverage varies.
Only opt into Escape/Back when `can_back` is true.

1. `on` mutates State and enqueues requests. Tickets use a per-runtime session
   and strictly increasing IDs. The host calls `service_step` after dispatch;
   one request can be active. The desktop runner schedules a 16 ms timer only
   while work is pending. No worker calls Blood UI code. See
   [requests](docs/requests.md) and [files](docs/files.md).
2. `Cancel` can suppress a queued operation, not roll back an executing rename.
   Old sessions and duplicate completions are ignored. Check result relevance
   in the app too: a save reply is not an acknowledgement of later edits.
3. A UI draft is not user data. Reject malformed UTF-8, invalid encodings and
   unknown versions; never persist tickets. Drafts and documents each have
   a 65,536-byte cap. Do not overwrite unreadable data. Pause is not a commit.
   Linux live restart requests a draft only after a successful rebuild;
   ordinary reopen uses durable storage.

Apps with a larger durable library can add `restore(mut s: State, draft: State)`
to merge a draft into freshly initialized state rather than replacing it.
`started(mut s: State, mut out: Vec<Request>)` optionally queues work after
session rebinding, only on a successful launch read. Keep this idempotent:
development restarts can create a replacement before closing the old process.

## Development reload

`dev` on Linux and macOS uses a separate `watch` workspace. The native
`--export-rt` executable owns the runtime, storage workers, window backend and
authenticated agent. Each edit builds a uniquely named `--emit dylib` image.
At a turn boundary the candidate probes the existing `std.hot` Runtime box
before any window is detached. A mismatch leaves the old runtime in place
for `snapshot` and a draft restart. Do not pass `--state-type` on 0.0.24:
it bypasses incremental compilation. The checked `reload.patch` lets a fresh
Runner adopt a detached window, ephemera and clock. Queued UI messages and
timers are not transferred. Accepted images stay mapped until exit because
state can reference literal data in old images. Restart long sessions to
reclaim that memory. Normal `build` outputs do not use this loader.

Only the watch copy is instrumented. The watcher compares the source with
the last successful build. It can preview one plain `v.text`, `v.button` or
`kit_button` label or a leading whole-number `gap: 12.0` in a row, column
or scroll box in a conventional `draw` function. Escapes, interpolation,
keys, helper functions and multi-site edits take the compiler path. A
`preview` event is provisional; `swapped` follows a successful compilation.
The old frame is restored on a failed preview build. The watcher serializes
compiles, so a save during a build waits for that build to finish.

## Editor port

Each descriptor editor maps an owned State `field` to a full control `path`,
e.g. `root/detail/text`. Leaf keys must be unique. Generated `field_id`,
`field_index`, `field_editor` and `set_field_editor` are the host accessors.
One field receives `.Host(.Edit(change))`; multiple fields receive
`.Host(.Field(index, change))` in descriptor order, starting at zero.
Route to `apply_edit` on the corresponding editor. Selection offsets are
UTF-8 byte boundaries, newlines LF. Model replacement bumps the generation;
reject stale native updates and suppress model echoes. See [text](docs/text.md).

## Agent protocol v1

[The Notes trace](tests/notes.json) is the portable input format. Targets
are stable IDs, current-session opaque references or exact role/name pairs.
Recording attaches semantic expectations rather than geometry; replay reports
the first mismatch. Heuristic source lookup covers literal sites and optional
`ids.json` overrides. `dynamic_id` can resolve data-dependent controls.
See [testing](docs/testing.md) for lifecycle and MCP. Only development builds
include control transports. The local parent owns a fresh 256-bit token,
authenticates the child through stdin and reads JSON lines. Platform adapters
are responsible for their own child transports. Use isolated, disposable data.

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
