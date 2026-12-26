import json
from pathlib import Path
import sys

packages = {
    "wgpu-native 29.0.1.1": Path.cwd(),
    "webgpu-headers 673658bc": Path("ffi/webgpu-headers"),
}
for line in Path("build.jsonl").read_text().splitlines():
    item = json.loads(line)
    if item["reason"] == "compiler-artifact":
        root = Path(item["manifest_path"]).parent
        if "registry" in root.parts:
            packages[root.name] = root

with open("NOTICES.txt", "w", encoding="utf-8") as out:
    rust = Path(sys.argv[1]) / "share/doc/rust"
    print("## Rust standard library, nightly 2026-02-12", file=out)
    print((rust / "COPYRIGHT-library.html").read_text(encoding="utf-8"), file=out)
    for name, root in sorted(packages.items()):
        print(f"\n## {name}\n", file=out)
        files = sorted(p for p in root.iterdir() if p.name.upper().startswith(
            ("LICENSE", "LICENCE", "COPYING", "NOTICE", "COPYRIGHT")) and p.is_file())
        if not files:
            print(f"No separate license file for {name}", file=sys.stderr)
            files = [root / "Cargo.toml"]
        for path in files:
            text = path.read_text(encoding="utf-8")
            if path.name == "Cargo.toml":
                text = "\n".join(line for line in text.splitlines() if line.startswith("license ="))
            print(text, file=out)
