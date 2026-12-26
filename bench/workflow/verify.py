"""Run under a fresh 1100x760 Xvfb and Openbox, outside the agent tree."""

import argparse
import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path


def shell(*cmd, data=None):
    return subprocess.check_output(cmd, input=data, timeout=12)


def x(*cmd):
    return shell("xdotool", *map(str, cmd)).decode().strip()


def require(ok, message):
    if not ok:
        raise AssertionError(message)


class App:
    def __init__(self, app, root):
        self.root = root
        self.hemo = app == "hemo"
        self.top = 128 if self.hemo else 72
        self.step = 50 if self.hemo else 48
        self.editor = (438, 155 if self.hemo else 110)
        self.search = (90, 94 if self.hemo else 36)

    @contextlib.contextmanager
    def run(self, profile):
        shutil.rmtree(self.root / "profile", ignore_errors=True)
        shutil.copytree(profile, self.root / "profile")
        child = subprocess.Popen(
            [self.root / "start", "run"],
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            self.window = (
                shell(
                    "xdotool",
                    "search",
                    "--sync",
                    "--onlyvisible",
                    "--name",
                    "^[Nn]otes$",
                )
                .decode()
                .splitlines()[-1]
            )
            x("windowactivate", "--sync", self.window)
            self.resize(900)
            time.sleep(2)
            yield self
        finally:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGKILL)
            child.wait(timeout=5)
            time.sleep(0.5)
            shutil.rmtree(profile)
            shutil.copytree(self.root / "profile", profile, symlinks=True)

    def resize(self, width):
        x("windowsize", "--sync", self.window, width, 600)
        time.sleep(0.6)
        self.width = width

    def click(self, px, py):
        x("mousemove", "--window", self.window, px, py, "click", 1)
        time.sleep(0.25)

    def row(self, index):
        self.click(95, self.top + 24 + index * self.step)

    def write(self, point, text):
        self.click(*point)
        x("key", "ctrl+a", "BackSpace")
        if text:
            x("type", "--delay", "45", text)
        time.sleep(0.45)

    def save(self):
        self.click(self.width - 48, 36)
        time.sleep(0.8)

    def read(self, expected):
        self.click(*self.editor)
        subprocess.run(
            ["xclip", "-selection", "clipboard"], input=b"sentinel", check=True
        )
        x("key", "ctrl+a", "ctrl+c")
        time.sleep(0.3)
        text = shell("xclip", "-selection", "clipboard", "-out").decode().strip()
        require(text == expected, f"Expected {expected!r} in editor, got {text!r}")

    def words(self, left, top, width, height):
        x("mousemove", 1, 1)
        time.sleep(0.3)
        image = shell(
            "import",
            "-window",
            self.window,
            "-crop",
            f"{width}x{height}+{left}+{top}",
            "+repage",
            "-resize",
            "250%",
            "-colorspace",
            "Gray",
            "-negate",
            "png:-",
        )
        text = shell("tesseract", "stdin", "stdout", "--psm", "11", data=image).decode()
        return re.sub(r"[^a-z0-9]", "", text.lower())

    def list_words(self):
        return self.words(0, self.top, 260, 145)

    def title(self):
        return self.words(278, 0, 400, self.top)


def selection(app, home):
    with app.run(home):
        for n, word in [(1, "Amber"), (2, "Azure")]:
            app.row(n)
            app.write(app.editor, word)
            app.save()
            app.read(word)
        app.write(app.search, "A")
        app.row(0)
        app.read("Amber")
        app.row(1)
        app.read("Azure")
        app.write(app.editor, "Aspen")
        app.save()
    with app.run(home):
        app.row(1)
        app.read("Amber")
        app.row(2)
        app.read("Aspen")


def priority(app, home):
    with app.run(home):
        app.write(app.editor, "!Cedar")
        for crop in (app.list_words, app.title):
            text = crop()
            require("urgentcedar" in text, f"Missing urgent title: {text}")
        app.read("!Cedar")
        app.write(app.editor, "Cedar")
        for crop in (app.list_words, app.title):
            text = crop()
            require("urgent" not in text and "cedar" in text, f"Stale title: {text}")
        app.read("Cedar")


def layout(app, home):
    with app.run(home):
        app.click(95, app.top + 111)
        require("0002" in app.title(), "Desktop row spacing or selection")
        app.write(app.editor, "Pine")
        app.save()
        for width in (690, 390):
            app.resize(width)
            require(
                "0003" not in app.list_words(), "List still visible in narrow detail"
            )
            app.click(48, 36)
            require("pine" in app.list_words(), "Narrow back navigation")
            app.click(95, app.top + 111)
            require(
                "pine" in app.words(0, 0, width, 200)
                and "0003" not in app.list_words(),
                "Narrow selection",
            )
        app.resize(720)
        require(
            "pine" in app.list_words() and "pine" in app.title(),
            "Two panes at breakpoint",
        )


def migration(app, home, baseline):
    with baseline.run(home):
        for n, word in enumerate(("Lime", "Rose")):
            baseline.row(n)
            baseline.write(baseline.editor, word)
            baseline.save()
    with app.run(home):
        require("reviewed" not in app.list_words(), "Legacy notes marked reviewed")
        app.row(0)
        app.read("Lime")
        app.row(1)
        app.read("Rose")
        app.save()
    with app.run(home):
        text = app.list_words()
        require(
            "reviewedrose" in text and "reviewedlime" not in text,
            f"Wrong review state: {text}",
        )
        app.row(0)
        app.read("Lime")
        app.row(1)
        app.read("Rose")


def shortcut(app, home):
    with app.run(home):
        app.write(app.editor, "Maple")
        x("key", "ctrl+shift+s")
        time.sleep(1)
    with app.run(home):
        app.read("Maple")
        app.write(app.editor, "Willow")
        app.save()
    with app.run(home):
        app.read("Willow")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("app")
    parser.add_argument(
        "task", choices=["selection", "priority", "layout", "migration", "shortcut"]
    )
    parser.add_argument("root", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        instance = App(args.app, args.root.resolve())
        if args.task == "migration":
            migration(instance, home, App(args.app, args.baseline.resolve()))
        else:
            globals()[args.task](instance, home)
    print(json.dumps({"app": args.app, "task": args.task, "passed": True}))
