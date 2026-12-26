#!/usr/bin/python3
import argparse
import contextlib
import json
import os
from pathlib import Path
import base64
import re
import subprocess as sp
import sys
import tempfile
import time

from transport import ROOT, OUTPUT, TARGETS, Failure, Transport, delegated_replay
from generate import declarations

SOURCE = Path(os.environ.get("APP_DIR", ROOT / "examples/notes")) / "app.blood"
if SOURCE.is_relative_to(ROOT):
    SOURCE = SOURCE.relative_to(ROOT)
_, LINES = declarations((ROOT / SOURCE).parent)
ROLES = {5: "heading", 6: "label", 7: "button", 8: "editor"}


def location(control, lines):
    if not isinstance(control, str):
        return None
    if control in lines and not control.endswith("*"):
        return lines[control]
    matches = [key for key in lines if key.endswith("*") and control.startswith(key[:-1])
               and len(control) >= len(key)]
    if matches:
        return lines[max(matches, key=len)]


def source(control):
    found = location(control, LINES)
    if found:
        return f"{SOURCE}:{found[0]}"


def sources(ids):
    if not isinstance(ids, list) or not ids or not all(isinstance(key, str) and key for key in ids):
        raise Failure("InvalidArguments", "source requires one or more control IDs")
    _, lines = declarations((ROOT / SOURCE).parent)
    rows = []
    for key in ids:
        row = dict(version=1, op="source")
        found = location(key, lines)
        if found and found[1]:
            row["result"] = dict(id=key, file=SOURCE.as_posix(), line=found[0], function=found[1])
        else:
            row["failure"] = dict(code="UnknownSource", id=key, message="No unique declaration for this control ID")
        rows.append(row)
    return rows


def xdo(*args):
    return sp.check_output(["xdotool", *map(str, args)], text=True, timeout=5).strip()


class Host(Transport):
    def open(self):
        super().open()
        self.starting = True
        if self.target == "linux":
            title = re.escape(os.environ.get("APP_NAME", "Notes"))
            self.window = xdo("search", "--sync", "--onlyvisible", "--all", "--pid", self.proc.pid, "--name", f"^{title}$")
            xdo("windowactivate", "--sync", self.window)

    def send(self, timeout=None):
        if timeout is None:
            timeout = 30 if self.external else 6
            if self.starting and self.target == "ios":
                timeout = 180
            elif self.starting and self.target == "android":
                timeout = 60
        frame = self.request("see", {}, timeout=timeout)
        self.starting = False
        for node in frame["nodes"]:
            if not isinstance(node["role"], str):
                node["role"] = ROLES.get(node["role"], "other")
            node["ref"] = f"{self.generation}:{node.pop('uid')}"
            node["source"] = source(node["id"])
        return frame

    def shot(self):
        if self.target == "headless":
            raise Failure("Unsupported", "headless has no window; use --on linux")
        if self.external:
            image = base64.b64decode(self.request("shot", {})["png"], validate=True)
        else:
            image = sp.check_output(["import", "-window", self.window, "png:-"], timeout=6)
        if not image.startswith(b"\x89PNG\r\n\x1a\n"):
            raise Failure("Protocol", "host did not return a PNG")
        return image

    def activate(self, node):
        import pyatspi
        deadline = time.monotonic() + 2
        matches = []
        while not matches and time.monotonic() < deadline:
            for app in pyatspi.Registry.getDesktop(0):
                if app.get_process_id() == self.proc.pid:
                    matches.extend(child for child in app if child.name == node["name"]
                                   and child.getRole() == pyatspi.ROLE_PUSH_BUTTON)
            if not matches:
                time.sleep(.05)
        if len(matches) != 1 or not matches[0].queryAction().doAction(0):
            raise Failure("Unsupported", "accessibility action unavailable")

    def action(self, op, node, text=""):
        if self.target == "headless" or self.external:
            reply = self.request(op, node, text)
            if self.external and reply.get("ok") is not True:
                raise Failure("Protocol", "expected action acknowledgement")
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
        self.control = None
        self.image = None
        self.before = None
        op = step["op"]
        if op == "wait":
            expect = step["until"]
            limit = step["timeout_ms"]
            if (not isinstance(expect, dict) or not expect or set(expect) - {"status", "text", "pending"}
                    or any(type(v) is not (int if k == "pending" else str) for k, v in expect.items())
                    or type(limit) is not int or not 0 < limit <= 60000):
                raise Failure("InvalidWait", "invalid wait: provide until and timeout_ms (1–60000)")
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
                time.sleep(min(.015, max(0, deadline - time.monotonic())))
            raise Failure("Timeout", "wait condition pending", until=expect, observed=summary(frame))
        if op == "reopen":
            self.close()
            self.open()
        frame = self.send()
        self.before = frame
        if op == "shot":
            self.image = self.shot()
            return frame
        if op in ("see", "reopen"):
            return frame
        if op == "back":
            self.action(op, {})
            return self.send()
        if op not in ("tap", "type", "activate"):
            raise Failure("Unsupported", "unsupported action")
        selector = step["target"]
        if isinstance(selector, str):
            selector = {"id": selector}
        if not isinstance(selector, dict) or set(selector) not in ({"id"}, {"ref"}, {"role", "name"}) or not all(isinstance(v, str) and v for v in selector.values()):
            raise ValueError("expected id, ref or role and name")
        matches = [n for n in frame["nodes"] if all(n[k] == v for k, v in selector.items())]
        if len(matches) != 1:
            raise Failure("Ambiguous" if matches else "Stale", "stale or ambiguous target; run see", matches=len(matches))
        node = matches[0]
        self.control = node["id"] or {"role": node["role"], "name": node["name"]}
        self.source = node["source"]
        if step.get("control", self.control) != self.control:
            raise Failure("Mismatch", "selector resolved to a different control",
                          expected=step["control"], observed=self.control)
        node["uid"] = int(node["ref"].split(":")[1])
        if op == "type":
            focused = node["focused"] or (node["id"] == "text" and any(
                not n["id"] and n["focused"] and n["role"] == "editor" and n["name"] == node["name"]
                for n in frame["nodes"]))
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
                raise Failure("Unsupported", "unsupported accessibility action")
            self.action(op, node)
        return self.send()


