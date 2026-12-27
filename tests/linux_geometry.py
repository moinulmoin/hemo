#!/usr/bin/python3
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path
from subprocess import DEVNULL, Popen, check_output
from tempfile import TemporaryDirectory
import pyatspi

exe = Path(sys.argv[1]).resolve()
shots = Path(sys.argv[2]).resolve()
shots.mkdir(parents=True, exist_ok=True)
theme = "org.gnome.desktop.interface"

CONTENT = " ".join(["iiiiiiiiii 日本語日本語 😀😀 end"] * 4)
LONG_CONTENT = "".join(f"line{i:04} abcdefghij 日本語 🫠 text in a very long note. " for i in range(400))
XS = [24, 56, 96, 140, 190, 250, 310, 380]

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


def open_notes(scale, extra_env=None):
    global pid, win
    subprocess.run(["xrdb", "-merge"], input="Xft.dpi: %d\n" % int(96 * scale), text=True, check=True)
    run = TemporaryDirectory()
    os.chdir(run.name)
    env = os.environ.copy()
    env["APP_FILES_DIR"] = run.name
    if extra_env:
        env.update(extra_env)
    pid = Popen([exe], env=env, stdout=DEVNULL, stderr=DEVNULL)
    win = cmd("xdotool", "search", "--sync", "--onlyvisible", "--name", "^Notes$").splitlines()[-1]
    cmd("xdotool", "windowactivate", "--sync", win)
    await_value(lambda: accessible())
    return run


def close_notes(run):
    global pid
    if pid:
        pid.kill()
        pid.wait()
        pid = None
    os.chdir("/")
    run.cleanup()


def physical(scale, x, y):
    return int(round(x * scale)), int(round(y * scale))


def click(scale, x, y):
    px, py = physical(scale, x, y)
    cmd("xdotool", "mousemove", "--window", win, str(px), str(py), "click", "1")
    time.sleep(.12)


def drag(scale, x0, y0, x1, y1):
    px0, py0 = physical(scale, x0, y0)
    px1, py1 = physical(scale, x1, y1)
    cmd("xdotool", "mousemove", "--window", win, str(px0), str(py0),
        "mousedown", "1", "sleep", ".12", "mousemove", "--window", win, str(px1), str(py1),
        "sleep", ".12", "mouseup", "1")
    time.sleep(.2)


def shot(name):
    time.sleep(.3)
    path = shots / (name + ".png")
    cmd("import", "-window", win, str(path))
    return path


def blue_spans(path, y):
    width, height = (int(v) for v in cmd("identify", "-format", "%w %h", str(path)).split())
    assert 0 <= y < height, (path, y, width, height)
    raw = check_output(["convert", str(path), "-crop", f"{width}x1+0+{y}", "-depth", "8", "rgb:-"])
    xs = [x for x in range(width) if raw[3 * x + 2] > raw[3 * x] + 20 and
          raw[3 * x + 2] > raw[3 * x + 1] + 10 and raw[3 * x + 2] > 200]
    spans = []
    if xs:
        start = prev = xs[0]
        for x in xs[1:]:
            if x != prev + 1:
                spans.append((start, prev))
                start = x
            prev = x
        spans.append((start, prev))
    return spans


