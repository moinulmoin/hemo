# Notes: where to edit

Find the function below and read only that function first. Paths are
relative to the SDK checkout. For a project created from the Notes template,
edit its own sources instead of examples/notes. Never edit generated copies.

For keyed controls, run `ui source` first for a one-line-per-function
outline, or `ui source save text` for exact line numbers without building.
If the change belongs inside a shared widget, use the kit function below instead.

| Change | File | Function |
| --- | --- | --- |
| UI, shortcuts, control IDs and events | examples/notes/app.blood | Start with `draw` or `on`; `detail` owns editor actions. |
| Filtering, titles and selection | examples/notes/notebook.blood | Look for `note_title`, `matching_rows` and `select_note`. |
| Disk reads, writes and migration | examples/notes/note_store.blood | Follow `legacy_book`, `persist` and `finish_write`; see `docs documents` for the shared store. |
| Draft restoration | examples/notes/note_draft.blood | Check the snapshot version and fields. |
| Shared controls | kit/paper.blood | Start with `kit_item`, `kit_search` or `kit_button`. |
| Palette and styles | kit/theme.blood | Start with `paper`. |

Kit edits affect other apps using the same SDK. If only one app should
change, prefer an app-local control. Run `check` and one
`ui run --on TARGET --build ...` with disposable data.
