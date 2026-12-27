# Device requests

Send `out.push(.Device(ticket, .WriteFile("draft", text.clone())))` from `on`.
Use the runtime's launch session and strictly increasing IDs, shared with
`.Write { ticket, text }` (the separate launch document). Match the ticket
in `.Host(.Result(ticket, outcome))` and also check the app's own revision.
Do not save tickets, pending requests, or the `Runtime` in a snapshot.

| DeviceAction | Outcome on success |
|---|---|
| `ReadFile(key)`, `GetSetting(key)`, `ReadClipboard` | `Text(str)` |
| `WriteFile(key, value)`, `SetSetting(key, value)`, `WriteClipboard(value)` | `Saved` |
| `DeleteFile(key)`, `DeleteSetting(key)` | `Saved` |
| `ListFiles` | `Files(Vec<str>)`, sorted, excludes settings and launch document |
| `Get(url)`, `Post(url, body)` | `Response(i32, str)`, including non-2xx statuses |
| `OpenLink(url)` | `Saved` when handed to the system, not a page-load acknowledgement |

Keys are 1–96 lowercase ASCII letters, digits, `_`, `-` or `.`, with no trailing dot.
These are names, not paths. File and setting names are independent. Settings are
plain text, not secret storage. Values, bodies and newline-delimited listings are
limited to 65,536 UTF-8 bytes. Clipboard text must not contain NUL. URLs are
absolute `https://` only, up to 2,048 printable non-space ASCII bytes; no
credentials. Percent-encode Unicode. POST uses `text/plain; charset=utf-8`.
There are no custom headers or automatic redirects.

Handle `Failed(Failure)` explicitly: `Cancelled`, `InvalidId`, `InvalidKey`,
`InvalidUrl`, `TooLarge`, `InvalidText`, `NotFound`, `Unsupported`, `Denied`,
`Network` or `Io`. Missing entries include deletes of absent keys. A network
error is not an HTTP error response. POSIX directory sync failure can mean
the new bytes are visible but durability is uncertain.

Set `r.memory = .Some(Memory { responses: [.Response(200, "ok")] })` before
dispatch in a test. This uses the same validation, queue and tickets but no
device calls. `responses` is FIFO; exhaustion returns `Failed(Network)`.
Inspect `requests`, `links`, `files`, `settings`, `document` and `clipboard`
on the memory object. See `tests/main.blood`.

## Launching a collection

Set `"launchFiles": "note-"` in app.json to preload matching app files in
`Launch.files` before `init`. Entries are `MemoryItem { key, value }`, including
the prefix in the key, in filesystem order. An absent or empty prefix disables
preloading. The native cursor reads one file at a time without the `ListFiles`
reply limit. Each file is capped at 65,536 UTF-8 bytes; the resulting collection
must fit memory. This opt-in synchronous scan adds startup latency.

Failure to enumerate or read a matching file, or malformed UTF-8, sets
`Launch.read_error` and discards the partial collection. A failed launch read
also suppresses draft restoration and the optional `started` hook. On success,
optional `restore(mut s: State, draft: State)` can merge a UI draft into the
loaded library instead of replacing it. `started(mut s: State, mut out:
Vec<Request>)` runs after initialization and any draft restoration. Keep
migrations idempotent; only mark them complete after successful results.

## Host integration

After dispatch, call `service_step(mut r)` once, deliver its optional message on
the owner thread, and keep scheduling ticks while `pending_count(r) > 0`.
Call `service_close(mut r)` before dropping the runtime. The queue runs one
operation at a time per runtime. The C worker owns copied inputs and only
publishes data; no Blood or UI pointer escapes. `.Cancel(ticket)` suppresses
queued work. For running operations it discards the outcome after the worker
finishes; it cannot undo a rename, clipboard write, HTTP request or URL launch.
Close abandons pending replies, not a persistence barrier. The initial
launch-document and opt-in collection reads run synchronously before `init(Launch)`; all
subsequent storage requests run on workers.

Copy the sibling headers and declare `device_start`, `device_poll`,
`device_close`, `device_scan`, `device_next` and `device_end` as FFI symbols
alongside `app_session`, `note_read` and
`note_write`. The opaque worker handle has one owner. Poll returns 0 while
busy, 1 for saved, negative codes for errors, otherwise `2 + byteCount +
100000 * tag` (tag 0 text, 1 file list, 100–599 HTTP status). Close once.

* Linux: `storage.c`, pthreads and libcurl. Supply an existing private
  `APP_FILES_DIR` or the host's current directory is used. Install `xclip`
  for X11 or `wl-clipboard` for Wayland and `xdg-open` for links.
* Android: `storage.c`, `Device.java` (`app.notes`), INTERNET permission.
  Call `device_android_init(vm, env)` in native registration, then
  `Device.attach(this)` / `Device.detach(this)` on Activity create/destroy.
  HTTPS uses `HttpURLConnection`. Set `APP_FILES_DIR` before launch.
* macOS/iOS: `storage.c`, `apple_device.m` with ARC and blocks, Foundation
  plus AppKit or UIKit. Set `APP_FILES_DIR` before launch. HTTPS uses URLSession.
* Windows: `win_device.c`, host `storage.c` providing `app_files_dir`, WinHTTP,
  Shell32 and User32. The clipboard is Unicode. Build the same sources for dev
  and release.
