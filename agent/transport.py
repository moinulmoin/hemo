import json
import os
from pathlib import Path
import queue
import secrets
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / ("." + (ROOT / "tools/name").read_text().strip())
TARGETS = ("headless", "linux", "windows", "android", "ios", "macos")


class Failure(ValueError):
    def __init__(self, code, message, **details):
        super().__init__(message)
        self.details = dict(code=code, message=message, **details)


def delegated_replay(trace, target, emit):
    runners = json.loads(os.environ.get("APP_AGENT_RUNNERS", "{}"))
    if target not in runners:
        return False
    command = runners[target]
    if target not in TARGETS or not isinstance(command, list) or not command or not all(
            isinstance(arg, str) and arg for arg in command):
        raise Failure("InvalidRunner", "APP_AGENT_RUNNERS must map hosts to nonempty argument arrays")
    env = dict(os.environ)
    env.pop("APP_AGENT_RUNNERS")
    env.pop("APP_AGENT_TOKEN", None)
    proc = subprocess.run([*command, "replay", "-", "--on", target], env=env,
                          input=json.dumps(trace).encode(), stdout=subprocess.PIPE, timeout=600)
    count = 0
    for line in proc.stdout.splitlines():
        row = json.loads(line)
        if row.get("version") != 1:
            raise Failure("Protocol", "runner returned an incompatible protocol")
        if "failure" in row:
            raise Failure(**row["failure"])
        if (count >= len(trace["steps"]) or row.get("step") != count + 1 or row.get("host") != target
                or row.get("op") != trace["steps"][count]["op"] or "result" not in row):
            raise Failure("Protocol", "runner returned an unexpected replay step")
        count += 1
        emit(line.decode("utf-8"))
    if proc.returncode or count != len(trace["steps"]):
        raise Failure("RunnerFailed", "incomplete replay; check the remote SDK, dev build and runner command")
    return True


def receive(pipe, replies):
    while True:
        line = pipe.readline(32 * 1024 * 1024)
        replies.put(line)
        if not line.endswith(b"\n"):
            return


class Transport:
    def __init__(self, target, directory):
        self.target = target
        self.directory = directory
        self.proc = None
        self.external = target not in ("headless", "linux")
        self.reopen = False

    def open(self):
        self.generation = secrets.token_hex(8)
        token = secrets.token_hex(32)
        env = dict(os.environ, APP_AGENT_TOKEN=token, APP_FILES_DIR=self.directory, PYTHONIOENCODING="utf-8",
                   APP_AGENT_REOPEN=str(int(self.reopen)))
        if self.target not in TARGETS:
            raise Failure("Unsupported", f"unknown host {self.target}")
        if self.external:
            adapter = ROOT / "hosts" / self.target / "agent.py"
            if not adapter.is_file():
                raise Failure("Unsupported", f"no {self.target} dev adapter installed")
            command, cwd = [sys.executable, "-u", adapter], ROOT
        else:
            binary = OUTPUT / self.target / "dev" / env.get("APP_NAMESPACE", "notes") / env.get("APP_NAME", "Notes")
            if sys.platform == "win32":
                binary = binary.with_name(binary.name + ".exe")
            if env.get("APP_HOT_LIBRARY"):
                binary = OUTPUT / self.target / "watch/hemo_host/runner"
            if not binary.is_file():
                raise Failure("NotBuilt", f"build {self.target} dev first")
            command, cwd = [binary], self.directory
        self.proc = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.replies = queue.SimpleQueue()
        self.reader = threading.Thread(target=receive, args=(self.proc.stdout, self.replies), daemon=True)
        self.reader.start()
        self.proc.stdin.write((token + "\n").encode())
        self.proc.stdin.flush()
        self.reopen = True

    def close(self):
        if not self.proc:
            return
        proc, self.proc = self.proc, None
        try:
            proc.stdin.close()
        except BrokenPipeError:
            pass
        if self.external:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        else:
            proc.kill()
        proc.wait(timeout=4)
        self.reader.join(timeout=1)
        if not self.reader.is_alive():
            proc.stdout.close()

    def request(self, op, node, text="", timeout=6):
        request = dict(op=op, uid=node.get("uid", 0), text=text, x=node.get("x", 0), y=node.get("y", 0))
        if self.external:
            request["id"] = node.get("id", "")
        self.proc.stdin.write(json.dumps(request, ensure_ascii=False).encode() + b"\n")
        self.proc.stdin.flush()
        try:
            line = self.replies.get(timeout=timeout)
        except queue.Empty:
            raise Failure("Timeout", "host timeout") from None
        if not line:
            raise Failure("HostClosed", "host closed without replying")
        if not line.endswith(b"\n"):
            raise Failure("Protocol", "truncated or oversized response")
        reply = json.loads(line)
        if "error" in reply:
            raise Failure(reply["error"], reply.get("message", "host action failed"))
        return reply
