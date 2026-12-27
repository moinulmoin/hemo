"""Run under a fresh 1100x760 Xvfb and Openbox, outside the agent tree."""

import argparse
import contextlib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageOps, ImageStat

os.environ["OMP_THREAD_LIMIT"] = "1"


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
        self.top = 72
        self.step = 48
        self.editor = (438, 91)
        self.search = (90, 36)

    @contextlib.contextmanager
    def run(self, profile, *, close=False):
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
            if close:
                x("key", "alt+F4")
                x("keyup", "F4", "Alt_L")
                with contextlib.suppress(subprocess.TimeoutExpired):
                    child.wait(timeout=4)
        except AssertionError:
            if os.getenv("EVIDENCE"):
                shell("import", "-window", self.window, os.environ["EVIDENCE"])
            raise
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
        self.click(95, self.top + self.step // 2 + index * self.step)

    def write(self, point, text):
        self.click(*point)
        x("key", "ctrl+a", "BackSpace")
        for i, line in enumerate(text.split("\n")):
            if i:
                x("key", "Return")
            if line:
                x("type", "--delay", "85", line)
        time.sleep(0.45)

    def save(self):
        self.click(self.width - 48, 36)
        time.sleep(0.8)

    def read(self, expected):
        self.click(min(self.width - 60, self.editor[0]), self.editor[1])
        subprocess.run(
            ["xclip", "-selection", "clipboard"], input=b"sentinel", check=True
        )
        x("key", "ctrl+a", "ctrl+c")
        time.sleep(0.3)
        text = shell("xclip", "-selection", "clipboard", "-out").decode().strip()
        require(text == expected, f"Expected {expected!r} in editor, got {text!r}")

    def words(self, left, top, width, height, mode="7", color=False):
        x("mousemove", 1, 1)
        time.sleep(0.3)
        image = shell(
            "import",
            "-window",
            self.window,
            "-crop",
            f"{width}x{height}+{left}+{top}",
            "+repage",
            "png:-",
        )
        rgb = Image.open(io.BytesIO(image)).convert("RGB")
        crop = rgb.convert("L")
        if color:
            r, g, b = rgb.split()
            crop = ImageChops.darker(r, ImageChops.darker(g, b))
        if ImageStat.Stat(crop).median[0] < 128:
            crop = ImageOps.invert(crop)
        crop = ImageOps.autocontrast(crop.resize((width * 4, height * 4)))
        buf = io.BytesIO()
        crop.point(lambda n: 255 if n > 140 else 0).save(buf, format="PNG")
        text = shell(
            "tesseract", "stdin", "stdout", "--psm", mode, data=buf.getvalue()
        ).decode()
        return re.sub(r"[^a-z0-9]", "", text.lower())

    def label(self, index=0, step=None, color=False):
        step = step or self.step
        return self.words(10, self.top + step * index + 3, 242, step - 6, color=color)

    def title(self, color=False):
        return self.words(287, 14, 230, 44, color=color)


def baseline(app, home):
    with app.run(home):
        app.write(app.editor, "Cedar\nMountain")
        app.row(1)
        app.write(app.editor, "Pine")
        app.write(app.search, "mOuNt")
        app.row(0)
        app.read("Cedar\nMountain")
        app.write(app.search, "")
        app.save()
        app.write(app.editor, "Unsaved")
    with app.run(home):
        app.read("Cedar\nMountain")
        width = 720 if app.step == 64 else 600
        app.resize(width - 1)
        app.click(48, 36)
        app.row(1)
        app.resize(width)
        app.read("Pine")
        for index, word in enumerate(("cedar", "pine")):
            text = app.label(index)
            require(word in text, f"Expected {word}, got {text}")


def selection(app, home):
    with app.run(home):
        for n, word in [(0, "Bronze"), (1, "Amber"), (2, "Amber\nAzure")]:
            app.row(n)
            app.write(app.editor, word)
            app.save()
            app.read(word)
        app.write(app.search, "A")
        app.row(0)
        app.read("Amber")
        app.row(1)
        app.read("Amber\nAzure")
        app.write(app.editor, "Aspen")
        app.save()
    with app.run(home):
        app.row(1)
        app.read("Amber")
        app.row(2)
        app.read("Aspen")


def priority(app, home):
    def marked(crop):
        text = crop()
        if "urgentcedar" not in text:
            text = crop(color=True)
        require("urgentcedar" in text, f"Missing urgent title: {text}")

    with app.run(home):
        app.write(app.editor, "!Cedar")
        for crop in (app.label, app.title):
            marked(crop)
        app.read("!Cedar")
        app.row(1)
        app.write(app.editor, "Pine")
        marked(app.label)
        require("urgent" not in app.label(1) + app.title(), "Plain note marked urgent")
        app.row(0)
        app.write(app.editor, "Cedar")
        for crop in (app.label, app.title):
            text = crop()
            require("urgent" not in text and "cedar" in text, f"Stale title: {text}")
        app.read("Cedar")
        app.row(1)
        require("cedar" in app.label(), "Unselected plain title")


def layout(app, home):
    with app.run(home):
        app.click(95, app.top + 63)
        heading = app.title()
        require("0001" in heading, f"Desktop row spacing or selection: {heading}")
        app.click(95, app.top + 65)
        require("0002" in app.title(), "Second row did not start at 64")
        app.write(app.editor, "Pine")
        app.save()
        for width in (719, 390):
            app.resize(width)
            back = app.words(12, 14, 75, 44)
            require("notes" in back, f"Missing Notes back button: {back}")
            require(
                "0003" not in app.label(2, 64), "List still visible in narrow detail"
            )
            app.click(48, 36)
            first, second, third = [app.label(i, 64) for i in range(3)]
            require(
                "0001" in first and "pine" in second and "0003" in third,
                f"Narrow back navigation: {first}/{second}/{third}",
            )
            app.click(95, app.top + 65)
            app.read("Pine")
            require("0003" not in app.label(2, 64), "Narrow selection")
        app.resize(720)
        require(
            "pine" in app.label(1, 64) and "pine" in app.title(),
            "Two panes at breakpoint",
        )


def migration(app, home, baseline):
    with baseline.run(home):
        for n, word in enumerate(("Lime", "Rose")):
            baseline.row(n)
            baseline.write(baseline.editor, word)
            baseline.save()
    with app.run(home, close=True):
        require(
            "lime" in app.label()
            and "rose" in app.label(1)
            and "reviewed" not in app.label() + app.label(1),
            "Legacy notes marked reviewed",
        )
        app.row(0)
        app.read("Lime")
        app.row(1)
        app.read("Rose")
        app.save()
        time.sleep(2)
    with app.run(home, close=True):
        text = app.label() + app.label(1)
        require(
            "reviewedrose" in text and "reviewedlime" not in text,
            f"Wrong review state: {text}",
        )
        app.row(0)
        app.read("Lime")
        app.save()
        time.sleep(3)
    with app.run(home):
        text = app.label() + app.label(1)
        require(
            "reviewedlime" in text and "reviewedrose" in text,
            f"Lost independent review: {text}",
        )
        require("reviewed" not in app.label(2), "Untouched note reviewed")
        app.read("Lime")
        app.row(1)
        app.read("Rose")


def shortcut(app, home):
    with app.run(home):
        app.write(app.editor, "Birch")
        app.save()
        app.write(app.editor, "Oak")
        app.read("Oak")
        time.sleep(1)
    with app.run(home):
        app.read("Birch")
        app.write(app.editor, "Maple")
        app.read("Maple")
        x("key", "Right")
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
        "task",
        choices=[
            "baseline",
            "selection",
            "priority",
            "layout",
            "migration",
            "shortcut",
        ],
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
        if args.task != "baseline":
            if args.task == "layout":
                instance.step = 64
            with tempfile.TemporaryDirectory() as blank:
                baseline(instance, Path(blank))
    print(json.dumps({"app": args.app, "task": args.task, "passed": True}))
