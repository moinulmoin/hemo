# Notes

Build the same `app.blood` on each host. At 600 logical points and above, the
list and editor share a window. Smaller windows open the current note. Use
**‹ Notes** or system Back to return to the list. The appearance button is
below the list; it flips the current theme for this session.

The first 1,000 notes have empty bodies. Search matches any part of the body
or note number, ignoring ASCII case. The first nonblank line labels the row.
New notes go to the top. Changing rows keeps all unsaved edits in memory.
**Save writes the entire notebook**, as does confirming a deletion. Cancelling
leaves it untouched. A failed deletion keeps the original note. A successful
delete opens the first remaining note.

| Action | Keyboard (use Command instead of Ctrl on macOS) |
| --- | --- |
| New / save | Ctrl+N / Ctrl+S |
| Focus search / open first match | Ctrl+F / Enter |
| Return to editor | Ctrl+E |
| Change appearance | Ctrl+T |
| Ask to delete | Ctrl+Shift+D |
| Cancel deletion / navigate back | Escape |

Use Tab and Shift+Tab to move between controls. Shortcuts require the host to
forward keys; native editors may retain their own key bindings.

## Storage and verification

One atomic document, capped at 65,536 UTF-8 bytes **including encoding**. A
single edited first note retains the original plain-text format. Other books
use `NOTES/1` followed by LF and JSON. `NOTES/` is reserved. Invalid or newer
books are read-only. UI drafts are separate, versioned, and subject to the
same cap; oversized drafts are not restored. The dynamic control ID `note-N`
uses the persistent number, not the visible row index.

After both dev builds, run on an isolated X11 display:

```sh
agent/ui.py ui examples/notes/library.json --on headless,linux
```

The trace searches for the last row, saves two notes, reopens, cancels and
confirms deletion, and reopens again to check the other note survived.
