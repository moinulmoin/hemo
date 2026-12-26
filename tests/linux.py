#!/usr/bin/python3
import os
import json
from pathlib import Path
from subprocess import DEVNULL, Popen, check_output, run as spawn
import sys
from tempfile import TemporaryDirectory
import time
import pyatspi

exe = Path(sys.argv[1]).resolve()
shots = Path(sys.argv[2]).resolve()
shots.mkdir(exist_ok=True)
run = TemporaryDirectory()
manifest = Path(__file__).resolve().parents[1] / "examples/notes/app.json"
note = Path("file-note-1" if json.loads(manifest.read_text()).get("launchFiles") else "note.txt")
os.chdir(run.name)
os.environ["APP_FILES_DIR"] = run.name

def cmd(*args):
    return check_output(args, timeout=6, text=True).strip()

def await_value(fn):
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        result = fn()
        if result:
            return result
        time.sleep(.05)
    raise TimeoutError(fn)

def open_notes():
    global pid, win
    pid = Popen([exe])
    win = cmd("xdotool", "search", "--sync", "--onlyvisible", "--name", "^Notes$").splitlines()[-1]
    print("Opened", pid.pid, "XID", win)
    cmd("xdotool", "windowactivate", "--sync", win)
    await_value(accessible)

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

def center(obj):
    x, y, w, h = obj.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
    return (x + w // 2, y + h // 2)

def shot(name):
    time.sleep(.3)
    cmd("import", "-window", win, shots / (name + ".png"))

def click(x,y):
    cmd("xdotool", "mousemove", "--window", win, str(x), str(y), "click", "1")

def type_keys(s):
    cmd("xdotool", "type", "--delay", "150", s)

def keys(*names):
    cmd("xdotool", "key", "--delay", "140", *names)

def engine(name):
    cmd("ibus", "engine", name)
    await_value(lambda: cmd("ibus", "engine") == name)
    print("IBus:", name)

engine("xkb:us::eng")
pid = None
theme = "org.gnome.desktop.interface"
previous = cmd("gsettings", "get", theme, "color-scheme")
try:
    cmd("gsettings", "set", theme, "color-scheme", "prefer-light")
    open_notes()
    click(*center(editor()))
    type_keys("red blue")
    shot("01-typed")
    keys(*["Left"] * 4)
    type_keys("green ")
    shot("02-insert")
    click(*center(editor()))
    keys("Return")
    engine("hangul")
    type_keys("gksrmf")
    shot("03-preedit")
    keys("space")
    engine("xkb:us::eng")
    type_keys("notes")
    shot("04-commit")
    click(*center(await_value(accessible)))
    await_value(note.exists)
    await_value(lambda: accessible("Saved"))
    shot("05-save")
    before = note.read_bytes()
    print("Saved", repr(before.decode()))
    assert before == "red green blue\n한글 notes".encode()
    pid.kill()
    print("SIGKILL", pid.wait())
    open_notes()
    await_value(lambda: read_text() == before.decode())
    shot("06-reopened")
    assert note.read_bytes() == before
    inode = note.stat().st_ino
    obj = await_value(accessible)
    a = obj.queryAction()
    assert a.doAction(0)
    print(obj, a.getName(0))
    await_value(lambda: note.stat().st_ino != inode)
    assert note.read_bytes() == before
    print("Save replaced inode", inode, "->", note.stat().st_ino, "identical bytes", before.hex())
    shot("07-atspi")
    edit = editor().queryEditableText()
    assert edit.setTextContents("test")
    await_value(lambda: read_text() == "test")
    keys("ctrl+End")
    spawn(["xclip", "-selection", "clipboard"], input=b"alpha\nbeta\ngamma", stdout=DEVNULL, stderr=DEVNULL, check=True)
    keys("ctrl+v")
    await_value(lambda: read_text() == "testalpha\nbeta\ngamma")
    keys("ctrl+z")
    await_value(lambda: read_text() == "test")
    keys("ctrl+shift+z", "shift+Up")
    await_value(lambda: editor().queryText().getNSelections() == 1)
    shot("08-selection")
    keys("BackSpace")
    await_value(lambda: read_text() == "testalpha\nbeta")
    text = editor().queryText()
    assert edit.setTextContents("hello\nmy\nworld")
    await_value(lambda: read_text() == "hello\nmy\nworld")
    x, y, w, h = editor().queryComponent().getExtents(pyatspi.WINDOW_COORDS)
    cmd("xdotool", "mousemove", "--window", win, str(x + 1), str(y + 10),
        "mousedown", "1", "sleep", ".15", "mousemove", "--window", win,
        str(x + w // 2), str(y + h - 10), "sleep", ".15", "mouseup", "1")
    await_value(lambda: text.getNSelections() == 1 and tuple(text.getSelection(0)) == (0, 14))
    shot("09-drag")
    type_keys("x")
    await_value(lambda: read_text() == "x")
    assert edit.setTextContents("i" * 60)
    keys("ctrl+Home", "Down")
    await_value(lambda: text.caretOffset == 0)
    assert edit.setTextContents("W" * 60)
    keys("ctrl+Home", "Down")
    await_value(lambda: 0 < text.caretOffset < 60)
    long_line = "Lunch at the lighthouse. " * 5
    assert edit.setTextContents(long_line)
    await_value(lambda: read_text() == long_line)
    cmd("xdotool", "windowsize", "--sync", win, "710", "480")
    cmd("gsettings", "set", theme, "color-scheme", "prefer-dark")
    shot("10-dark-wrap")
    assert read_text() == long_line
    print("EditableText, paste, undo/redo, keyboard and drag selection, measured wrap, resize passed")
finally:
    if pid:
        pid.kill()
        pid.wait()
    cmd("gsettings", "set", theme, "color-scheme", previous)
