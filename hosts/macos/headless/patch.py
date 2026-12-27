from pathlib import Path
import subprocess
import sys

parts = Path("patches/linux-host.patch").read_text().split("diff --git ")
shared = "".join("diff --git " + part for part in parts
                 if part.startswith("a/pkg/ui/") and part.split(" ", 1)[0].endswith(".blood")
                 and not part.startswith("a/pkg/ui/package.blood "))
if shared:
    subprocess.run(["patch", "-p1"], cwd=sys.argv[1], input=shared, text=True, check=True)
