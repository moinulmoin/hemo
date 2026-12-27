#!/usr/bin/python3
import contextlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent"))
from ui import Host, OUTPUT
from generate import declarations


def reject(host, step, reason):
    try:
        host.step(step)
    except ValueError as error:
        assert reason in str(error), error
    else:
        raise AssertionError(step)


with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    panel = 'fn panel(mut v: ui.View<Msg>) {\n    v.button("next", "Next", .Next)\n}\n'
    (directory / "panel.blood").write_text(panel)
    (directory / "test.blood").write_text(panel)
    assert declarations(directory)[1]["next"] == ("panel.blood", 2, "panel")
    (directory / "panel.blood").write_text('v.row("bar", box) { mut v =>\n    v.button("go", "Go", .Go)\n    v.button("next", "Next", .Next)\n}')
    (directory / "ids.json").write_text('{"go":"root/bar/go"}')
    assert declarations(directory)[0]["root/bar/next"] == "next"
    (directory / "ids.json").write_text('{"go":"root/bar/go","other":"second/bar/go"}')
    assert "root/bar/next" not in declarations(directory)[0]
    (directory / "panel.blood").write_text('fn sidebar(mut v: ui.View<Msg>) {\n    form_row(mut v, "footer", count, p) { mut v =>\n        kit_button(mut v, "theme", "Light", .Theme, p, .Ghost)\n        kit_button(mut v, "export", "Export", .Export, p, .Ghost)\n    }\n}\n')
    (directory / "ids.json").write_text('{"theme":"root/sidebar/footer/theme"}')
    assert declarations(directory)[0]["root/sidebar/footer/export"] == "export"
    assert declarations(directory)[1]["export"] == ("panel.blood", 4, "sidebar")
    (directory / "panel.blood").write_text('fn sidebar(mut v: ui.View<Msg>) {\n    v.col("sidebar", box) { mut v =>\n        kit_button(mut v, "save", "Save", .Save, p, .Primary)\n        kit_button(mut v, "info", "Info", .Info, p, .Secondary)\n        show_editor(s.entry, mut v, "text", "Note")\n    }\n}\n')
    (directory / "ids.json").write_text('{}')
    (directory / "app.json").write_text('{"namespace":"app","name":"App","id":"app.test","editors":[{"field":"entry","path":"root/sidebar/text"}]}')
    assert declarations(directory)[0]["root/sidebar/info"] == "info"
    def find(*args):
        return subprocess.run([sys.executable, "agent/ui.py", "ui", "source", "--find", *args],
                              env={**os.environ, "APP_DIR": tmp}, capture_output=True, text=True)

    (directory / "app.blood").write_text('struct Data {\n    total: u64\n}\n')
    matches = find("TOTAL:", '"save"', "Save")
    assert matches.returncode == 0
    assert matches.stdout.splitlines() == [
        "app.blood:2 Data | total: u64",
        'panel.blood:3 sidebar | kit_button(mut v, "save", "Save", .Save, p, .Primary)',
    ]
    assert find("next").returncode == 1
    for invalid in (find("save", "--json"), find()):
        assert invalid.returncode == 1
        assert json.loads(invalid.stdout)["failure"]["code"] == "InvalidArguments"
    (directory / "many.blood").write_text("// shared\n" * 41)
    limited = find("shared").stdout.splitlines()
    assert len(limited) == 41 and limited[-1] == "More matches; narrow the search."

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
    host.step({"op": "wait", "until": {"control": "save", "name": "Save"}, "timeout_ms": 1000})
    reject(host, {"op": "wait", "until": {"control": "save", "name": "Missing"}, "timeout_ms": 80}, "pending")
    reject(host, {"op": "wait", "until": {"status": "Saved"}, "timeout_ms": 60}, "pending")
    host.step({"op": "reopen"})
    reject(host, {"op": "tap", "target": {"ref": ref}}, "stale")
    manifest = json.loads(Path("examples/notes/app.json").read_text(encoding="utf-8"))
    per_note = bool(manifest.get("launchFiles"))
    Path(tmp, "file-note-1" if per_note else "note.txt").mkdir()
    host.step({"op": "tap", "target": "save"})
    assert host.step({"op": "wait", "until": {"status": "Save failed"}, "timeout_ms": 2500})["status"] == "Save failed"
    if per_note:
        Path(tmp, "file-note-index").mkdir()
    host.step({"op": "reopen"})
    assert host.step({"op": "wait", "until": {"status": "Read failed"}, "timeout_ms": 2500})["status"] == "Read failed"

batch = subprocess.run([sys.executable, "agent/ui.py", "ui", "run", "--json", "tap text", "type text two words",
                        "expect status Edited", "see"], capture_output=True, text=True, check=True, timeout=10)
rows = [json.loads(line) for line in batch.stdout.splitlines()]
assert len(rows) == 4 and rows[-1]["result"]["text"] == "two words"


def rpc(server, method, **params):
    request = dict(jsonrpc="2.0", id=1, method=method, params=params)
    server.stdin.write(json.dumps(request) + "\n")
    server.stdin.flush()
    return json.loads(server.stdout.readline())["result"]


with subprocess.Popen([sys.executable, "agent/ui.py", "mcp"], stdin=subprocess.PIPE,
                      stdout=subprocess.PIPE, text=True) as server:
    assert "tools" in rpc(server, "initialize")["capabilities"]
    assert {tool["name"] for tool in rpc(server, "tools/list")["tools"]} == {"ui", "record", "replay", "source"}
    ids = ["save", "note-3", "missing"]
    lookup = rpc(server, "tools/call", name="source", arguments={"ids": ids})
    rows = [json.loads(item["text"]) for item in lookup["content"]]
    assert lookup["isError"] and rows[2]["failure"]["code"] == "UnknownSource"
    for row, function, key in zip(rows, ["detail", "sidebar"], ['"save"', '"note-${row.id}"']):
        result = row["result"]
        assert result["function"] == function
        assert key in Path(result["file"]).read_text(encoding="utf-8").splitlines()[result["line"] - 1]
    cli = subprocess.run([sys.executable, "agent/ui.py", "ui", "source", *ids],
                         capture_output=True, text=True, timeout=5)
    assert cli.returncode == 1 and [json.loads(line) for line in cli.stdout.splitlines()] == rows
    steps = [{"op": "tap", "target": "text"}, {"op": "type", "target": "text", "text": "abc"}]
    for step in steps:
        result = rpc(server, "tools/call", name="ui", arguments={"steps": [step]})
        assert not result["isError"], result
    assert json.loads(result["content"][0]["text"])["result"]["text"] == "abc"
    result = rpc(server, "tools/call", name="record", arguments={"steps": steps})
    trace = json.loads(result["content"][-1]["text"])
    trace["steps"][1]["expect"]["text"] = "mismatch"
    result = rpc(server, "tools/call", name="replay", arguments={"steps": trace["steps"]})
    failure = json.loads(result["content"][-1]["text"])["failure"]
    assert failure["code"] == "Mismatch" and failure["step"] == 2
    assert failure["action"] == "type" and failure["control"] == "text"
    assert failure["source"].startswith("examples/notes/app.blood:")
    server.stdin.close()
    assert server.wait(timeout=6) == 0
print("PASS: auth, targets, waits, storage errors, snapshot, MCP session and first replay mismatch")
