# Blood 0.0.24

Work from the app directory. Edit `.blood` sources or `app.json`, not generated files.
`{{name}} ui source` maps functions and IDs without building; `{{name}} docs TOPIC` searches offline docs.

Keep keys stable. `draw` declares UI; `on` updates state and queues effects.
New siblings beside a mapped control resolve automatically after rebuild.
Run `{{name}} check` and one `{{name}} ui run --on TARGET --build ...` with disposable data.