def check_scale(scale):
    run = open_notes(scale)
    try:
        obj = editor()
        edit = obj.queryEditableText()
        assert edit.setTextContents(CONTENT)
        await_value(lambda: read_text() == CONTENT)
        win_w, win_h = (760, 520) if scale == 1 else (1100, 700)
        cmd("xdotool", "windowsize", "--sync", win, str(win_w), str(win_h))
        extents = await_value(lambda: (lambda e: e if e[2] > 300 and e[3] >= 68 else None)(
            obj.queryComponent().getExtents(pyatspi.WINDOW_COORDS)))
        time.sleep(.5)
        ex, ey, ew, eh = extents
        rows = max(1, int(round(eh / 34.0)))
        assert rows >= 2, ("expected wrapped rows", scale, extents)
        row_h = eh / rows
        row_y = [ey + row_h * (i + 0.5) for i in range(2)]
        text = obj.queryText()
        total = len(CONTENT)
        print("scale", scale, "editor", extents, "rows", rows)

        row_starts = []
        for i in range(2):
            click(scale, ex + 2, row_y[i])
            start = text.caretOffset
            assert 0 <= start < total, (scale, i, start, total)
            row_starts.append(start)
        assert row_starts[1] > row_starts[0], ("wrapped row starts", scale, row_starts)

        for i in range(2):
            last = row_starts[i]
            for x in XS:
                if x > ew - 8:
                    continue
                click(scale, ex + x, row_y[i])
                click_caret = text.caretOffset
                assert row_starts[i] <= click_caret <= total, (scale, i, x, click_caret)
                assert click_caret >= last, ("click mapping not monotonic", scale, i, x, last, click_caret)
                last = click_caret
                drag(scale, ex + 2, row_y[i], ex + x, row_y[i])
                await_value(lambda: text.getNSelections() == 1)
                sel = text.getSelection(0)
                drag_caret = max(sel)
                assert click_caret == drag_caret, (
                    "click and drag geometry differ", scale, i, x, click_caret, drag_caret, tuple(sel))
        print("scale", scale, "click/drag agree on both rows", row_starts)

        x_a, x_b = 120, 80
        click(scale, ex + x_a, row_y[0])
        a = text.caretOffset
        click(scale, ex + x_b, row_y[1])
        b = text.caretOffset
        assert row_starts[0] <= a < b <= total, (scale, a, b, row_starts)
        expected = (min(a, b), max(a, b))
        tol = 18 * scale
        for name, start_row, end_row in (("down", 0, 1), ("up", 1, 0)):
            x0 = x_a if start_row == 0 else x_b
            x1 = x_b if end_row == 1 else x_a
            drag(scale, ex + x0, row_y[start_row], ex + x1, row_y[end_row])
            await_value(lambda: text.getNSelections() == 1)
            sel = text.getSelection(0)
            assert tuple(sel) == expected, ("cross-row selection", scale, name, tuple(sel), expected)
            assert text.caretOffset == (a if end_row == 0 else b), ("cross-row caret", scale, name, text.caretOffset)
            path = shot(f"geometry-scale{int(scale)}-drag-{name}")
            y0 = int(round((ey + 10) * scale))
            y1 = int(round((ey + 10 + row_h) * scale))
            row1 = blue_spans(path, y0)
            row2 = blue_spans(path, y1)
            assert row1 and row2, ("missing selection paint", scale, name, row1, row2)
            first1, last2 = row1[0][0], row2[-1][1]
            want1 = (ex + x_a) * scale
            want2 = (ex + x_b) * scale
            assert abs(first1 - want1) <= tol, (
                "non-active selection starts at row edge", scale, name, first1, want1, row1)
            assert abs(last2 - want2) <= tol, (
                "selection end does not follow shaped text", scale, name, last2, want2, row2)
        print("scale", scale, "wrapped selection paint and click offsets passed")
        shot(f"geometry-scale{int(scale)}-wrap")
    finally:
        close_notes(run)


def check_typing_shapes():
    build = TemporaryDirectory()
    try:
        library = Path(build.name) / "libhbcount.so"
        source = Path(__file__).resolve().parent / "hb_shape_count.c"
        subprocess.run(["clang-19", "-shared", "-fPIC", "-O2", str(source), "-o", str(library), "-ldl"], check=True)
        count_file = Path(build.name) / "hbcount"
        count_file.write_bytes(b"\0" * 8)
        run = open_notes(1, {"LD_PRELOAD": str(library), "HB_COUNT_FILE": str(count_file)})
        try:
            obj = editor()
            edit = obj.queryEditableText()
            text = obj.queryText()
            assert edit.setTextContents(LONG_CONTENT)
            await_value(lambda: read_text() == LONG_CONTENT)
            time.sleep(1.0)
            ex, ey, ew, eh = obj.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
            click(1, ex + 20, ey + 10)
            cmd("xdotool", "key", "--delay", "30", "ctrl+Home")
            await_value(lambda: text.caretOffset == 0)
            time.sleep(.4)
            shapes = []
            for i in range(8):
                fd = os.open(count_file, os.O_RDWR)
                os.pwrite(fd, b"\0" * 8, 0)
                os.close(fd)
                cmd("xdotool", "key", "x")
                await_value(lambda: text.caretOffset == i + 1)
                time.sleep(.04)
                fd = os.open(count_file, os.O_RDONLY)
                count = int.from_bytes(os.pread(fd, 8, 0), "little")
                os.close(fd)
                shapes.append(count)
                assert read_text() == "x" * (i + 1) + LONG_CONTENT, ("long note text", i)
            print("typing shapes per key", shapes)
            assert shapes[0] < 8000, ("first key shaped too much", shapes)
            assert max(shapes) < 8000, ("key shaped too much", shapes)
            assert statistics.median(shapes) < 1000, ("median key shapes too high", shapes)
        finally:
            close_notes(run)
    finally:
        build.cleanup()


engine = "xkb:us::eng"
subprocess.run(["ibus", "engine", engine], check=True)
previous = cmd("gsettings", "get", theme, "color-scheme")
try:
    cmd("gsettings", "set", theme, "color-scheme", "prefer-light")
    for scale in (1, 2):
        check_scale(scale)
    check_typing_shapes()
finally:
    if pid:
        pid.kill()
        pid.wait()
    cmd("gsettings", "set", theme, "color-scheme", previous)
    subprocess.run(["xrdb", "-merge"], input="Xft.dpi: 96\n", text=True, check=True)
