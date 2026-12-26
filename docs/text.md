# Text: input, selection and replacement

Use `v.text` for a label. For editable multiline text, store an Editor
in State. Set app.json `editors` to an array of objects: `field` names the
State field; `path` joins every parent key and the editor key with `/`.
Make leaf keys unique. The Blood guide uses `entry` at `root/text`.

Initialize with `editor` using text and two UTF-8 byte offsets (anchor,
caret). To start at the end, use the string's `.len` for both. Use LF for
line breaks. Do not split a multibyte character. In `draw`, pass the leaf
key and an accessible label to `show_editor`. In `on`, forward the single
field's `.Host(.Edit(change))` to `apply_edit` with mutable editor and cmds.
False may mean only selection changed: keep the updated editor but don't
mark the document dirty.

Read the current buffer with `editor_text` and its selection with
`editor_selection`. For a programmatic replacement use `replace_editor`
so stale native events cannot overwrite it. If typing doesn't work, check
the manifest path against actual keys, focus the control before typing
and test composition on the target. Headless typing is not an IME test.
