# Notes

Build the same sources on each host. At 600 logical points and above, the
list and editor share a window. Smaller windows open the current note. Use
**‹ Notes** or system Back to return to the list. The appearance button is
below the list; it flips the current theme for this session.

## Source map

| File | Responsibility |
| --- | --- |
| `app.blood` | State, messages, `draw`, `on`, `sidebar`, `detail` and lifecycle hooks |
| `notebook.blood` | Note and book types, titles, search, selection and ordering |
| `note_store.blood` | Disk reads, migration, saved files and request queue |
| `note_draft.blood` | Temporary UI snapshots and restoration |
| `app.json`, `ids.json` | Host bindings and control paths |

From the SDK root, `tools/cli ui source ID` locates a control without an app
build. After a dev build, `tools/cli ui see --compact --on linux` lists controls.
Use `--json` for full output. Tap an editor before typing. To build and check
the title in one session on an isolated Linux display:

```sh
tools/cli ui run --on linux --build 'tap text' 'type text Day trip' 'expect title Day trip' shot --out proof.png
```

## Using Notes

The first 1,000 notes have empty bodies. Search matches any part of the body
or note number, ignoring ASCII case. The first nonblank line labels the row
and the detail heading.
New notes go to the top. Changing rows keeps all unsaved edits in memory.
**Save writes changed notes and the current note**. Confirming deletion also
saves edits to other notes. Cancelling leaves the notebook untouched. A failed
deletion keeps the original note. A successful delete opens the first remaining note.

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

Each saved note is a raw UTF-8 app file keyed `note-N` (on disk `file-note-N`),
atomically replaced, with a **65,536-byte limit per note**, not per notebook.
There is no multi-file transaction: after a failed save, retry to write any
remaining edits. The app reads matching files at launch, so memory and startup
time grow with the collection. The 1,000 initial blank rows are implicit until
saved. `note-gone-N` prevents a deleted seed from returning. A present body
takes precedence over a deletion marker if deletion was interrupted.

`note-index` caches only the selected ID, version and high-water mark. A
missing or malformed index is rebuilt from the note files at launch. The
dynamic control ID `note-N` uses the persistent number, not the visible row.

On first launch with a legacy `note.txt`, plain text becomes note 1; `NOTES/1`
plus LF and JSON is imported as a notebook. The original stays untouched.
`note-imported` is written last so an interrupted import can resume. Conflicting
files, malformed legacy data or unreadable notes block writes. A UI draft
stores only the selection, current note, unsaved changes and view state;
drafts over 65,536 encoded bytes are not restored.

After a dev build, run the relevant check for your target. For example, on an isolated X11 display:

```sh
agent/ui.py ui examples/notes/library.json --on linux
/usr/bin/python3 examples/notes/storage.py linux
```

The trace searches for the last row, saves two notes, reopens, cancels and
confirms deletion, and reopens again to check the other note survived.
The storage check also needs the headless dev build for import and size-limit
checks. It then searches 1,000 files of 2,048
bytes each, edits and saves the last, sends SIGKILL, verifies every file after
reopen and removes the index to test recovery.
