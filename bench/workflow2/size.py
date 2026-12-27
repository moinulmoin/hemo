"""Run on the four staged pristine roots, not on the SDK or example tree."""

import json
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
    print(json.dumps({"app": app, "files": sizes, "total": sum(sizes.values())}))
