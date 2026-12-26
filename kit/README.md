# Paper controls

`paper.blood` defines the controls. `theme.blood` defines the palette, text
styles and editor styling. The generator copies both into the app namespace.
Controls use Blood's `ui.View` and `ui.kit` and take owned messages or closures.

- `paper(dark)` selects paired surface and ink colors. Set both `bg` and
  `color` on the root style so `kit_editor_style` can inherit them.
- `kit_navigation` emits list and detail closures side by side inside a row
  or just the current pane in compact mode. It adds no ID prefix.
- `kit_search`, `kit_item`, `kit_button` and `form_row` provide the 44-point
  minimum control height; pass a stable key derived from the model, not the
  filtered row position. Use `v.scroll` for the list container.
- `notice` shows a heading and hint. `kit_dialog` replaces the active panes
  to ensure native editors are unmounted. Declare buttons in its choices
  closure; their paths are `<key>/card/choices/<button>`. Focus Cancel and
  handle Back in the app.

See `examples/notes/app.blood` and `ids.json` for declarations and paths.
