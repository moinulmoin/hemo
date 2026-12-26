# Notes: where to edit

Find the function below and read only that function first. Paths are
relative to the SDK checkout. For a project created from the Notes template,
edit its own sources instead of examples/notes. Never edit generated copies.

For keyed controls, run `ui source save text` first. It locates the
declaration in the app without building or launching it. If the change
belongs inside a shared widget, use the kit function below instead.

| Change | File | Function |
| --- | --- | --- |
| UI, shortcuts, control IDs and events | examples/notes/app.blood | Start with `draw` or `on`; `detail` owns editor actions. |
| Filtering, titles and selection | examples/notes/notebook.blood | Look for `Book`, `Note` and `note_title`. |
| Disk reads, writes and migration | examples/notes/note_store.blood | Follow the request and its completion. |
| Draft restoration | examples/notes/note_draft.blood | Check the snapshot version and fields. |
| Shared controls | kit/paper.blood | Start with `kit_item`, `kit_search` or `kit_button`. |
| Palette and styles | kit/theme.blood | Start with `paper`. |

Kit edits affect other apps using the same SDK. If only one app should
change, prefer an app-local control. Run `check` and verify the changed
label or bounds with `ui see` on a freshly built dev target.
