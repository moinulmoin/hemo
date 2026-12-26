"""Time a warmed-toolchain clean release and a single visible label edit."""

import subprocess
import sys
from pathlib import Path
from time import perf_counter as now

ROOT = Path(__file__).resolve().parents[1]


def path(s):
    return ROOT / s.replace("{out}", "." + (ROOT / "tools/name").read_text().strip())


def command(argv, cwd):
    subprocess.run(argv, cwd=cwd, check=True, stdout=sys.stderr)


def build(spec, emit):
    cwd = path(spec["cwd"])
    source = path(spec["source"])
    original = source.read_bytes()
    before, after = (text.encode() for text in spec["edit"])
    if original.count(before) != 1 or b"\n" in before + after:
        raise ValueError("expected one unambiguous source line")
    command(spec["clean"], cwd)
    start = now()
    command(spec["build"], cwd)
    emit("clean_ms", (now() - start) * 1000)
    try:
        source.write_bytes(original.replace(before, after))
        start = now()
        command(spec["build"], cwd)
        emit("change_ms", (now() - start) * 1000)
    finally:
        source.write_bytes(original)
    command(spec["build"], cwd)
