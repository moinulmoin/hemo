#!/usr/bin/python3
import os
from pathlib import Path
from subprocess import Popen, check_output
import sys
from tempfile import TemporaryDirectory
import time
import pyatspi

exe = Path(sys.argv[1]).resolve()
shots = Path(sys.argv[2]).resolve()
shots.mkdir(exist_ok=True)
run = TemporaryDirectory()
os.chdir(run.name)
note = Path("note.txt")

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

def accessible():
    for app in pyatspi.Registry.getDesktop(0):
        if app.name == "Notes" and app.get_process_id() == pid.pid:
            for obj in app:
                if obj.name == "Save":
                    return obj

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
open_notes()
try:
    click(315,153)
    type_keys("red blue")
    shot("01-typed")
    keys(*["Left"] * 4)
    type_keys("green ")
    shot("02-insert")
    click(564,153)
    keys("Return")
    engine("hangul")
    type_keys("gksrmf")
    shot("03-preedit")
    keys("space")
    engine("xkb:us::eng")
    type_keys("notes")
    shot("04-commit")
    click(849,36)
    await_value(note.exists)
    shot("05-save")
    before = note.read_bytes()
    print("Saved", repr(before.decode()))
    assert before == "red green blue\n한글 notes".encode()
    pid.kill()
    print("SIGKILL", pid.wait())
    open_notes()
    shot("06-reopened")
    assert note.read_bytes() == before
    inode = note.stat().st_ino
    obj = await_value(accessible)
    a = obj.queryAction()
    print(obj, a.getName(0), a.doAction(0))
    await_value(lambda: note.stat().st_ino != inode)
    assert note.read_bytes() == before
    print("Save replaced inode", inode, "->", note.stat().st_ino, "identical bytes", before.hex())
    shot("07-atspi")
finally:
    pid.kill()
    pid.wait()
