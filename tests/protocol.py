#!/usr/bin/python3
import contextlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent"))
from ui import Host, OUTPUT


def reject(host, step, reason):
    try:
        host.step(step)
    except ValueError as error:
        assert reason in str(error), error
    else:
        raise AssertionError(step)


binary = OUTPUT / "headless/dev/notes/Notes"
bad = subprocess.run([binary], env={**os.environ, "APP_AGENT_TOKEN": "a" * 64},
                     input=b"b" * 64 + b"\n{}\n", capture_output=True, timeout=6)
assert not bad.stdout and not bad.returncode
with tempfile.TemporaryDirectory() as tmp, contextlib.closing(Host("headless", tmp)) as host:
    host.open()
    frame = host.step({"op": "see"})
    ref = next(n["ref"] for n in frame["nodes"] if n["id"] == "text")
    host.step({"op": "tap", "target": {"ref": ref}})
    host.step({"op": "type", "target": "text", "text": "abc\ndef"})
    draft = Path(tmp, "draft")
    draft.write_bytes(bytes(host.request("snapshot", {})["snapshot"]))
    assert 0 < draft.stat().st_size <= 65536
    os.environ["APP_DRAFT_FILE"] = str(draft)
    assert host.step({"op": "reopen"})["text"] == "abc\ndef"
    del os.environ["APP_DRAFT_FILE"]
    reject(host, {"op": "tap", "target": {"role": "editor", "name": "Note"}}, "ambiguous")
    reject(host, {"op": "wait", "until": {}, "timeout_ms": 10}, "invalid")
    reject(host, {"op": "wait", "until": {"status": "Saved"}, "timeout_ms": 60}, "pending")
    host.step({"op": "reopen"})
    reject(host, {"op": "tap", "target": {"ref": ref}}, "stale")
    Path(tmp, "note.txt").mkdir()
    assert host.step({"op": "tap", "target": "save"})["status"] == "Save failed"
    assert host.step({"op": "reopen"})["status"] == "Read failed"
print("PASS: auth, ambiguous and stale targets, bounded waits, read and write errors")
