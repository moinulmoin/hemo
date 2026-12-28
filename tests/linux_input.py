#!/usr/bin/python3
"""Checks Linux IME composition in wrapped rows, double-click word selection, and AT-SPI caret sync."""
import os
import subprocess
import sys
import time
from pathlib import Path
from subprocess import DEVNULL, Popen, check_output
from tempfile import TemporaryDirectory
import pyatspi

shots = Path(sys.argv[1]).resolve()
shots.mkdir(parents=True, exist_ok=True)
notes_exe = Path(sys.argv[2] if len(sys.argv) > 2 else ".oneg/linux/release/notes/Notes").resolve()
messages_exe = Path(sys.argv[3] if len(sys.argv) > 3 else ".oneg/linux/release/messages/Messages").resolve()
theme = "org.gnome.desktop.interface"
pid = None
win = None


def cmd(*args):
    return check_output(args, timeout=8, text=True).strip()


def await_value(fn, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = fn()
        if result:
            return result
        time.sleep(0.05)
    raise TimeoutError(fn)


def find_accessible(app_name, name):
    for app in pyatspi.Registry.getDesktop(0):
        if app.name == app_name and app.get_process_id() == pid.pid:
            for obj in app:
                if obj.name == name:
                    return obj


def open_app(exe, app_name, scale, width, height):
    global pid, win
    subprocess.run(["xrdb", "-merge"], input="Xft.dpi: %d\n" % int(96 * scale), text=True, check=True)
    run = TemporaryDirectory()
    os.chdir(run.name)
    env = os.environ.copy()
    env["APP_FILES_DIR"] = run.name
    pid = Popen([exe], env=env, stdout=DEVNULL, stderr=DEVNULL)
    win = cmd("xdotool", "search", "--sync", "--onlyvisible", "--name", "^" + app_name + "$").splitlines()[-1]
    cmd("xdotool", "windowactivate", "--sync", win)
    cmd("xdotool", "windowsize", "--sync", win, str(width), str(height))
    return run


def close_app(run):
    global pid
    if pid:
        pid.kill()
        pid.wait()
        pid = None
    os.chdir("/")
    run.cleanup()


def click(scale, x, y, repeat=1, delay=80):
    px = int(round(x * scale))
    py = int(round(y * scale))
    args = ["xdotool", "mousemove", "--window", win, str(px), str(py), "click"]
    if repeat > 1:
        args += ["--repeat", str(repeat), "--delay", str(delay)]
    args.append("1")
    cmd(*args)
    time.sleep(0.12)


def keys(*names):
    cmd("xdotool", "key", "--delay", "140", *names)
    time.sleep(0.12)
def type_text(text, delay=150):
    cmd("xdotool", "type", "--delay", str(delay), text)
    time.sleep(0.12)


def find_all_notes(name):
    found = []
    for app in pyatspi.Registry.getDesktop(0):
        if app.name == "Notes" and app.get_process_id() == pid.pid:
            def walk(obj):
                try:
                    if obj.name == name:
                        found.append(obj)
                    for child in obj:
                        walk(child)
                except Exception:
                    pass
            walk(app)
            break
    return found


def double_click_drag(scale, x1, y1, x2, y2):
    px1, py1 = int(round(x1 * scale)), int(round(y1 * scale))
    px2, py2 = int(round(x2 * scale)), int(round(y2 * scale))
    def move(px, py):
        cmd("xdotool", "mousemove", "--window", win, str(px), str(py))
    move(px1, py1)
    cmd("xdotool", "mousedown", "1")
    time.sleep(0.03)
    cmd("xdotool", "mouseup", "1")
    time.sleep(0.06)
    move(px1, py1)
    cmd("xdotool", "mousedown", "1")
    time.sleep(0.03)
    for i in range(1, 9):
        move(int(round(px1 + (px2 - px1) * i / 8)), int(round(py1 + (py2 - py1) * i / 8)))
        time.sleep(0.02)
    time.sleep(0.05)
    cmd("xdotool", "mouseup", "1")
    time.sleep(0.25)


def open_extra(exe, app_name, scale):
    subprocess.run(["xrdb", "-merge"], input="Xft.dpi: %d\n" % int(96 * scale), text=True, check=True)
    run = TemporaryDirectory()
    os.chdir(run.name)
    env = os.environ.copy()
    env["APP_FILES_DIR"] = run.name
    proc = Popen([exe], env=env, stdout=DEVNULL, stderr=DEVNULL)
    extra_win = cmd("xdotool", "search", "--sync", "--onlyvisible", "--name", "^" + app_name + "$").splitlines()[-1]
    cmd("xdotool", "windowactivate", "--sync", extra_win)
    return run, proc, extra_win


def close_extra(run, proc):
    if proc:
        proc.kill()
        proc.wait()
    os.chdir("/")
    run.cleanup()



def engine(name):
    cmd("ibus", "engine", name)
    await_value(lambda: cmd("ibus", "engine") == name)


def notes_editor():
    return await_value(lambda: find_accessible("Notes", "Note"))


def notes_text():
    return notes_editor().queryText().getText(0, -1)


def set_notes_content(content):
    obj = notes_editor()
    assert obj.queryEditableText().setTextContents(content)
    await_value(lambda: notes_text() == content)
    time.sleep(0.4)


def click_notes_editor(scale):
    obj = notes_editor()
    ex, ey, ew, eh = obj.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
    click(scale, ex + ew * 0.3, ey + eh * 0.4)


def check_ime(scale):
    run = open_app(notes_exe, "Notes", scale, int(round(450 * scale)), int(round(300 * scale)))
    try:
        await_value(lambda: find_accessible("Notes", "Note"))
        engine("xkb:us::eng")
        content = "abcdefghij 日本語 🫠 hello world " * 8
        set_notes_content(content)
        click(scale, 403, 188)
        engine("hangul")
        cmd("xdotool", "type", "--delay", "150", "gksrmf")
        keys("space")
        engine("xkb:us::eng")
        time.sleep(0.5)
        text = notes_text()
        assert "한글 " in text and "한ㄱㅡㄹ" not in text, ("IME commit broke in wrapped row", scale, repr(text))
        assert len(text) == len(content) + len("한글 "), ("IME text length", scale, len(text), len(content))
        print("passed ime scale", int(scale), flush=True)
    finally:
        close_app(run)
        engine("xkb:us::eng")


def check_notes_double_click(scale):
    run = open_app(notes_exe, "Notes", scale, int(round(450 * scale)), int(round(300 * scale)))
    try:
        await_value(lambda: find_accessible("Notes", "Note"))
        content = "Hello hello 日本語 🫠 alphabet " * 8
        set_notes_content(content)
        click(scale, 310, 189, repeat=2)
        time.sleep(0.3)
        text = notes_editor().queryText()
        assert text.getNSelections() == 1, ("double-click did not select a word", scale, text.getNSelections())
        selected = text.getText(*text.getSelection(0))
        assert selected == "alphabet", ("double-click selection", scale, repr(selected))
        print("passed notes double-click scale", int(scale), repr(selected), flush=True)
    finally:
        close_app(run)


def check_notes_wrapped_double_click(scale):
    run = open_app(notes_exe, "Notes", scale, int(round(450 * scale)), int(round(300 * scale)))
    try:
        await_value(lambda: find_accessible("Notes", "Note"))
        content = "W" * 90
        set_notes_content(content)
        obj = notes_editor()
        ex, ey, ew, eh = obj.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
        click(scale, ex + ew * 0.5, ey + eh * 0.35, repeat=2)
        time.sleep(0.3)
        text = obj.queryText()
        assert text.getNSelections() == 1, ("wrapped double-click selection", scale, text.getNSelections())
        sel = tuple(text.getSelection(0))
        assert sel == (0, 90) and text.getText(*sel) == content, (
            "wrapped double-click selects whole word", scale, sel, len(text.getText(*sel)))
        content = "W" * 45 + "\n" + "W" * 45
        set_notes_content(content)
        click(scale, ex + ew * 0.5, ey + eh * 0.55, repeat=2)
        time.sleep(0.3)
        text = obj.queryText()
        assert text.getNSelections() == 1, ("newline double-click selection", scale, text.getNSelections())
        sel = tuple(text.getSelection(0))
        assert sel == (46, 91) and text.getText(*sel) == "W" * 45, (
            "double-click word stops at newline", scale, sel, repr(text.getText(*sel)[:20]))
        print("passed notes wrapped double-click scale", int(scale), flush=True)
    finally:
        close_app(run)


def check_app_switch(scale):
    run = open_app(notes_exe, "Notes", scale, int(round(600 * scale)), int(round(400 * scale)))
    extra_run = None
    extra_proc = None
    try:
        await_value(lambda: find_accessible("Notes", "Note"))
        engine("xkb:us::eng")
        content = "abcdefghij 日本語 🫠 hello world " * 8
        set_notes_content(content)
        click_notes_editor(scale)
        pos = notes_editor().queryText().caretOffset
        engine("hangul")
        type_text("gksrmf", 150)
        time.sleep(0.2)
        extra_run, extra_proc, _ = open_extra(messages_exe, "Messages", scale)
        time.sleep(0.4)
        cmd("xdotool", "windowactivate", "--sync", win)
        time.sleep(0.4)
        keys("space")
        engine("xkb:us::eng")
        time.sleep(0.5)
        text = notes_text()
        assert "한글 " in text and "한ㄱㅡㄹ" not in text, ("app-switch commit", scale, repr(text))
        assert len(text) == len(content) + len("한글 "), ("app-switch length", scale, len(text), len(content))
        assert text == content[:pos] + "한글 " + content[pos:], ("app-switch position", scale, pos, text)
        print("passed app-switch scale", int(scale), flush=True)
    finally:
        if extra_run:
            close_extra(extra_run, extra_proc)
        close_app(run)
        engine("xkb:us::eng")


def check_cross_field(scale):
    run = open_app(notes_exe, "Notes", scale, int(round(600 * scale)), int(round(400 * scale)))
    try:
        await_value(lambda: find_accessible("Notes", "Note"))
        engine("xkb:us::eng")
        content = "abcdefghij 日本語 🫠 hello world " * 8
        set_notes_content(content)
        click_notes_editor(scale)
        pos = notes_editor().queryText().caretOffset
        engine("hangul")
        type_text("gks", 150)
        search = await_value(lambda: find_accessible("Notes", "Search notes"))
        sx, sy, sw, sh = search.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
        click(scale, sx + sw * 0.5, sy + sh * 0.5)
        type_text("k", 150)
        keys("space")
        engine("xkb:us::eng")
        time.sleep(0.5)
        text = notes_text()
        search_value = search.queryText().getText(0, -1)
        assert text.count("한") == 1 and len(text) == len(content) + 1, (
            "cross-field original owner commit", scale, text.count("한"), len(text), len(content))
        assert search_value == "ㅏ ", ("cross-field new field text", scale, repr(search_value))
        assert text == content[:pos] + "한" + content[pos:], ("cross-field position", scale, pos, text)
        print("passed cross-field scale", int(scale), flush=True)
    finally:
        close_app(run)
        engine("xkb:us::eng")


def check_cross_row(scale):
    run = open_app(notes_exe, "Notes", scale, 600 * scale, 400 * scale)
    try:
        engine("xkb:us::eng")
        content = "abcdefghij 日本語 🫠 hello world " * 8
        set_notes_content(content)
        text = notes_editor().queryText()
        click(scale, 330, 154)
        target = text.caretOffset
        click(scale, 470, 190)
        origin = text.caretOffset
        assert 0 < target < origin < len(content), (target, origin)
        engine("hangul")
        type_text("gks")
        click(scale, 330, 154)
        type_text("k")
        keys("space")
        expected = content[:target] + "ㅏ " + content[target:origin] + "한" + content[origin:]
        assert notes_text() == expected, ("cross-row commit", scale, target, origin, notes_text())
        print("passed cross-row scale", scale, flush=True)
    finally:
        close_app(run)
        engine("xkb:us::eng")


def check_replace(scale):
    run = open_app(notes_exe, "Notes", scale, int(round(600 * scale)), int(round(400 * scale)))
    try:
        await_value(lambda: find_accessible("Notes", "Note"))
        engine("xkb:us::eng")
        set_notes_content("abcdefghij 日本語 🫠 hello world " * 8)
        click_notes_editor(scale)
        engine("hangul")
        type_text("gks", 150)
        obj = notes_editor()
        assert obj.queryEditableText().setTextContents("new")
        await_value(lambda: notes_text() == "new")
        time.sleep(0.2)
        keys("space")
        engine("xkb:us::eng")
        time.sleep(0.5)
        assert notes_text() == "new ", ("replace drops stale composition", scale, repr(notes_text()))
        print("passed replace scale", int(scale), flush=True)
    finally:
        close_app(run)
        engine("xkb:us::eng")


def check_undo(scale):
    run = open_app(notes_exe, "Notes", scale, int(round(600 * scale)), int(round(400 * scale)))
    try:
        await_value(lambda: find_accessible("Notes", "Note"))
        engine("xkb:us::eng")
        content = "abcdefghij 日本語 🫠 hello world " * 8
        set_notes_content(content)
        click_notes_editor(scale)
        engine("hangul")
        type_text("gks", 150)
        keys("ctrl+z")
        keys("space")
        engine("xkb:us::eng")
        time.sleep(0.5)
        text = notes_text()
        assert "한" not in text and len(text) == len(content) + 1, (
            "undo drops stale composition", scale, "한" in text, len(text), len(content))
        i = 0
        while i < len(content) and text[i] == content[i]:
            i += 1
        assert i < len(text) and text[i] == " " and text[i + 1:] == content[i:], (
            "undo leaves only typed space", scale, i, repr(text[max(0, i - 5):i + 6]))
        print("passed undo scale", int(scale), flush=True)
    finally:
        close_app(run)
        engine("xkb:us::eng")


def check_delete(scale):
    run = open_app(notes_exe, "Notes", scale, int(round(600 * scale)), int(round(400 * scale)))
    try:
        await_value(lambda: find_accessible("Notes", "Note"))
        engine("xkb:us::eng")
        set_notes_content("abcdefghij 日本語 🫠 hello world " * 8)
        click_notes_editor(scale)
        engine("hangul")
        type_text("gks", 150)
        delete = await_value(lambda: find_accessible("Notes", "Delete"))
        dx, dy, dw, dh = delete.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
        click(scale, dx + dw / 2, dy + dh / 2)
        await_value(lambda: find_all_notes("Delete this note?"))
        await_value(lambda: len(find_all_notes("Delete")) >= 1)
        confirm = find_all_notes("Delete")[-1]
        cx, cy, cw, ch = confirm.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
        click(scale, cx + cw / 2, cy + ch / 2)
        await_value(lambda: find_accessible("Notes", "Note") and notes_text() == "")
        keys("space")
        engine("xkb:us::eng")
        time.sleep(0.4)
        assert pid.poll() is None, ("delete mid-composition crashed", scale, pid.poll())
        assert "한" not in notes_text(), ("delete drops stale composition", scale, repr(notes_text()))
        print("passed delete scale", int(scale), flush=True)
    finally:
        close_app(run)
        engine("xkb:us::eng")


def check_field_double_click(scale):
    run = open_app(messages_exe, "Messages", scale, 900, 600)
    try:
        field = await_value(lambda: find_accessible("Messages", "Message Alex Chen"))
        ex, ey, ew, eh = field.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
        y = ey + eh / 2
        simple = "alpha beta gamma"
        text = field.queryText()
        for attempt in range(3):
            click(scale, ex + 20, y)
            keys("ctrl+a")
            keys("BackSpace")
            await_value(lambda: text.getText(0, -1) == "")
            cmd("xdotool", "type", "--delay", "30" if attempt == 0 else "60", simple)
            try:
                await_value(lambda: text.getText(0, -1) == simple, 3 if attempt == 0 else 8)
                break
            except TimeoutError:
                if attempt == 2:
                    raise
        time.sleep(0.5)
        click(scale, ex + 20, y, repeat=2)
        time.sleep(0.3)
        cmd("xdotool", "type", "--delay", "30", "x")
        time.sleep(0.3)
        value = field.queryText().getText(0, -1)
        assert value == "x beta gamma", ("double-click field word selection", scale, repr(value))
        click(scale, ex + 20, y)
        keys("ctrl+a")
        keys("BackSpace")
        await_value(lambda: text.getText(0, -1) == "")
        cmd("xdotool", "type", "--delay", "60", simple)
        await_value(lambda: text.getText(0, -1) == simple)
        time.sleep(0.5)
        double_click_drag(scale, ex + 20, y, ex + ew - 10, y)
        cmd("xdotool", "type", "--delay", "30", "x")
        time.sleep(0.3)
        value = field.queryText().getText(0, -1)
        assert value == "x", ("double-click drag word extension", scale, repr(value))
        print("passed messages double-click scale", int(scale), flush=True)
    finally:
        close_app(run)


def check_atspi(scale):
    run = open_app(notes_exe, "Notes", scale, int(round(450 * scale)), int(round(300 * scale)))
    try:
        await_value(lambda: find_accessible("Notes", "Note"))
        content = "Hello hello 日本語 🫠 alphabet " * 8
        set_notes_content(content)
        obj = notes_editor()
        ex, ey, ew, eh = obj.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
        row_y = ey + eh * 0.35
        click(scale, ex + 2, row_y)
        expected_home = obj.queryText().caretOffset
        click(scale, ex + ew - 2, row_y)
        expected_end = obj.queryText().caretOffset
        assert 0 < expected_home < expected_end < len(content) and expected_end - expected_home > 1, (
            "row edge setup", scale, expected_home, expected_end)
        click(scale, ex + ew * 0.7, row_y)
        time.sleep(0.2)
        text = obj.queryText()
        clicked = text.caretOffset
        assert expected_home < clicked < expected_end and text.getNSelections() == 0, (
            "interior row click", scale, expected_home, clicked, expected_end)
        assert obj.getState().contains(pyatspi.STATE_FOCUSED)
        keys("Home")
        assert text.caretOffset == expected_home and text.getNSelections() == 0, (
            "AT-SPI Home", scale, text.caretOffset, expected_home)
        assert obj.getState().contains(pyatspi.STATE_FOCUSED), ("AT-SPI Home focus", scale)
        keys("End")
        assert text.caretOffset == expected_end, ("AT-SPI End", scale, text.caretOffset, expected_end)
        assert obj.getState().contains(pyatspi.STATE_FOCUSED), ("AT-SPI End focus", scale)
        keys("Home")
        keys("shift+End")
        assert text.getNSelections() == 1, ("AT-SPI shift+End selection", scale)
        sel = tuple(text.getSelection(0))
        assert sel == (expected_home, expected_end) and text.getText(*sel) == content[expected_home:expected_end], (
            "AT-SPI shift+End selection", scale, sel, (expected_home, expected_end), repr(text.getText(*sel)))
        assert obj.getState().contains(pyatspi.STATE_FOCUSED), ("AT-SPI shift+End focus", scale)
        keys("Home")
        keys("ctrl+shift+Right")
        assert text.getNSelections() == 1, ("AT-SPI word selection", scale)
        sel = tuple(text.getSelection(0))
        row_text = content[expected_home:expected_end]
        leading = row_text.lstrip()
        word = leading.split()[0]
        word_start = expected_home + len(row_text) - len(leading)
        assert len(word) > 1 and sel == (word_start, word_start + len(word)) and text.getText(*sel) == word, (
            "AT-SPI word selection", scale, sel, repr(word), (word_start, word_start + len(word)))
        assert obj.getState().contains(pyatspi.STATE_FOCUSED), ("AT-SPI word focus", scale)
        keys("End")
        keys("ctrl+shift+Left")
        assert text.getNSelections() == 1, ("AT-SPI reverse word selection", scale)
        sel = tuple(text.getSelection(0))
        selected = text.getText(*sel)
        last_word = row_text.rstrip().split()[-1]
        assert sel[1] == expected_end and sel[0] < sel[1] and len(last_word) > 1 and selected.strip() == last_word, (
            "AT-SPI reverse word selection", scale, sel, repr(selected), repr(last_word))
        keys("End")
        keys("shift+Home")
        assert text.getNSelections() == 1
        sel = tuple(text.getSelection(0))
        assert sel == (expected_home, expected_end) and text.getText(*sel) == content[expected_home:expected_end], (
            "AT-SPI shift+Home selection", scale, sel, (expected_home, expected_end))
        assert obj.getState().contains(pyatspi.STATE_FOCUSED), ("AT-SPI shift+Home focus", scale)
        keys("ctrl+Home")
        keys("shift+Down")
        keys("shift+End")
        assert tuple(text.getSelection(0)) == (0, expected_end), ("cross-row selection", scale)
        keys("ctrl+c")
        copied = check_output(["xclip", "-selection", "clipboard", "-o"], text=True, timeout=5)
        assert copied == content[:expected_end], ("cross-row copy", scale, repr(copied))
        print("passed atspi scale", int(scale), "row", (expected_home, expected_end), flush=True)
    finally:
        close_app(run)


def main():
    engine("xkb:us::eng")
    previous = cmd("gsettings", "get", theme, "color-scheme")
    try:
        cmd("gsettings", "set", theme, "color-scheme", "prefer-light")
        for scale in (1, 2):
            check_ime(scale)
            check_notes_double_click(scale)
            check_notes_wrapped_double_click(scale)
            check_field_double_click(scale)
            check_app_switch(scale)
            check_cross_field(scale)
            check_cross_row(scale)
            check_replace(scale)
            check_undo(scale)
            check_delete(scale)
            check_atspi(scale)
    finally:
        if pid:
            pid.kill()
            pid.wait()
        cmd("gsettings", "set", theme, "color-scheme", previous)
        subprocess.run(["xrdb", "-merge"], input="Xft.dpi: 96\n", text=True, check=True)


main()
