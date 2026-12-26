---
name: blood-app
description: Edit and test native Blood 0.0.24 apps.
---

1. Locate the control with `{{name}} ui source ID`. Read its function and message handler first.
2. Preserve `Msg.Host(Event)` and the app callbacks. Match request replies to pending tickets. Draft snapshots are not durable saves.
3. Use `{{name}} ui run --on TARGET --build 'tap ID' 'expect ID NAME'` with disposable data. See `{{name}} docs testing`. Don’t replay a passing native check headlessly unless requested.
