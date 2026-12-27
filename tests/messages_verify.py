"""Drives Messages on a host, saves screenshots, and fails when the app is not really there.

    python3 tests/messages_verify.py --target macos --shots /tmp/shots
    APP_DIR=examples/notes APP_NAMESPACE=notes APP_NAME=Notes \\
        python3 tests/messages_verify.py --target ios --shots /tmp/shots --theme

Every control the flow taps must be in the frame, the newest message must sit above the composer,
and every screenshot must decode, not be blank or black, and show the outgoing bubble colour
where the newest message is. On iOS a first-launch timeout is retried once and reported.
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
sys.path.insert(0, str(ROOT / "tests"))

import messages_shots as shots  # noqa: E402
from transport import Failure  # noqa: E402
from ui import Host  # noqa: E402

DESKTOP = ("linux", "macos", "windows")
NEWEST = "Quick recap from standup: billing retries are healthy again"
FIRST = "Sounds good"
TOP_TEXTS = ("Sounds good", "Shipped the fix", "Καλημέρα", "¡Hola!")
IOS_STATUS_BAR = (0.01, 0.0, 0.04)


class VerifyError(AssertionError):
    pass


def note(line):
    print(line, flush=True)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write(line + "\n")


def control(frame, part, role, exact=False):
    names = []
    for node in frame["nodes"]:
        if node["role"] != role:
            continue
        names.append(node["name"])
        if (node["name"] == part) if exact else (part in node["name"]):
            return node
    raise VerifyError(f"missing {role} {part!r}; the frame has {sorted(n[:48] for n in names)[:14]}")


def label(frame, part):
    return control(frame, part, "label")


def tap(host, node):
    target = dict(node)
    target["uid"] = int(node["ref"].split(":")[1])
    host.action("tap", target)


def wait_for(host, what, check, timeout=20.0):
    if host.starting and host.target == "ios":
        timeout = max(timeout, 180.0)
    elif host.starting and host.target == "android":
        timeout = max(timeout, 60.0)
    deadline = time.monotonic() + timeout
    error = None
    while True:
        frame = host.send(timeout=max(1.0, deadline - time.monotonic()))
        try:
            if check(frame):
                return frame
        except VerifyError as failure:
            error = failure
        if time.monotonic() >= deadline:
            raise VerifyError(f"timed out waiting for {what}: {error}")
        time.sleep(0.25)


def capture(host, out, name, timeout=15.0, **checks):
    deadline = time.monotonic() + timeout
    error = None
    while True:
        data = host.shot()
        try:
            shot = shots.Shot(data).check(name, **checks)
            break
        except shots.ShotError as failure:
            error = failure
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.4)
    (out / name).write_bytes(data)
    note(f"{name}: {shot.width}x{shot.height}, {shot.colors()} colours, mean luminance {shot.mean_luma():.1f}")
    return shot


def above_composer(frame, message, composer):
    body = label(frame, message)
    field = control(frame, composer, "editor")
    if "fh" not in body:
        raise VerifyError(f"{message[:32]!r} frame has no full bounds to compare with the composer")
    full_top = body["fy"] - body["fh"] / 2.0
    full_bottom = body["fy"] + body["fh"] / 2.0
    visible_top = body["y"] - body["h"] / 2.0
    visible_bottom = body["y"] + body["h"] / 2.0
    field_top = field["y"] - field["h"] / 2.0
    if visible_top > full_top + 0.5 or visible_bottom < full_bottom - 0.5:
        raise VerifyError(
            f"{message[:32]!r} is clipped: rows {visible_top:.0f}..{visible_bottom:.0f} of "
            f"{full_top:.0f}..{full_bottom:.0f} are visible")
    if full_bottom > field_top + 0.5:
        raise VerifyError(
            f"{message[:32]!r} bottom at y={full_bottom:.0f} is not above the composer at y={field_top:.0f}")
    # Bubble padding (9) + row padding (4) + composer padding and rule (11) leave a 24 pt gap
    # when the newest row is settled against the composer; a wider gap is a blank band from a
    # frame painted before measured heights landed.
    if field_top - full_bottom > 32.0:
        raise VerifyError(
            f"{message[:32]!r} bottom at y={full_bottom:.0f} leaves a {field_top - full_bottom:.0f} pt "
            f"blank band above the composer at y={field_top:.0f}")
    return True


def need(frame, *wanted):
    for part, role in wanted:
        control(frame, part, role)
    return True


def need_top(frame):
    for text in TOP_TEXTS:
        label(frame, text)
    return True


def desktop(host, target, out):
    frame = wait_for(host, "the chat window", lambda f: need(
        f, ("Alex Chen", "button"), ("Engineering", "button"), ("Maya Patel", "button"),
        ("Search chats", "editor"), ("Message Alex", "editor"), ("Send", "button"),
        ("Top", "button"), ("Latest", "button")))
    capture(host, out, f"{target}-wide-alex.png", bubbles=((0.01, 0.5, 0.95),))

    tap(host, control(frame, "Engineering", "button"))
    frame = wait_for(host, "the Engineering chat", lambda f: need(f, ("Top", "button")) and above_composer(f, NEWEST, "Message Engineering"))
    capture(host, out, f"{target}-wide-10k.png", bubbles=((0.01, 0.6, 0.9),))

    tap(host, control(frame, "Top", "button"))
    frame = wait_for(host, "the top of Engineering", need_top)
    capture(host, out, f"{target}-top.png", bubbles=((0.01, 0.0, 1.0),))


def mobile(host, target, out):
    frame = wait_for(host, "the chat screen", lambda f: need(
        f, ("Chats", "button"), ("Message Alex", "editor"), ("Send", "button"),
        ("Top", "button"), ("Latest", "button")))
    capture(host, out, f"{target}-chat.png", bubbles=((0.01, 0.5, 0.95),), bright=IOS_STATUS_BAR)

    tap(host, control(frame, "Chats", "button"))
    frame = wait_for(host, "the chat list", lambda f: need(
        f, ("Search chats", "editor"), ("Alex Chen", "button"), ("Engineering", "button"), ("Maya Patel", "button")))
    capture(host, out, f"{target}-list.png")

    tap(host, control(frame, "Engineering", "button"))
    frame = wait_for(host, "the Engineering chat", lambda f: need(f, ("Top", "button")) and above_composer(f, NEWEST, "Message Engineering"))
    capture(host, out, f"{target}-10k.png", bubbles=((0.01, 0.6, 0.9),), bright=IOS_STATUS_BAR)

    tap(host, control(frame, "Top", "button"))
    frame = wait_for(host, "the top of Engineering", need_top)
    capture(host, out, f"{target}-top.png", bubbles=((0.01, 0.0, 1.0),), bright=IOS_STATUS_BAR)


def appearance(style):
    device = os.environ.get("APP_SIMULATOR", "booted")
    subprocess.run(["xcrun", "simctl", "ui", device, "appearance", style], check=True, timeout=60)


def theme(host, target, out):
    frame = wait_for(host, "Notes", lambda f: len(f["nodes"]) > 0)
    light = capture(host, out, f"{target}-theme-light.png", luma=120.0, timeout=60.0)
    appearance("dark")
    dark = capture(host, out, f"{target}-theme-dark.png", luma=12.0, max_luma=80.0, timeout=60.0)
    appearance("light")
    again = capture(host, out, f"{target}-theme-light2.png", luma=120.0, timeout=60.0)
    if light.mean_luma() - dark.mean_luma() < 60.0:
        raise VerifyError(f"Notes did not follow dark mode: light {light.mean_luma():.1f}, dark {dark.mean_luma():.1f}")
    if abs(again.mean_luma() - light.mean_luma()) > 40.0:
        raise VerifyError(f"Notes did not return to light mode: {light.mean_luma():.1f} then {again.mean_luma():.1f}")


def ios_session(target, out, run, retry):
    for attempt in (1, 2):
        try:
            with tempfile.TemporaryDirectory() as directory:
                host = Host(target, directory)
                host.open()
                try:
                    run(host, target, out)
                    return
                finally:
                    host.close()
        except Failure as error:
            if error.details.get("code") != "Timeout" or not retry or attempt == 2:
                raise
            note(f"::warning title=iOS launch retried::{target} {run.__name__} attempt {attempt} timed out: {error}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True, choices=("linux", "macos", "windows", "ios", "android"))
    parser.add_argument("--shots", required=True, type=Path)
    parser.add_argument("--theme", action="store_true", help="check Notes follows the iOS simulator appearance")
    args = parser.parse_args()
    args.shots.mkdir(parents=True, exist_ok=True)
    run = theme if args.theme else desktop if args.target in DESKTOP else mobile
    if args.target == "ios":
        ios_session(args.target, args.shots, run, retry=not args.theme)
    else:
        with tempfile.TemporaryDirectory() as directory:
            host = Host(args.target, directory)
            host.open()
            try:
                run(host, args.target, args.shots)
            finally:
                host.close()
    note(f"{args.target} {'theme' if args.theme else 'screenshots'} verified in {args.shots}")


if __name__ == "__main__":
    try:
        main()
    except (VerifyError, shots.ShotError, Failure) as error:
        print(f"FAILED: {error}", file=sys.stderr, flush=True)
        sys.exit(1)
