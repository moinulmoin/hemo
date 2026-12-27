"""Run on the four staged pristine roots, not on the SDK or example tree."""

import json
import re
import sys
from pathlib import Path

import tiktoken

WEB = ["web/index.html", "web/notes.js", "web/style.css"]
FILES = {
    "hemo": ["app.blood"],
    "tauri": WEB + ["src-tauri/src/main.rs", "src-tauri/build.rs"],
    "electron": WEB + ["main.js", "preload.js"],
    "flutter": ["lib/main.dart"],
}

enc = tiktoken.get_encoding("o200k_base")
for app, files in FILES.items():
    root = Path(sys.argv[1]) / app / "project"
    sizes = {}
    for name in files:
        content = (root / name).read_bytes()
        sizes[name] = len(enc.encode_ordinary(content.decode()))
    kit = {}
    if app == "hemo":
        source = root.parent / "sdk/kit"
        kit["theme"] = len(enc.encode_ordinary((source / "theme.blood").read_text()))
        paper = (source / "paper.blood").read_text()
        for name in (
            "kit_button",
            "kit_item",
            "kit_search",
            "notice",
            "kit_navigation",
        ):
            body = re.search(
                rf"^fn {name}<.*?^\}}\n", paper, re.MULTILINE | re.DOTALL
            ).group()
            kit[name] = len(enc.encode_ordinary(body))
    print(
        json.dumps(
            {
                "app": app,
                "files": sizes,
                "app_only": sum(sizes.values()),
                "kit": kit,
                "with_kit": sum(sizes.values()) + sum(kit.values()),
            }
        )
    )