def summary(frame):
    return {k: frame.get(k) for k in ("text", "status", "pending")}


def controls(frame):
    if not frame:
        return {}
    return {n["id"]: (n["name"], n["focused"]) for n in frame["nodes"] if n["id"]}


def changes(before, after):
    old, new = controls(before), controls(after)
    diff = {}
    if old.keys() - new.keys():
        diff["gone"] = sorted(old.keys() - new.keys())
    if new.keys() - old.keys():
        diff["shown"] = sorted(new.keys() - old.keys())
    for key in sorted(new.keys() & old.keys()):
        name, focused = new[key]
        if name != old[key][0] and key not in ("status", "text"):
            diff.setdefault("renamed", {})[key] = name
        if focused and not old[key][1]:
            diff["focus"] = key
    return diff


def text_delta(old, new):
    start, end = 0, 0
    common = min(len(old), len(new))
    while start < common and old[start] == new[start]:
        start += 1
    while end < common - start and old[-1 - end] == new[-1 - end]:
        end += 1
    return dict(at=start, remove=len(old) - start - end, insert=new[start:len(new) - end])


@contextlib.contextmanager
def session(target):
    with tempfile.TemporaryDirectory() as tmp, contextlib.closing(Host(target, tmp)) as host:
        host.open()
        host.last = {}
        host.frame = None
        yield host


def validate(trace, replay=False):
    if not isinstance(trace, dict) or trace.get("version") != 1 or not isinstance(trace.get("steps"), list) or not trace["steps"]:
        raise Failure("InvalidTrace", "expected protocol version 1 and nonempty steps")
    for index, step in enumerate(trace["steps"], 1):
        if not isinstance(step, dict) or not isinstance(step.get("op"), str):
            raise Failure("InvalidStep", "expected action object with op", step=index)
        if replay and not isinstance(step.get("expect"), dict):
            raise Failure("InvalidTrace", "replay requires a recorded trace", step=index)


