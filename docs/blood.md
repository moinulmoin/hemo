# Blood 0.0.24 for app authors

One namespace per app. Names are case sensitive. Use `str`, `bool`, `u64`
for counts/byte offsets and `f32` for layout. Interpolate with `${value}`.
Newlines separate fields; use commas between fields on one line. A trailing
expression returns the value; both branches of an expression need compatible types.
For multiple similar controls, see the lists guide before adding fields to
State. A vector of records and one message with an ID scale better than
one field and one message per control.

Use `let` even for a local you later update. A parameter is read-only unless
marked `mut`; also pass `mut` at the call. To keep a non-copy value after
storing it, use `.clone()`; otherwise `move` it on its final use. `str.len`
counts bytes; `Vec<T>.len()` is a method. A `[u8]` parameter borrows bytes.

Match an enum with `.Variant` patterns and `=>`. `.Some(value)` and `.None`
are Option cases. Check a case with `is`; do not compare payloads to strings.
Use `()` for a no-op. A view builder block takes `mut v =>` inside its braces.

This entire app fits a single-editor manifest with namespace `notes`,
session `session`, status `status`, focus `focus` and editor `entry` at `root/text`.
Adapt the namespace and bindings to the current project. It does not save.

```blood
namespace notes

struct Item { id: u64, title: str }
struct State {
    session: u64
    entry: Editor
    focus: bool = false
    status: str = "Ready"
    clicks: u64 = 0
    items: Vec<Item> = []
}
enum Msg { Add, Pick(u64), Host(Event) }
fn init(launch: Launch) -> State {
    State { session: launch.session, entry: editor(launch.text, 0, 0) }
}
fn can_back(_s: State) -> bool { false }
fn draw(s: State, env: Env, mut v: ui.View<Msg>) {
    v.col("root", ui.Box { h: .Fill, gap: 8.0 }) { mut v =>
        v.button("add", "Add", .Add)
        for item in s.items {
            v.button("item${item.id}", item.title, .Pick(item.id))
        }
        v.text("status", s.status, ui.StyleId.none())
        show_editor(s.entry, mut v, "text", "Draft")
    }
}
fn on(mut s: State, msg: Msg, mut cmds: ui.Cmds<Msg>, mut out: Vec<Request>) {
    match msg {
        .Add => {
            s.clicks += 1
            s.status = "Clicks: ${s.clicks}"
            s.items.push(Item { id: s.clicks, title: "Item ${s.clicks}" })
        }
        .Pick(id) => {
            for item in s.items {
                if item.id == id { s.status = item.title.clone() }
            }
        }
        .Host(.Edit(change)) => {
            if apply_edit(mut s.entry, change, mut cmds) { s.status = "Edited" }
        }
        _ => ()
    }
}
// No virtual list to measure; the host hands laid list rows to apps that have one.
fn sync_measured(mut _s: State, _decl: ui.engine.Decl, _laid: ui.engine.Laid) -> bool { false }

fn save(_s: State) -> Vec<u8> { [] }
fn load(_bytes: [u8]) -> Option<State> { .None }
```
