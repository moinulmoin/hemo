#!/usr/bin/env python3
"""Generate the dataset assets the web and Flutter rivals load from dataset.json."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    text = (HERE / "dataset.json").read_text(encoding="utf-8")
    data = json.loads(text)
    compact = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    web = HERE / "web" / "dataset.js"
    web.write_text("window.MESSAGES_DATASET = " + compact + ";\n", encoding="utf-8")
    dart = HERE / "flutter" / "lib" / "dataset.dart"
    dart.parent.mkdir(parents=True, exist_ok=True)
    assert "'''" not in text and "$" not in text
    dart.write_text(
        "// Generated from dataset.json by gen_assets.py. Do not edit.\n"
        "const String messagesDatasetJson = r'''" + text + "''';\n",
        encoding="utf-8",
    )
    print("dataset assets: %d chats, %d lines" % (
        len(data["chats"]), sum(len(c["lines"]) for c in data["chats"])))


if __name__ == "__main__":
    main()
