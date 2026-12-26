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
        env = dict(os.environ, APP_AGENT_TOKEN=token, APP_FILES_DIR=self.directory,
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
