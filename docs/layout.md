# Layout: rows, columns and scrolling

Start with one root column (`v.col`) filling the available height. `v.row`
arranges children horizontally. A `ui.Box` controls sizing and spacing.
Use `gap` between siblings and `pad` in a style for edge space. Add styles
with `v.style` during draw; do not store StyleId across frames. Use
`ui.StyleId.none()` for default text. After a title call `v.describe_heading()`.

In `draw`, `v.width()` and `v.height()` read the viewport in logical pixels
and request a redraw on resize. There is no `env.width`. For a fixed
dimension use `ui.Box { w: .Fixed(84.0), h: .Fixed(36.0) }`.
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

Use `kit_page` to pair the page background with the palette used by
`kit_heading`. For plain text on Paper, pass a style made with
`type_style(mut v, p.ink, 16.0, 0)`; the default text color can be too
close to the page color. See `docs kit_page`.

For a two-pane app, use `kit_page` as the root row. Inside it,
`kit_navigation` chooses which panes to show. `kit_sidebar` fills compact
windows or uses a 264-point rail at Regular size. `kit_detail` pads the
editor area. Pass `short` to both to reduce spacing in low windows.
These builders keep the supplied key without adding another container.

`kit_heading` includes heading semantics. This weather dashboard shows
the location rail only when both panes fit:

```blood
fn forecast(env: Env, mut v: ui.View<Msg>) {
    let p = paper(env.dark)
    let short = env.height > 0.0 && env.height < 220.0
    kit_page(mut v, "weather", p) { mut v =>
        if env.size is .Regular {
            kit_sidebar(mut v, "places", p, env, short) { mut v =>
                kit_heading(mut v, "city", "Lisbon", p, .Page)
            }
        }
        kit_detail(mut v, "today", env, short) { mut v =>
            kit_heading(mut v, "outlook", "Sunny, 24°C", p, .Section)
        }
    }
}
```

Upgrade note: the kit shares the namespace of every app, even those that
don't use Paper. Rename local declarations that collide with the new
reserved names `kit_page`, `kit_sidebar`, `kit_detail`, `kit_heading`
or `HeadingKind`.

## macOS title bar and `safe_top`

`env.safe_top` is the height of the macOS title bar area measured from
`NSWindow.contentLayoutRect`. In full screen it is a real `0` (it is `0` on
the other targets). Apps that opt out of drawing under the title bar get a
top padding of `env.safe_top` added to the root declaration by the runtime,
so content starts below the traffic-light buttons. An app that wants the
old edge-to-edge layout sets `underTitlebar` in app.json and applies the
inset itself where needed, as `kit_sidebar` does for its rail:

```blood
fn rail_inset(env: Env) -> f32 {
    if env.platform is .MacOS && under_titlebar() { env.safe_top } else { 16.0 }
}
```

Do not substitute a fallback for a measured `0` — full screen has no title
bar, so padding there leaves a visible gap. The initial value before the
first window exists may be the standard title bar height; it corrects itself
once the real window reports its layout.

Upgrade note for apps made with 0.1.0: without `underTitlebar`, root content
now starts below the title bar on macOS instead of at the top edge, and in
full screen it uses the full height. Add `"underTitlebar": true` to app.json
to keep the 0.1.0 edge-to-edge layout.
