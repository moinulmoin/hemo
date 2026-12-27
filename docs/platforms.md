# One app, five platforms

Keep one State, Msg, draw and on. Branch on capability or available space,
not on a guessed device model. `docs SYMBOL` includes platform notes.

- **Narrow and wide:** `env.size` is Compact below 600 logical pixels,
  Regular otherwise. For a custom breakpoint use `v.width()` in `draw`.
  Read `v.height()` for the available height; `env.height` may be zero on
  desktop. The host handles insets. Preserve keys across resize or rotation.
  See `docs layout` and `docs kit_navigation`.
- **Mouse and touch:** use labelled buttons for both. `kit_button` gives
  a 44-point height; allow room for larger text. Do not make an action
  depend on hover, right-click or a keyboard. Use a bounded scroll area
  so the last control stays reachable with the phone keyboard open.
- **Shortcuts:** use `v.key` before the root for a window binding.
  Set `cmd: true` on all desktops: Command on macOS, Ctrl on Windows/Linux.
  `ctrl: true` means Mac Control or Windows/Super, **not** PC Ctrl.
  `opt` means Alt/Option.
  Use `v.on_key` after a control for a focused binding. Leave editing
  commands to the focused field. Keep the same action tappable on phones.
  See `docs shortcut` and `docs text`.
- **Back:** show a button on detail pages, especially on iPhone. Return
  true from `can_back` only when the app can handle dismissal. Route
  `.Host(.Back)` to the same transition as the button. This enables
  desktop Escape and Android system Back. See `docs back button`.
- **Editors:** declare `editors` paths in app.json. Test native composition
  on Apple, Windows and Android and IBus on Linux. Do not assume a
  headless typing test covers IME, keyboard insets or screen readers.
- **Files:** use app keys on all five, never concatenate OS paths.
  `save` and `load` are drafts. Confirm a durable write via its ticket,
  then test a cold reopen. See `docs files` and `docs requests`.
- **Build:** `oneg build --target all --dev` tries all five, not headless.
  macOS builds Apple apps, Windows and Android with the right SDKs;
  Linux builds Linux, Windows and Android; Windows builds Windows.
  Use `docs packaging` before sharing a release.
- **Live reload:** run `oneg dev` on Linux/macOS for in-window swaps.
  Phone targets reinstall; Windows launches once. See `docs live reload`.
