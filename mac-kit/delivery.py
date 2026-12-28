import hashlib
import json
from pathlib import Path
import shutil
import sys

dest = Path(sys.argv[1])
for name in ("README.md", "compare.py"):
    shutil.copy2(Path(__file__).with_name(name), dest / name)
archive = dest / "electron.zip"
manifest = dest / "build.json"
report = json.loads(manifest.read_text())
data = archive.read_bytes()
assert len(data) == report["apps"]["electron"]["zip_bytes"]
report["apps"]["electron"]["sha256"] = hashlib.sha256(data).hexdigest()
manifest.write_text(json.dumps(report, indent=2) + "\n")
for i, suffix in enumerate("abcd"):
    (dest / ("electron.zip." + suffix)).write_bytes(data[i*30000000:(i+1)*30000000])
assert len(data) == sum(p.stat().st_size for p in dest.glob("electron.zip.?"))
archive.unlink()
with (dest / "SHA256SUMS").open("w") as f:
    for p in sorted(dest.iterdir()):
        if p.name != "SHA256SUMS":
            print(hashlib.sha256(p.read_bytes()).hexdigest(), " " + p.name, file=f)
