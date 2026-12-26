# Notes: where to edit

Find the function below and read only that function first. Paths are
relative to the SDK checkout. For a project created from the Notes template,
edit its own app.blood instead of the example. Never edit generated copies.

For keyed controls, run `ui source save text` first. It locates the
declaration in the app without building or launching it. If the change
belongs inside a shared widget, use the kit function below instead.

| Change | File | Function |
| --- | --- | --- |
| Sidebar row height | kit/paper.blood | `kit_item`: fixed button height |
| Search hint | kit/paper.blood | `kit_search`: text field label |
| Blank note titles | examples/notes/app.blood | `note_number`: update all four padding branches. `note_title` calls it for empty text. |
| Save caption or editor label | examples/notes/app.blood | `detail`: find `kit_button` or `show_editor`; keep the `save` and `text` keys stable. |

Kit edits affect other apps using the same SDK. If only one app should
change, prefer an app-local control. When changing blank titles, check
search too: it also uses `note_number`. Run `check` and verify the changed
label or bounds with `ui see` on a freshly built dev target.
