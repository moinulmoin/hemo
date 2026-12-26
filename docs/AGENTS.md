# Working on this Blood app

Use Blood **0.0.24**. Run `{{name}} docs state` for the app contract,
`{{name}} docs blood` for syntax, or search by symbol, e.g. `{{name}} docs Ticket`.
`{{name}} docs api` prints the full app API directly from installed sources.
All searches work offline. See `.agents/skills/blood-app/SKILL.md`.

Edit `app.blood` and `app.json`, never the generated target directories.
Keep the namespace in sync. Draw declares controls; only `on` changes state and
queues effects. Keep control keys stable across frames. Never treat pause or
a UI snapshot as a durable save.

Run `{{name}} check --app . --json` after edits. See `{{name}} docs dev`
for Mac, Linux, Android and simulator launch commands. Verify the changed behavior
with a headless trace and the intended host before claiming native support.
Use disposable data: recordings include app text. Report unsupported targets
and signing gaps rather than substituting another platform.
