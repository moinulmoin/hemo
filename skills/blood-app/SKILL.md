---
name: blood-app
description: Edit and test native Blood 0.0.24 apps.
---

1. Map the app with `{{name}} ui source` (or `{{name}} ui source ID ...`). Read only the named UI function and `on`.
2. Use `{{name}} docs WORDS` for calls and examples (try `keyboard shortcut`, `text field`, `colour` or `ui.Box`). Preserve `Msg.Host(Event)` and the app callbacks. Match request replies to pending tickets. Draft snapshots are not durable saves.
3. Verify once with `{{name}} ui run --on TARGET --build 'tap ID' 'expect ID NAME'` (quote `'type ID TEXT'`; tap first). Use disposable data; skip `--build` when the binary is current. Don’t replay a passing native check headlessly unless requested.
