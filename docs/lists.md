# Lists: identify rows by data

Use a `Vec` of records for small collections. Assign each record an immutable
ID when created. Use that ID in the row key and message payload, not the
display name or current position. Child keys only need to be unique within
their parent. In `on`, find the record again; ignore messages for deleted
items. Empty data should draw an explanation or an Add button.

The complete Blood guide app adds records with `push`, renders one button
per item and handles `Pick(u64)` by finding the current record. For a
longer list replace its loop in `draw` with a call to `draw_items` below.
Keep scrolling outside the loop. Mutate a vector through its index;
changing a loop variable is not an update to the underlying element.

```blood
fn rename_item(mut items: Vec<Item>, id: u64, title: str) {
    for i in 0..items.len() {
        if items[i].id == id { items[i].title = title.clone(); return }
    }
}
fn draw_items(items: Vec<Item>, mut v: ui.View<Msg>) {
    v.scroll("items", ui.Box { h: .Fill }) { mut v =>
        for item in items {
            v.button("item${item.id}", item.title, .Pick(item.id))
        }
    }
}
```
