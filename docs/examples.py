"""Collect all fenced examples into one app for docs/check."""

import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
from search import search
from recipes import DRAW, ON, ACTIONS
from hints import suggestion
from search import SLUG, call

for term in ("state", "layout", "lists", "text", "files", "requests", "testing", "packaging", "blood", "dev", "notes", "platforms"):
    assert [item["path"] for item in search(term)] == [f"docs/{term}.md"], term
assert [item["title"] for item in search("Ticket")] == ["Ticket"]
assert not search("nosuchsymbol123")
assert "Ticket" in {item["title"] for item in search("api")}

blocks = []
for folder in ("docs", "skills"):
    for path in sorted(Path(folder).rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        matches = re.findall(r"^```blood\n(.*?)^```$", text, re.M | re.S)
        if text.count("```") != 2 * len(matches):
            sys.exit(f"{path}: only fenced Blood examples are supported")
        blocks.extend(matches)
assert blocks and blocks[0].startswith("namespace notes")

api = search("api")
names = {item["title"] for item in api}
assert len(names) == len(api)
for item in api:
    assert item["platforms"], item
    if "fn " in item["text"][:7]:
        assert call(item), item
for query, expected in {
    "width": "ui.View.width", "screen size": "ui.View.width", "env.width": "ui.View.width",
    "shortcut": "ui.View.key", "ctrl": "ui.View.key", "row height": "ui.View.row",
    "colour": "ui.View.style", "list": "ui.View.list", "timer": "ui.Cmds.after",
    "read file": "DeviceAction.ReadFile", "clipboard": "DeviceAction.ReadClipboard",
    "write setting": "DeviceAction.SetSetting", "v.text()": "ui.View.text",
    "narrow and wide layout": "Env", "back button": "can_back",
    "Cmd or Ctrl": "ui.View.key", "touch": "kit_button",
}.items():
    result = search(query)[0]
    assert result["title"] == expected and result["example"], query
for message, query in {
    "unknown_field: no `width` field on hello.Env: it has": "width",
    "dot_call: no method `.buton` on `ui.View<hello.Msg>`": "ui.View.button",
    "unknown_field: no variant `ClipboardRead` on hello.DeviceAction: it has": "DeviceAction.ReadClipboard",
    "extra_struct_field: height (hello.draw)\n10 | ui.Box { height: .Fill }": "row height",
    "unbound_name: kit_buton is not bound": "kit_button",
}.items():
    assert suggestion("[check] rejected " + message).endswith(f"{SLUG} docs {query}"), message
assert not suggestion("rejected unknown_field: no `width` field on hello.State: it has")
assert not (DRAW.keys() | ON.keys()) - names
assert {n.split(".")[1] for n in names if n.startswith("DeviceAction.")} == ACTIONS.keys()
draw_calls = []
on_calls = []
for n, (name, (_, code)) in enumerate({**DRAW, **ON}.items()):
    params = ("s: State, env: Env, mut v: ui.View<Msg>" if name in DRAW else
              "mut s: State, msg: Msg, mut cmds: ui.Cmds<Msg>, mut out: Vec<Request>, ticket: Ticket")
    blocks.append(f"fn example_{n}({params}) {{\n{code}\n}}")
    if name in DRAW:
        draw_calls.append(f"v.begin()\nexample_{n}(s, env, mut v)")
    else:
        on_calls.append(f"example_{n}(mut s, .Add, mut cmds, mut out, Ticket {{ session: 1, id: {n} }})")

src = Path(sys.argv[1])
src.mkdir()
smoke = Path("tools/smoke.blood").read_text()
setup = """let v = ui.View.new<Msg>(100, 300.0, 500.0)
let env = Env { platform: .Headless }
let cmds = ui.Cmds.new<Msg>()
let out: Vec<Request> = []
"""
assert smoke.count("    0u8\n}") == 1
(src / "test.blood").write_text(smoke.replace("    0u8\n}", setup + "\n".join(draw_calls + on_calls) + "\n0u8\n}"))
(src / "app.blood").write_text("\n".join(blocks), encoding="utf-8")
(src / "app.json").write_text(json.dumps(dict(
    namespace="notes", name="Demo", id="app.demo", session="session",
    status="status", focus="focus", editors=[dict(field="entry", path="root/text")])))
print(len(blocks))
