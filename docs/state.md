# State and messages

Start from the blank template. Keep `namespace` identical to app.json.
The generator puts the runtime beside your code; do not import host modules.
Look up any callback name offline for its exact signature.

Use `new DIR --template blank` for a counter or `new DIR --template notes`
for an editor. In app.json use a lowercase namespace starting with a letter,
a display `name` starting with a letter, and a lowercase reverse-DNS `id`.
Use only alphanumeric components in the ID. An optional `icon` must point
to a file inside the project. Changing an identifier can change where the
installed app finds its data.

1. `init` returns State from Launch. Copy `launch.session` into the session
   field if you issue requests. Preserve any `read_error`.
2. Give Msg one variant per action plus `Host(Event)`. Store owned, cloneable
   data only. Never retain the view, commands or a borrowed slice.
3. `draw` reads State and Env to declare controls. `on` receives one Msg,
   mutates State and queues requests. Handle relevant Host variants and
   give the rest a wildcard arm.
4. `can_back` should only return true if `on` handles `.Host(.Back)`,
   e.g. by closing the detail pane. Otherwise delegate to the system.
5. `save` and `load` are UI snapshots, not the file service. Return an
   empty vector and `.None` respectively to opt out. Never persist tickets.

The app.json fields `session`, `status` and `focus` name State fields
(u64, str and bool respectively), not initial values. Bind `status` to
make results visible to a test. Omit unused bindings, including `editors`
for an app with no text field.

`underTitlebar` is a macOS-only boolean in app.json (default `false`). When
false, the runtime pads the root declaration by `env.safe_top` so content
starts below the title bar; when true, the app draws edge to edge and applies
the inset itself. See the layout guide for `env.safe_top`, including full
screen and the 0.1.0 upgrade note.
