# Layout: rows, columns and scrolling

Start with one root column (`v.col`) filling the available height. `v.row`
arranges children horizontally. A `ui.Box` controls sizing and spacing.
Use `gap` between siblings and `pad` in a style for edge space. Add styles
with `v.style` during draw; do not store StyleId across frames. Use
`ui.StyleId.none()` for default text. After a title call `v.describe_heading()`.

The host handles safe areas. At `env.size` Compact (under 600 logical pixels)
prefer one pane; at Regular show a sidebar and detail. Keep the editor in
the same keyed ancestors in both layouts so the manifest path still resolves.
Respect `env.dark`, `env.text_scale` and `env.reduced_motion`. Test narrow
labels and a visible keyboard. If a row clips, stack its children rather
than shrinking the text. Host tracking of preferences varies by target.

Use `v.scroll` for overflow; give it bounded height. See the lists guide for
the same builder syntax and the Blood guide for a complete root column.
Search `paper` for theme colors, `kit_button` for styled actions,
`kit_item` for selectable rows and `notice` for a title with an explanation.

## Paper panes

For a two-pane app, use `kit_page` as the root row. Inside it,
`kit_navigation` chooses which panes to show. `kit_sidebar` fills compact
windows or uses a 264-point rail at Regular size. `kit_detail` pads the
editor area. Pass `short` to both to reduce spacing in low windows.
These builders keep the supplied key without adding another container.

`kit_heading(mut v, "title", title, p, .Section)` includes heading semantics;
use `.Page` for a larger title. `kit_stripe` draws a decorative accent.
See `draw`, `sidebar` and `detail` in `examples/notes/app.blood`.

Upgrade note: kit declarations share your app namespace. Rename any local
`kit_page`, `kit_sidebar`, `kit_detail`, `kit_heading`, `kit_stripe` or
`HeadingKind` declarations that would collide.
