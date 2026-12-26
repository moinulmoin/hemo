---
name: blood-app
description: Build, change and verify a native Blood 0.0.24 app with app.blood and app.json. Use for UI, state, editor, device requests, tests or packaging.
---

1. Inspect both files. Preserve the six callbacks and `Msg.Host(Event)`.
   Search `{{name}} docs blood` for syntax and `{{name}} docs state` for bindings.
   For a specific control run `{{name}} ui source ID` offline and read the
   returned function first. `{{name}} docs notes` maps common Notes edits.
2. Start with a user action and its expected result. Add a message, handle it
   in `on`, and bind a keyed control in `draw`. Search `{{name}} docs layout`,
   `{{name}} docs lists` or `{{name}} docs text` as needed.
3. For effects, consult `{{name}} docs requests` and `{{name}} docs files`.
   Check error and stale-result paths before updating visible status.
4. Run `{{name}} check --app . --json`. Fix the first error in app sources,
   not generated files. Consult `{{name}} docs testing` to exercise the flow.
5. Consult `{{name}} docs packaging` before a release. Report target, artifact,
   signing status, tests run and anything unverified.
