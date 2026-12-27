"""Collect all fenced examples into one app for docs/check."""

import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
from search import search

for term in ("state", "layout", "lists", "text", "files", "requests", "testing", "packaging", "blood", "dev", "notes"):
    assert [item["path"] for item in search(term)] == [f"docs/{term}.md"], term
assert [item["title"] for item in search("Ticket")] == ["Ticket"]
assert "```blood" not in search("blood")[0]["text"]
assert "```blood" in search("blood-example")[0]["text"]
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

src = Path(sys.argv[1])
src.mkdir()
(src / "app.blood").write_text("\n".join(blocks), encoding="utf-8")
(src / "app.json").write_text(json.dumps(dict(
    namespace="notes", name="Demo", id="app.demo", session="session",
    status="status", focus="focus", editors=[dict(field="entry", path="root/text")])))
print(len(blocks))
