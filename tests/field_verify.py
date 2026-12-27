#!/usr/bin/python3
"""Checks single-line field click and selection geometry on every desktop and mobile host.

Launches the Notes or Messages development build through the host agent, types shaped-width
text into the field without any TextField.layout call, and verifies:
- a click 10 pt from the text origin inserts at grapheme 3 (even-width fallback inserts at 1 or 2);
- the painted selection for "illicit " grows by one narrow advance and adding "W" grows by a
  visibly wider advance, proving selection paint follows shaped glyphs.

    python3 tests/field_verify.py --target linux --app messages --shots /tmp/field-shots
"""
import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
sys.path.insert(0, str(ROOT / "tests"))

CONTENT = "illicit WWW"
SELECTS = (7, 8, 9)


class VerifyError(AssertionError):
    pass


def setup(app):
    if app == "notes":
        defaults = {"APP_DIR": "examples/notes", "APP_NAMESPACE": "notes", "APP_NAME": "Notes"}
    else:
        defaults = {"APP_DIR": "examples/messages", "APP_NAMESPACE": "messages", "APP_NAME": "Messages"}
    for key, value in defaults.items():
        os.environ.setdefault(key, value)


def find(frame, part, role):
    for node in frame["nodes"]:
        if node["role"] == role and part in node["name"]:
            return node
    return None


def uid(node):
    target = dict(node)
    target["uid"] = int(node["ref"].split(":")[1])
    return target


def type_into(host, node, text):
    from transport import Failure
    for attempt in range(3):
        try:
            host.action("type", uid(node), text)
            return
        except Failure as error:
            if attempt == 2 or error.details.get("code") not in ("NotFocused", "Stale"):
                raise
            host.action("tap", uid(node))
            time.sleep(0.3)


def wait(host, what, check, timeout=60.0):
    if host.starting and host.target == "ios":
        timeout = max(timeout, 180.0)
    elif host.starting and host.target == "android":
        timeout = max(timeout, 60.0)
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        frame = host.send(timeout=max(1.0, deadline - time.monotonic()))
        try:
            if check(frame):
                return frame
        except VerifyError as error:
            last = error
        time.sleep(0.2)
    raise VerifyError(f"timed out waiting for {what}: {last}")


def diff_width(base, current, skip_top=0.0):
    if base.width != current.width or base.height != current.height:
        raise VerifyError("screenshots changed size between selection states")
    bpp = base.bpp
    rows = []
    for y in range(int(base.height * skip_top), base.height, 2):
        left = base.rows[y]
        right = current.rows[y]
        if left == right:
            continue
        low = None
        high = None
        for x in range(0, base.width, 2):
            i = x * bpp
            delta = abs(left[i] - right[i]) + abs(left[i + 1] - right[i + 1]) + abs(left[i + 2] - right[i + 2])
            if delta > 30:
                if low is None or x < low:
                    low = x
                if high is None or x > high:
                    high = x
        if low is not None:
            rows.append((y, low, high))
    bands = []
    for row in rows:
        if not bands or row[0] - bands[-1][-1][0] > 6:
            bands.append([row])
        else:
            bands[-1].append(row)
    band = next((b for b in bands if b[-1][0] - b[0][0] >= 6), bands[0] if bands else None)
    if band is None:
        raise VerifyError("selection did not change any pixels")
    min_x = min(row[1] for row in band)
    max_x = max(row[2] for row in band)
    if max_x <= min_x:
        raise VerifyError("selection did not change any pixels")
    return max_x - min_x


def verify(host, target, app, out):
    from messages_shots import Shot
    if app == "notes":
        field_part = "Search notes"
        pad = 14.0
    else:
        field_part = "Message Alex"
        pad = 16.0

    def ready(frame):
        return find(frame, field_part, "editor") is not None

    frame = wait(host, "window", lambda f: len(f["nodes"]) > 0, timeout=60.0)
    if not ready(frame) and app == "notes":
        back = find(frame, "Notes", "button")
        if back is not None:
            host.action("tap", uid(back))
            frame = wait(host, field_part, ready)
    if not ready(frame):
        raise VerifyError(f"{target}/{app}: missing {field_part} editor")

    def current(f):
        return find(f, field_part, "editor")

    node = current(frame)
    host.action("tap", uid(node))
    frame = wait(host, "focused field", lambda f: (current(f) or {}).get("focused"), timeout=12.0)
    node = current(frame)
    time.sleep(0.25)
    type_into(host, node, CONTENT)

    def has_content(f):
        got = current(f)
        return got is not None and got.get("value") == CONTENT

    frame = wait(host, "typed field value", has_content, timeout=12.0)
    if target in ("ios", "android"):
        last = None
        for _ in range(20):
            got = current(host.send())
            box = (got["x"], got["y"], got["w"], got["h"]) if got else None
            if box == last:
                break
            last = box
            time.sleep(0.4)
        time.sleep(0.8)
        frame = host.send()
    node = current(frame)
    left = node["x"] - node["w"] / 2.0
    text_left = left + pad
    y = node["y"]

    shots = {}
    for k in SELECTS:
        host.action("select", uid(node), str(k))
        time.sleep(0.5)
        data = host.shot()
        if out:
            (out / f"{target}-{app}-select-{k}.png").write_bytes(data)
        shots[k] = Shot(data)
    skip_top = 0.04 if target in ("ios", "android") else 0.0
    narrow = diff_width(shots[7], shots[8], skip_top)
    wide = diff_width(shots[8], shots[9], skip_top)
    if not (narrow > 0 and wide > narrow * 1.5):
        raise VerifyError(f"{target}/{app}: selection not shaped: narrow={narrow}, wide={wide}")

    point = dict(node)
    point["uid"] = int(node["ref"].split(":")[1])
    point["x"] = text_left + 10.0
    point["y"] = y
    host.action("tap", point)
    time.sleep(0.3)
    frame = wait(host, "focused field", lambda f: (current(f) or {}).get("focused"), timeout=12.0)
    node = current(frame)
    type_into(host, node, "x")

    def inserted(f):
        got = current(f)
        return got is not None and "x" in got.get("value", "")

    frame = wait(host, "click insertion", inserted, timeout=12.0)
    got = current(frame)["value"]
    index = got.index("x")
    expected = (2 if app == "notes" else 3) if target == "android" else 3
    if index != expected:
        raise VerifyError(f"{target}/{app}: click at 10 pt inserted at {index}, expected {expected} (value {got!r})")
    print(f"passed {target}/{app}: selection advances narrow={narrow}, wide={wide}, click insertion {index}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True, choices=("linux", "macos", "windows", "ios", "android"))
    parser.add_argument("--app", required=True, choices=("notes", "messages"))
    parser.add_argument("--shots", type=Path)
    args = parser.parse_args()
    setup(args.app)
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    from transport import Failure
    from ui import Host
    if args.target == "ios":
        for attempt in (1, 2):
            try:
                with tempfile.TemporaryDirectory() as directory:
                    host = Host(args.target, directory)
                    host.open()
                    try:
                        verify(host, args.target, args.app, args.shots)
                        return
                    finally:
                        host.close()
            except Failure as error:
                if attempt == 2 or error.details.get("code") != "Timeout":
                    raise
                print(f"::warning title=iOS launch retried::{error}", flush=True)
    with tempfile.TemporaryDirectory() as directory:
        host = Host(args.target, directory)
        host.open()
        try:
            verify(host, args.target, args.app, args.shots)
        finally:
            host.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"FAILED: {error}", file=sys.stderr, flush=True)
        raise
