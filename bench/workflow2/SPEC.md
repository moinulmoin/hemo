# Notes v2 — common starting behavior

Linux desktop, a private writable profile per launch series, 1× scale.
Start with 1,000 empty multiline notes in stable order, first selected.
Title = trimmed first line or Note 0001 … Note 1000. Show the title in
both the selected list row and detail heading. Highlight selection.

Filter the scrollable list immediately by case-insensitive substring of
title or body. Clearing restores all rows. A click opens the matching
note by identity. Typing updates both titles and filter results live.
Unsaved changes survive switching notes during the session.

Save explicitly writes the entire collection locally. Show Ready after load,
Edited on changes, Saved on completion unless newer edits exist. Surface
load/save failure. Restart restores saved bodies, not unsaved changes.
Storage encoding is implementation-specific; no preexisting schema to import.

At 600 logical pixels and above, show a left search/list pane (about 280
pixels, 48-pixel rows) beside detail (heading, status, Save, editor).
Below 600 show detail with a Notes button to reach the list; choosing a
row returns to detail. Resizing preserves edits and selection.

Evaluate ordinary short ASCII labels, multiline text and single-user,
sequential interactions. No add/delete, appearance settings, autosave,
crash recovery, sync, keyboard save shortcut or extra note attributes.
Use ordinary framework controls and styling, not identical pixels.
