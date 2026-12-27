# Files: saving a document vs restoring a draft

Use the same logical keys everywhere. macOS and iOS use Application Support
under the bundle ID, Windows uses LocalAppData under the app ID, and Android
uses the app's private files directory. Linux uses `APP_FILES_DIR` or the
working directory; set an existing private directory when launching a
release. The Linux dev watcher sets a per-app directory.

Treat Launch as an initial read. If `read_error` is true, show a recovery
message and block writing; blank text is not evidence of an empty file.
Preserve the original document until the user explicitly saves.

For multiple documents set `launchFiles` in app.json to a nonempty key
prefix. `launch.files` then contains matching MemoryItem records with
`key` and UTF-8 `value`; an omitted or empty prefix disables the scan.
Check `read_error` before treating an empty collection as a fresh start.
Notes uses `note-` and saves each note with WriteFile. The app key is
`note-1`; the Linux test checks `file-note-1` on disk. Do not pass the
host's `file-` prefix to the app API.

On Save, take the current `editor_text`, allocate a fresh Ticket and queue
Write (see requests). Limit the document to 65,536 UTF-8 bytes. Only show
Saved after a matching successful result. On Io the replacement may already
have happened: retain the draft, report uncertainty and offer a retry.
Never assume pause, window blur or process exit will complete a save.

For restoring unsaved UI, encode a versioned Snapshot via `std.json.encode`
and `std.bytes.of_str` in `save`. Include text, selection and focus; exclude
session, tickets and pending flags. In `load`, reject malformed UTF-8, bad
JSON and unknown versions with `.None`. Keep the **encoded** snapshot within
65,536 bytes including JSON overhead. The host may discard it. Test a cold
reopen with no snapshot to prove durability. Use a private disposable data
directory in tests.

For a named file or key-value setting, first check the installed device
actions. `WriteFile` and `SetSetting` take a key then UTF-8 text (up to
65,536 bytes). Use 1–96 lowercase ASCII letters, digits, underscores, dots
or hyphens, no trailing dot and no path separators. `ReadFile` and
`GetSetting` return Text; distinguish NotFound from an empty value.
`ListFiles` returns Files. Use DeleteFile or DeleteSetting only after
confirming the intended key. Settings are not a keychain. Do not silently
fall back to overwriting the main document.
