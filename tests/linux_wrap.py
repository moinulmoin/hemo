#!/usr/bin/python3
import os
import random
import subprocess
import sys
import time
from pathlib import Path
from subprocess import DEVNULL, Popen, check_output
from tempfile import TemporaryDirectory
import pyatspi

exe = Path(sys.argv[1]).resolve()
shots = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else Path("/tmp/linux-wrap-shots")
shots.mkdir(parents=True, exist_ok=True)
theme = "org.gnome.desktop.interface"
pid = None
win = None
scale = 1


def cmd(*args):
    return check_output(args, timeout=8, text=True).strip()


def await_value(fn, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = fn()
        if result:
            return result
        time.sleep(.05)
    raise TimeoutError(fn)


def accessible(name="Save"):
    for app in pyatspi.Registry.getDesktop(0):
        if app.name == "Notes" and app.get_process_id() == pid.pid:
            for obj in app:
                if obj.name == name:
                    return obj


def editor():
    return await_value(lambda: accessible("Note"))


def read_text():
    return editor().queryText().getText(0, -1)


def open_notes(value):
    global pid, win, scale
    scale = value
    subprocess.run(["xrdb", "-merge"], input="Xft.dpi: %d\n" % int(96 * scale), text=True, check=True)
    run = TemporaryDirectory()
    os.chdir(run.name)
    env = os.environ.copy()
    env["APP_FILES_DIR"] = run.name
    pid = Popen([exe], env=env, stdout=DEVNULL, stderr=DEVNULL)
    win = cmd("xdotool", "search", "--sync", "--onlyvisible", "--name", "^Notes$").splitlines()[-1]
    cmd("xdotool", "windowactivate", "--sync", win)
    cmd("xdotool", "windowsize", "--sync", win, "900", "600")
    await_value(lambda: accessible())
    time.sleep(.35)
    return run


def close_notes(run):
    global pid
    if pid:
        pid.kill()
        pid.wait()
        pid = None
    os.chdir("/")
    run.cleanup()


def click(x, y):
    cmd("xdotool", "mousemove", "--window", win, str(int(round(x * scale))),
        str(int(round(y * scale))), "click", "1")
    time.sleep(.07)


def layout_signature():
    obj = editor()
    x, y, w, h = obj.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
    text = obj.queryText()
    rows = max(1, int(round(h / 34.0)))
    starts = []
    ends = []
    for i in range(rows):
        yy = y + 34.0 * (i + 0.5)
        click(x + 2, yy)
        starts.append(text.caretOffset)
        click(x + w - 2, yy)
        ends.append(text.caretOffset)
    return rows, int(round(h)), tuple(zip(starts, ends))


def editor_width():
    return editor().queryComponent().getExtents(pyatspi.WINDOW_COORDS).width


def matches_fresh(label):
    before = layout_signature()
    text = read_text()
    original = editor_width()
    geometry = cmd("xdotool", "getwindowgeometry", "--shell", win)
    fields = dict(line.split("=", 1) for line in geometry.splitlines() if "=" in line)
    width, height = int(fields["WIDTH"]), int(fields["HEIGHT"])
    cmd("xdotool", "windowsize", "--sync", win, str(width - scale), str(height))
    await_value(lambda: editor_width() != original, timeout=2)
    time.sleep(.2)
    cmd("xdotool", "windowsize", "--sync", win, str(width), str(height))
    await_value(lambda: editor_width() == original, timeout=2)
    time.sleep(.3)
    assert read_text() == text, ("text changed during reflow", label, text, read_text())
    after = layout_signature()
    assert before == after, ("rows differ from fresh full layout", label, text, before, after)


def set_text(value):
    assert editor().queryEditableText().setTextContents(value)
    await_value(lambda: read_text() == value)
    time.sleep(.3)


def wait_changed(before, label, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        now = read_text()
        if now != before:
            time.sleep(.2)
            return now
        time.sleep(.05)
    raise AssertionError(("operation did not change text", label, before))


def paste(payload):
    subprocess.run(["xclip", "-selection", "clipboard"], input=payload.encode(), stdout=DEVNULL, stderr=DEVNULL, check=True)
    cmd("xdotool", "key", "--delay", "30", "ctrl+v")


def random_caret(rng):
    obj = editor()
    x, y, w, h = obj.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
    rows = max(1, int(round(h / 34.0)))
    row = rng.randrange(rows)
    click(x + w * (0.12 + 0.76 * rng.random()), y + 34.0 * (row + 0.5))


def check_wrap(value):
    run = open_notes(value)
    try:
        obj = editor()
        click(obj.queryComponent().getExtents(pyatspi.WINDOW_COORDS).x + 20,
              obj.queryComponent().getExtents(pyatspi.WINDOW_COORDS).y + 10)

        set_text("hello")
        matches_fresh("initial replace")

        click(editor().queryComponent().getExtents(pyatspi.WINDOW_COORDS).x + 20,
              editor().queryComponent().getExtents(pyatspi.WINDOW_COORDS).y + 10)
        cmd("xdotool", "key", "ctrl+End")
        multiline = "Title\n" + "A日中한🫠B " * 24
        paste(multiline)
        await_value(lambda: read_text() == "hello" + multiline)
        time.sleep(.3)
        matches_fresh("multiline paste")

        set_text("W" * 39 + " " + "W" * 8)
        click(editor().queryComponent().getExtents(pyatspi.WINDOW_COORDS).x + 20,
              editor().queryComponent().getExtents(pyatspi.WINDOW_COORDS).y + 10)
        cmd("xdotool", "key", "ctrl+End")
        for _ in range(7):
            cmd("xdotool", "key", "BackSpace")
            time.sleep(.06)
        await_value(lambda: read_text() == "W" * 39 + " " + "W")
        time.sleep(.3)
        matches_fresh("delete tail")

        set_text("alpha beta gamma\nsecond line 日本語 😀 tail")
        matches_fresh("random seed")
        rng = random.Random(20261227)
        words = ["alpha", "beta", "delta", "wrap", "日本語", "😀", "x-y", "two words"]
        payloads = ["one\ntwo three\n四😀 tail", "line A\nline B", "Title\n" + "A日中한🫠B " * 6]
        counts = dict(insert=0, delete=0, paste=0, undo=0, redo=0)
        can_redo = False
        for step in range(8):
            before = read_text()
            if len(before) < 45:
                choices = ["insert", "paste"]
            elif len(before) > 145:
                choices = ["delete", "undo"]
            else:
                choices = ["insert", "delete", "paste", "undo"]
            if can_redo:
                choices.append("redo")
            op = rng.choice(choices)
            counts[op] += 1
            random_caret(rng)
            if op == "insert":
                cmd("xdotool", "type", "--delay", "20", rng.choice(words))
            elif op == "delete":
                key = rng.choice(["BackSpace", "Delete"])
                cmd("xdotool", "key", key)
                if read_text() == before:
                    cmd("xdotool", "key", "BackSpace" if key == "Delete" else "Delete")
            elif op == "paste":
                paste(rng.choice(payloads))
            elif op == "undo":
                cmd("xdotool", "key", "ctrl+z")
                can_redo = True
            else:
                cmd("xdotool", "key", "ctrl+shift+z")
                can_redo = False
            if op in ("insert", "delete", "paste"):
                can_redo = False
            wait_changed(before, f"step {step} {op}")
            assert len(read_text()) <= 190, ("random text grew too large", step, op, len(read_text()))
            matches_fresh(f"step {step} {op}")
        assert counts["insert"] >= 2 and counts["delete"] >= 1 and counts["paste"] >= 1 and counts["undo"] >= 1, counts
        print("scale", value, "incremental wrap matches fresh layout", counts, flush=True)
    finally:
        close_notes(run)


if __name__ == "__main__":
    previous = cmd("gsettings", "get", theme, "color-scheme")
    try:
        cmd("gsettings", "set", theme, "color-scheme", "prefer-light")
        for value in (1, 2):
            check_wrap(value)
    finally:
        if pid:
            pid.kill()
            pid.wait()
        cmd("gsettings", "set", theme, "color-scheme", previous)
        subprocess.run(["xrdb", "-merge"], input="Xft.dpi: 96\n", text=True, check=True)
