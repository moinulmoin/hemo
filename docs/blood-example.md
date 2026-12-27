# Complete Blood app example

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
fn save(_s: State) -> Vec<u8> { [] }
fn load(_bytes: [u8]) -> Option<State> { .None }
```