def run(trace, target, record=False, emit=print, live=None, replay=False):
    validate(trace, replay)
    if replay and delegated_replay(trace, target, emit):
        return
    with contextlib.nullcontext(live) if live else session(target) as host:
        for index, step in enumerate(trace["steps"], 1):
            try:
                frame = host.step(step)
                if (record or replay) and step["op"] not in ("wait", "see", "shot"):
                    deadline = time.monotonic() + 2
                    while frame["pending"]:
                        time.sleep(.015)
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise Failure("Timeout", "action has pending work", observed=summary(frame))
                        frame = host.send(timeout=remaining)
                state = summary(frame)
                if record:
                    step["expect"] = state
                    if host.control:
                        step["control"] = host.control
                        if isinstance(step.get("target"), dict) and "ref" in step["target"]:
                            step["target"] = host.control
                        if host.source:
                            step["source"] = host.source
                        if step["op"] == "tap" and any(n["id"] == host.control and n["role"] == "editor"
                                                       and n["focused"] for n in frame["nodes"]):
                            step["expect_focus"] = host.control
                if "expect_focus" in step and not any(n["id"] == step["expect_focus"] and n["focused"]
                                                      for n in frame["nodes"]):
                    raise Failure("Mismatch", "editor did not receive focus", expected=step["expect_focus"])
                if "expect" in step and step["expect"] != state:
                    raise Failure("Mismatch", "semantic state differs", expected=step["expect"], observed=state)
                diff = {k: v for k, v in state.items() if host.last.get(k) != v}
                if "text" in diff and len(diff["text"]) > 256 and "text" in host.last:
                    diff["text_delta"] = text_delta(host.last["text"], diff.pop("text"))
                if host.frame or host.before:
                    diff.update(changes(host.frame or host.before, frame))
                if host.image:
                    diff["png"] = base64.b64encode(host.image).decode()
                emit(json.dumps(dict(version=1, host=target, step=index, op=step["op"],
                                     result=frame if step["op"] == "see" else diff), ensure_ascii=False))
                host.last = state
                host.frame = frame
            except Exception as e:
                control = host.control or step.get("control") or step.get("target")
                if isinstance(control, dict) and "id" in control:
                    control = control["id"]
                if step["op"] == "wait" and isinstance(step.get("until"), dict):
                    control = next((k for k in step["until"] if source(k)), None)
                details = e.details if isinstance(e, Failure) else dict(code="InvalidStep", message=str(e))
                details.update(host=target, step=index, action=step["op"], control=control,
                               source=host.source or source(control) or step.get("source"))
                raise Failure(**details) from e


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Failure("InvalidArguments", message)


def main():
    parser = Parser()
    parser.add_argument("command", choices=["ui", "record", "replay", "mcp"])
    parser.add_argument("trace", nargs="?")
    parser.add_argument("args", nargs="*")
    parser.add_argument("--on", default="headless")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--until", type=json.loads)
    parser.add_argument("--timeout-ms", type=int)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.command == "mcp":
        from server import serve
        return serve(sys.modules[__name__], args.on)
    if args.command == "ui" and args.trace == "source":
        rows = sources(args.args)
        for row in rows:
            print(json.dumps(row, ensure_ascii=False))
        sys.exit(int(any("failure" in row for row in rows)))
    if not args.trace:
        parser.error("provide an action, trace path, or - for stdin")
    if args.command == "ui" and args.trace in ("see", "tap", "activate", "back", "type", "wait", "shot", "reopen"):
        step = {"op": args.trace}
        n = {"tap": 1, "activate": 1, "type": 2}.get(args.trace, 0)
        if len(args.args) != n:
            parser.error(f"{args.trace} needs {n} arguments")
        if args.trace in ("tap", "type", "activate"):
            step["target"] = args.args[0]
        if args.trace == "type":
            step["text"] = args.args[1]
        if args.trace == "wait":
            step.update(until=args.until, timeout_ms=args.timeout_ms)
        steps = [{"op": "tap", "target": step["target"]}] if args.trace == "type" else []
        trace = dict(version=1, steps=[*steps, step])
    else:
        trace = json.loads(sys.stdin.read() if args.trace == "-" else Path(args.trace).read_text(encoding="utf-8"))
    validate(trace, args.command == "replay")
    recording = args.command == "record"
    targets = TARGETS if args.on == "all" else args.on.split(",")
    if recording and (not args.out or len(targets) != 1):
        raise ValueError("record requires one host and --out")
    def emit(line):
        if args.trace == "shot" and args.out:
            data = json.loads(line)
            args.out.write_bytes(base64.b64decode(data["result"].pop("png")))
            data["result"]["path"] = str(args.out)
            line = json.dumps(data)
        print(line, flush=True)
    failures = 0
    for target in targets:
        try:
            run(trace, target, recording, emit, replay=args.command == "replay")
        except Exception as error:
            failures += 1
            details = error.details if isinstance(error, Failure) else dict(code="HostError", message=str(error))
            print(json.dumps(dict(version=1, failure=dict(details, host=target))), flush=True)
    if failures:
        sys.exit(1)
    if recording:
        args.out.write_text(json.dumps(trace, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except Exception as e:
        details = e.details if isinstance(e, Failure) else dict(code="InvalidInput", message=str(e))
        print(json.dumps({"version": 1, "failure": details}, default=str))
        sys.exit(1)
