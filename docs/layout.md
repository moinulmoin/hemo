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
