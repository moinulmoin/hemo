# Blood 0.0.24

Start in the app directory with `{{name}} ui source --find TEXT [TEXT ...]`.
Use labels or symbols together to see matching lines and enclosing declarations across `.blood` files.
Read only relevant ranges; edit app sources, not generated files. `{{name}} ui source` maps controls.
Use `{{name}} docs SYMBOL` for an exact signature or `{{name}} docs blood` for language basics.

Keep keys stable. `draw` declares UI; `on` updates state and queues effects.
New siblings beside a mapped control usually resolve after rebuild; helpers that insert extra inner containers (like `kit_dialog`), unmapped containers, or ambiguous parents need an entry in `ids.json`.
Run `{{name}} check` and verify in one running app with disposable data.
Use the project's own launcher if provided; otherwise `{{name}} ui run --on TARGET --build ...`.
