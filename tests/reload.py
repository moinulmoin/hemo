import contextlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time


def xdo(*args):
    return subprocess.check_output(["xdotool", *map(str, args)], timeout=5, text=True).strip()


def node(host, key):
    return next(n for n in host.request("see", {})["nodes"] if n["id"] == key)


def top_note(host):
    return next(n["id"] for n in host.request("see", {})["nodes"] if n["id"].startswith("note-"))


def expect(host, text):
    for _ in range(100):
        frame = host.request("see", {})
        if frame["text"] == text:
            return
        time.sleep(.03)
    raise AssertionError((text, frame["text"]))


def exercise(watch, source):
    def change(code, kind):
        source.write_text(code)
        current, actual, info = next(watch)
        assert actual == kind, (actual, info)
        if kind == "failed":
            assert str(source) in info["message"], info
        if kind != "running":
            assert current is host
        return current

    original = source.read_text()
    host, kind, fields = next(watch)
    assert kind == "running", fields
    text = node(host, "text")
    if host.external:
        host.request("tap", text)
        time.sleep(.2)
        host.request("type", text, "draft")
    else:
        win = xdo("search", "--onlyvisible", "--pid", host.proc.pid).splitlines()[-1]
        xdo("windowactivate", "--sync", win)
        xdo("mousemove", "--window", win, round(text["x"]), round(text["y"]), "click", 1)
        xdo("type", "--delay", 50, "draft")
    expect(host, "draft")
    if not host.external:
        before = top_note(host)
        row = node(host, "note-4")
        xdo("mousemove", "--window", win, round(row["x"]), round(row["y"]), "click", "--repeat", 5, 5)
        time.sleep(.5)
        scrolled = top_note(host)
        assert before != scrolled
    changed = original.replace('"save", "Save"', '"save", "Store"')
    change(changed, "swapped")
    assert node(host, "save")["name"] == "Store"
    expect(host, "draft")
    if host.external:
        host.request("type", node(host, "text"), "x")
    else:
        import pyatspi
        assert top_note(host) == scrolled
        assert any(n.name == "Store" for app in pyatspi.Registry.getDesktop(0)
                   if app.get_process_id() == host.proc.pid for n in app)
        assert xdo("getactivewindow") == win
        xdo("type", "x")
    expect(host, "draftx")
    change(changed + "\nfn broken( {\n", "failed")
    expect(host, "draftx")
    change(original, "swapped")
    assert node(host, "save")["name"] == "Save"
    label = original.replace('"probe", "First"', '"probe", "Second"')
    change(label, "preview")
    assert node(host, "probe")["name"] == "Second"
    assert next(watch)[1] == "swapped"
    y = node(host, "probe")["y"]
    change(label.replace('gap: 13.0', 'gap: 43.0'), "preview")
    assert node(host, "probe")["y"] > y
    assert next(watch)[1] == "swapped"
    new = change(original.replace("struct State {", "struct State {\n    extra: bool = false"), "running")
    assert new.proc.pid != fields["pid"]
    expect(new, "draftx")
    print("PASS: live swap, focus, agent, failed edit, repair and draft restart")


with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "notes"
    shutil.copytree("examples/notes", src)
    app = src / "app.blood"
    app.write_text(app.read_text().replace('            kit_navigation(', '''            v.col("probes", ui.Box { gap: 13.0 }) { mut v =>
                v.button("spacer", "Top", .Theme)
                v.button("probe", "First", .Theme)
            }
            kit_navigation('''))
    os.environ["APP_CALLER"] = str(Path.cwd())
    sys.argv[1:] = ["dev", str(src), sys.argv[1]]
    sys.path.insert(0, "tools")
    import tasks
    with contextlib.closing(tasks.watch(Path(tmp) / "data")) as session:
        exercise(session, app)
