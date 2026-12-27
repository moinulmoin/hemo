---
name: blood-app
description: Edit and test native Blood 0.0.24 apps.
---

1. Locate declarations and uses together with `{{name}} ui source --find TEXT [TEXT ...]`. Read relevant ranges only. For exact control IDs use `{{name}} ui source ID ...`.
2. Preserve `Msg.Host(Event)` and the app callbacks. Match request replies to pending tickets. Draft snapshots are not durable saves.
3. Verify once using the project's launcher or `{{name}} ui run --on TARGET --build 'tap ID' 'expect ID NAME'` (quote `'type ID TEXT'`; tap first). Use disposable data; skip `--build` when the dev binary is current. Don’t replay a passing native check headlessly unless requested.
