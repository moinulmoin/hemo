# Files: saving a document vs restoring a draft

Treat Launch as an initial read. If `read_error` is true, show a recovery
message and block writing; blank text is not evidence of an empty file.
Preserve the original document until the user explicitly saves.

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
