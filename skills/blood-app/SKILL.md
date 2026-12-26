---
name: blood-app
description: Edit and test native Blood 0.0.24 apps.
---

1. Locate the control with `{{name}} ui source ID`. Read its function and message handler first.
2. Preserve `Msg.Host(Event)` and the app callbacks. Match request replies to pending tickets. Draft snapshots are not durable saves.
3. Test the changed flow with disposable data. `{{name}} docs testing` explains traces. A passing native check needn’t be replayed headlessly unless requested.
