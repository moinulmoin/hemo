#!/usr/bin/python3
import argparse
import contextlib
import json
import os
from pathlib import Path
import secrets
import select
import subprocess as sp
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / ("." + (ROOT / "tools/name").read_text().strip())
SOURCE = "examples/notes/app.blood"
LINES = (ROOT / SOURCE).read_text().splitlines()
ROLES = {5: "heading", 6: "label", 7: "button", 8: "editor"}


def source(control):
    if not control:
        return None
    for number, line in enumerate(LINES, 1):
        if f'"{control}"' in line:
            return f"{SOURCE}:{number}"


def xdo(*args):
    return sp.check_output(["xdotool", *map(str, args)], text=True, timeout=5).strip()


class Host:
    def __init__(self, target, directory):
        self.target = target
        self.directory = directory
        self.proc = None
        self.generation = secrets.token_hex(8)

    def open(self):
        binary = OUTPUT / self.target / "dev/notes/Notes"
        token = secrets.token_hex(32)
        self.proc = sp.Popen([binary], cwd=self.directory, stdin=sp.PIPE, stdout=sp.PIPE,
                             env={**os.environ, "APP_AGENT_TOKEN": token, "APP_FILES_DIR": self.directory})
        self.proc.stdin.write((token + "\n").encode())
        self.proc.stdin.flush()
        if self.target == "linux":
            self.window = xdo("search", "--sync", "--onlyvisible", "--all", "--pid", self.proc.pid, "--name", "^Notes$")
            xdo("windowactivate", "--sync", self.window)

    def close(self):
        if self.proc:
            self.proc.kill()
            self.proc.wait(timeout=4)
            self.proc.stdin.close()
            self.proc.stdout.close()
            self.generation = secrets.token_hex(8)

    def send(self, op="see", node=None, text="", timeout=6):
        node = node or {}
        request = dict(op=op, uid=node.get("uid", 0), text=text, x=node.get("x", 0), y=node.get("y", 0))
        self.proc.stdin.write(json.dumps(request, ensure_ascii=False).encode() + b"\n")
        self.proc.stdin.flush()
        if not select.select([self.proc.stdout], [], [], timeout)[0]:
            raise ValueError("host timeout")
        data = self.proc.stdout.readline()
        if not data:
            raise ValueError("host closed")
        frame = json.loads(data)
        for node in frame["nodes"]:
            node["role"] = ROLES.get(node["role"], "other")
            node["ref"] = f"{self.generation}:{node.pop('uid')}"
            node["source"] = source(node["id"])
        return frame

    def activate(self, node):
        import pyatspi
        matches = [child for app in pyatspi.Registry.getDesktop(0) if app.get_process_id() == self.proc.pid
                   for child in app if child.name == node["name"]]
        if len(matches) != 1 or not matches[0].queryAction().doAction(0):
            raise ValueError("accessibility action unavailable")

    def action(self, op, node, text=""):
        if self.target == "headless":
            self.send(op, node, text)
            return
        if xdo("getactivewindow") != self.window:
            raise ValueError("window lost focus")
        if op == "tap":
            xdo("mousemove", "--window", self.window, round(node["x"]), round(node["y"]), "click", "1")
        elif op == "activate":
            self.activate(node)
        elif op == "type":
            xdo("type", "--delay", "45", "--", text)
        else:
            xdo("key", {"left": "Left", "end": "End", "enter": "Return", "back": "Escape"}[op])
        time.sleep(.075)

    def step(self, step):
        self.source = None
        op = step["op"]
        if op == "wait":
            expect = step["until"]
            limit = step["timeout_ms"]
            if not isinstance(expect, dict) or not expect or set(expect) - {"status", "text", "pending"} or not 0 < limit <= 60000:
                raise ValueError("invalid wait")
            deadline = time.monotonic() + limit / 1000
            frame = {}
            while time.monotonic() < deadline:
                try:
                    frame = self.send(timeout=max(0, deadline - time.monotonic()))
                except ValueError as error:
                    if str(error) != "host timeout":
                        raise
                    break
                if all(frame[k] == v for k, v in expect.items()):
                    return frame
                time.sleep(.015)
            raise ValueError(f"pending {expect}, observed {summary(frame)}")
        if op == "reopen":
            self.close()
            self.open()
        frame = self.send()
        if op in ("see", "reopen"):
            return frame
        if op == "back":
            self.action(op, {})
            return self.send()
        if op not in ("tap", "type", "activate"):
            raise ValueError("unsupported action")
        selector = step["target"]
        if isinstance(selector, str):
            selector = {"id": selector}
        if not isinstance(selector, dict) or set(selector) not in ({"id"}, {"ref"}, {"role", "name"}):
            raise ValueError("expected id, ref or role and name")
        matches = [n for n in frame["nodes"] if all(n[k] == v for k, v in selector.items())]
        if len(matches) != 1:
            raise ValueError("stale or ambiguous target")
        node = matches[0]
        self.source = node["source"]
        node["uid"] = int(node["ref"].split(":")[1])
        if op == "type":
            focused = node["focused"] or (node["id"] == "text" and any(
                n["focused"] and n["role"] == "editor" for n in frame["nodes"]))
            if node["role"] != "editor" or not focused:
                raise ValueError("tap the editor before typing")
            left = step.get("left", 0)
            if type(left) is not int or not 0 <= left <= 4096:
                raise ValueError("invalid left count")
            if step.get("end"):
                self.action("end", node)
            for _ in range(left):
                self.action("left", node)
            for i, line in enumerate(step["text"].split("\n")):
                if i:
                    self.action("enter", node)
                if line:
                    self.action("type", node, line)
        else:
            if op == "activate" and node["role"] != "button":
                raise ValueError("unsupported accessibility action")
            self.action(op, node)
        return self.send()


def summary(frame):
    return {k: frame.get(k) for k in ("text", "status", "pending")}


def run(trace, target, record=False):
    if trace.get("version") != 1 or not isinstance(trace.get("steps"), list):
        raise ValueError("expected protocol version 1 and steps")
    with tempfile.TemporaryDirectory() as tmp, contextlib.closing(Host(target, tmp)) as host:
        host.open()
        last = {}
        for index, step in enumerate(trace["steps"], 1):
            try:
                frame = host.step(step)
                state = summary(frame)
                if record:
                    step["expect"] = state
                if "expect" in step and step["expect"] != state:
                    raise ValueError(f"expected {step['expect']}, got {state}")
                diff = {k: v for k, v in state.items() if last.get(k) != v}
                print(json.dumps(dict(version=1, host=target, step=index, op=step["op"],
                                      result=frame if step["op"] == "see" else diff), ensure_ascii=False))
                last = state
            except Exception as e:
                control = step.get("target")
                raise ValueError(dict(host=target, step=index, action=step, error=str(e),
                                      source=host.source or source(control if isinstance(control, str) else None))) from e


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["ui", "record", "replay"])
    parser.add_argument("trace", type=Path)
    parser.add_argument("--on", choices=["linux", "headless", "all"], default="headless")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    trace = json.loads(args.trace.read_text())
    if args.command == "replay" and not all("expect" in step for step in trace["steps"]):
        raise ValueError("replay requires a recorded trace")
    recording = args.command == "record"
    if recording and (not args.out or args.on == "all"):
        raise ValueError("record requires one host and --out")
    for target in (["headless", "linux"] if args.on == "all" else [args.on]):
        run(trace, target, recording)
    if recording:
        args.out.write_text(json.dumps(trace, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(json.dumps({"version": 1, "failure": e.args[0] if e.args else str(e)}, default=str))
        sys.exit(1)
