#!/usr/bin/python3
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

CASES = [
    {
        "name": "english",
        "content": "illicit WWW",
        "selects": [5, 7, 8, 9],
        "clicks": {10: 3, 20: 5, 30: 7},
        "cjk": None,
    },
    {
        "name": "mixed",
        "content": "illicit 日本 😀 WWW",
        "selects": [7, 8, 10, 16],
        "clicks": {10: 3, 20: 5, 30: 7},
        "cjk": (7, 8, 10),
    },
]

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


def open_app(exe, app_name, scale):
    global pid, win
    subprocess.run(["xrdb", "-merge"], input="Xft.dpi: %d\n" % int(96 * scale), text=True, check=True)
    run = TemporaryDirectory()
    os.chdir(run.name)
    env = os.environ.copy()
    env["APP_FILES_DIR"] = run.name
    pid = Popen([exe], env=env, stdout=DEVNULL, stderr=DEVNULL)
    win = cmd("xdotool", "search", "--sync", "--onlyvisible", "--name", "^" + app_name + "$").splitlines()[-1]
    cmd("xdotool", "windowactivate", "--sync", win)
    return run


def close_app(run):
    global pid
    if pid:
        pid.kill()
        pid.wait()
        pid = None
    os.chdir("/")
    run.cleanup()


def click(scale, x, y):
    px = int(round(x * scale))
    py = int(round(y * scale))
    cmd("xdotool", "mousemove", "--window", win, str(px), str(py), "click", "1")
    time.sleep(0.08)


def keys(*names):
    cmd("xdotool", "key", "--delay", "20", *names)
    time.sleep(0.08)


def type_text(text):
    cmd("xdotool", "type", "--delay", "30", text)
    time.sleep(0.25)


def shot(name):
    time.sleep(0.12)
    path = shots / (name + ".png")
    cmd("import", "-window", win, str(path))
    return path


def value(field):
    return field.queryText().getText(0, -1)


def blue_bounds(path, extents, scale):
    ex, ey, ew, eh = extents
    x0 = max(0, int(round(ex * scale)))
    y0 = max(0, int(round(ey * scale)))
    w = int(round(ew * scale))
    h = int(round(eh * scale))
    raw = check_output(["convert", str(path), "-crop", f"{w}x{h}+{x0}+{y0}", "-depth", "8", "rgb:-"])
    xs = []
    for yy in range(h):
        for xx in range(w):
            i = (yy * w + xx) * 3
            r, g, b = raw[i], raw[i + 1], raw[i + 2]
            if b > r + 18 and b > g + 8 and b > 50:
                xs.append(xx)
    if not xs:
        return None
    return (min(xs) + x0, max(xs) + x0)


def enter_content(field, content, scale, ex, y):
    for attempt in range(3):
        click(scale, ex + 3, y)
        keys("ctrl+a")
        keys("BackSpace")
        await_value(lambda: value(field) == "")
        cmd("xdotool", "type", "--delay", "30" if attempt == 0 else "60", content)
        time.sleep(0.3)
        try:
            await_value(lambda: value(field) == content, 3 if attempt == 0 else 8)
            return
        except TimeoutError:
            if attempt == 2:
                raise


def check_field(app_name, field_name, exe, scale):
    run = open_app(exe, app_name, scale)
    try:
        try:
            field = await_value(lambda: find_accessible(app_name, field_name), 3)
        except TimeoutError:
            back = await_value(lambda: find_accessible(app_name, "‹ Notes"), 4)
            bx, by, bw, bh = back.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
            click(scale, bx + bw / 2, by + bh / 2)
            field = await_value(lambda: find_accessible(app_name, field_name))
        ex, ey, ew, eh = field.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
        y = ey + eh / 2

        for case in CASES:
            content = case["content"]
            tag = f"{app_name.lower()}-{case['name']}-scale{int(scale)}"
            enter_content(field, content, scale, ex, y)

            bounds = {}
            for k in case["selects"]:
                cmd("xdotool", "key", "--delay", "20", "Home", *(["shift+Right"] * k))
                time.sleep(0.12)
                path = shot(f"{tag}-select-{k}")
                span = blue_bounds(path, (ex, ey, ew, eh), scale)
                assert span is not None, ("missing selection paint", tag, k)
                bounds[k] = span
            starts = [span[0] for span in bounds.values()]
            text_left = min(starts)
            assert max(starts) - text_left <= 2 * scale, ("selection start drifted", tag, starts)
            assert all(bounds[k][1] >= bounds[k - 1][1] for k in case["selects"] if k - 1 in bounds), (
                "selection end not monotonic", tag, bounds)
            if case["name"] == "english":
                narrow = bounds[8][1] - bounds[7][1]
                wide = bounds[9][1] - bounds[8][1]
                assert narrow > 0 and wide > narrow * 1.5, (
                    "selection does not follow shaped W advance", tag, bounds, narrow, wide)
            else:
                k_ascii, k_space, k_cjk = case["cjk"]
                ascii_width = bounds[k_ascii][1] - text_left
                cjk_width = bounds[k_cjk][1] - bounds[k_space][1]
                assert cjk_width > ascii_width * 0.7, (
                    "selection does not follow shaped CJK advance", tag, bounds, ascii_width, cjk_width)

            for offset, want in case["clicks"].items():
                click(scale, text_left / scale + offset, y)
                type_text("x")
                val = await_value(lambda: value(field) if "x" in value(field) else None)
                got = val.index("x")
                assert got == want, ("click inserted at wrong index", tag, offset, got, want, val)
                keys("BackSpace")
                await_value(lambda: value(field) == content)
            print("passed", tag, "selection", bounds, "clicks", case["clicks"], flush=True)
    finally:
        close_app(run)


def main():
    subprocess.run(["ibus", "engine", "xkb:us::eng"], check=True)
    previous = cmd("gsettings", "get", theme, "color-scheme")
    free = [line.split()[1] for line in cmd("xmodmap", "-pke").splitlines() if line.rstrip().endswith("=")]
    symbols = sorted({c for case in CASES for c in case["content"] if not c.isascii()})
    mappings = list(zip(free, symbols))
    try:
        # xdotool otherwise reuses a temporary keycode before X11 reads its previous mapping.
        for code, char in mappings:
            cmd("xmodmap", "-e", f"keycode {code} = U{ord(char):04X}")
        cmd("gsettings", "set", theme, "color-scheme", "prefer-light")
        for scale in (1, 2):
            check_field("Notes", "Search notes", notes_exe, scale)
            check_field("Messages", "Message Alex Chen", messages_exe, scale)
    finally:
        if pid:
            pid.kill()
            pid.wait()
        for code, _ in mappings:
            cmd("xmodmap", "-e", f"keycode {code} =")
        cmd("gsettings", "set", theme, "color-scheme", previous)
        subprocess.run(["xrdb", "-merge"], input="Xft.dpi: 96\n", text=True, check=True)


main()
