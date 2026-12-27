# Text collections (prototype)

Set `documentSeeds` in app.json to opt into the document kit. Use 0 for
an empty collection, or up to 100000 implicit blank documents numbered
from 1. Set `launchFiles` to an exclusive prefix of 1–82 characters.
Keep both values stable across releases: changing them reinterprets files.
Documents have a numeric `id` and a UTF-8 `body` (at most 65536 bytes).
New IDs increase from `book.serial` through 999999999. Newest first,
then seeded IDs in ascending order. `book.current` is an index, not an ID.

`open_documents(launch, decode)` returns an optional book and write queue.
The decoder converts legacy launch text to a `DocumentBook` (return `.None`
to block unsupported input). Store the queue alongside the book. Call
`start_documents` in `started` to run pending import or index repair.
Block editing during import and deletion. A failed import must block writes.

Call `write_documents` with changed IDs, whether to delete the current
document, the session and output vector. Pass each host reply to
`document_result`. `.None` means stale or still pending; `.Some(ok)` ends
the task. The app owns display state and edit tracking: after success remove
the deleted row, or clear only changes covered by the save. Reset the task
to `.Idle` and honor `queue.again` for a save requested during a write.
See `examples/notes/note_store.blood`. This prototype assumes the queue
is the sole issuer of device tickets. Writes are atomic per file, not per
collection. The prefix reserves numbered files, `index`, `imported` and
`gone-ID`. All matching files are loaded into memory.
