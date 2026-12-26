#!/usr/bin/python3
import contextlib
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "agent"))
from ui import Host


def wait(host, **expected):
    return host.step({"op": "wait", "until": expected, "timeout_ms": 10000})


def kill(host):
    proc = host.proc
    proc.kill()
    assert proc.wait(timeout=5) == -9
    host.close()
    host.open()
    assert host.proc.pid != proc.pid


def fixture(n):
    title = f"Journal {n:04d}\n"
    body = f"Observation {n:04d}: sunrise at the lake.\n" * 60
    return (title + body)[:2048]


def library(target):
    with tempfile.TemporaryDirectory() as tmp, contextlib.closing(Host(target, tmp)) as host:
        root = Path(tmp)
        for n in range(1, 1001):
            (root / f"file-note-{n}").write_text(fixture(n))
        index = root / "file-note-index"
        host.open()
        wait(host, text=fixture(1), pending=0)
        assert index.stat().st_size < 256
        host.step({"op": "tap", "target": "search"})
        host.step({"op": "type", "target": "search", "text": "Observation 1000"})
        host.step({"op": "tap", "target": "note-1000"})
        wait(host, text=fixture(1000))
        host.step({"op": "tap", "target": "text"})
        host.step({"op": "type", "target": "text", "end": True, "text": " revised"})
        edited = fixture(1000).replace("Journal 1000", "Journal 1000 revised")
        wait(host, text=edited)
        host.step({"op": "tap", "target": "save"})
        wait(host, status="Saved", pending=0)
        kill(host)
        frame = wait(host, text=edited, status="Ready")
        assert any(n["id"] == "title" and n["name"] == "Journal 1000 revised" for n in frame["nodes"])
        for n in range(1, 1001):
            assert (root / f"file-note-{n}").read_text() == (edited if n == 1000 else fixture(n))
        index.unlink()
        kill(host)
        wait(host, text=fixture(1), pending=0)
        assert json.loads(index.read_text())["selected"] == 1
        print(f"PASS {target}: 1000 × 2048 bytes, body search, edit, save, SIGKILL, reopen, all files, index rebuild")


def migration():
    with tempfile.TemporaryDirectory() as tmp, contextlib.closing(Host("headless", tmp)) as host:
        root = Path(tmp)
        legacy = "Old plain text\nDo not discard"
        (root / "note.txt").write_text(legacy)
        host.open()
        wait(host, status="Ready", pending=0, text=legacy)
        assert (root / "file-note-1").read_text() == legacy
        assert (root / "note.txt").read_text() == legacy
    with tempfile.TemporaryDirectory() as tmp, contextlib.closing(Host("headless", tmp)) as host:
        root = Path(tmp)
        rows = [{"id": 1001, "body": "New\n日本語"}]
        rows.extend({"id": n, "body": "First" if n == 1 else ""} for n in range(1, 1001) if n != 2)
        legacy = "NOTES/1\n" + json.dumps(dict(version=1, serial=1001, current=0, rows=rows))
        (root / "note.txt").write_text(legacy)
        host.open()
        wait(host, status="Ready", pending=0, text=rows[0]["body"])
        assert (root / "file-note-1").read_text() == "First"
        assert (root / "file-note-1001").read_text() == rows[0]["body"]
        assert (root / "file-note-gone-2").exists()
        (root / "file-note-1001").write_text("Changed after import")
        kill(host)
        frame = wait(host, status="Ready", text="Changed after import")
        assert all(n["id"] != "note-2" for n in frame["nodes"])
        assert (root / "note.txt").read_text() == legacy
        print("PASS legacy import: selection, deletion, Unicode, no reimport, untouched original")


def per_note_limit():
    with tempfile.TemporaryDirectory() as tmp, contextlib.closing(Host("headless", tmp)) as host:
        note = Path(tmp, "file-note-1")
        original = "Limit\n" + ("a" * 64 + "\n") * 1008 + "a" * 10
        assert len(original) == 65536
        note.write_text(original)
        host.open()
        wait(host, text=original, status="Ready", pending=0)
        host.step({"op": "tap", "target": "text"})
        host.step({"op": "type", "target": "text", "text": "x"})
        host.step({"op": "tap", "target": "save"})
        frame = wait(host, status="Too large")
        assert any("64 KiB per note" in n["name"] for n in frame["nodes"])
        assert len(frame["text"]) == 65537 and note.read_text() == original
        print("PASS 65537-byte edit: visible error, draft retained, 65536-byte file unchanged")


if __name__ == "__main__":
    migration()
    per_note_limit()
    for target in sys.argv[1:] or ["headless"]:
        library(target)
