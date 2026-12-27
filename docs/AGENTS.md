# Blood 0.0.24

Work from the app directory. Edit `.blood` sources or `app.json`, not generated files.
`{{name}} ui source` maps functions and IDs without building.
Before guessing a field or reading the SDK, run `{{name}} docs WORDS` for signatures and examples.
Try `{{name}} docs screen size`, `{{name}} docs timer`, `{{name}} docs write file` or `{{name}} docs v.row`.
`{{name}} docs platforms` covers layout, touch, shortcuts and Back.
`{{name}} build --target all --dev` lists artifacts and skips for all five OS targets.

Keep keys stable. `draw` declares UI; `on` updates state and queues effects.
New siblings beside a mapped control usually resolve after rebuild; helpers that insert extra inner containers (like `kit_dialog`), unmapped containers, or ambiguous parents need an entry in `ids.json`.
Run `{{name}} check` and one `{{name}} ui run --on TARGET --build ...` with disposable data.
