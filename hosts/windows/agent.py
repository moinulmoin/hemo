import ctypes as c
from ctypes import wintypes as w
import hmac
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def output(value):
    print(json.dumps(value), flush=True)


def windows_api():
    global api
    api = c.WinDLL("user32", use_last_error=True)
    api.SetProcessDPIAware()
    api.FindWindowExW.argtypes = [w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR]
    api.FindWindowExW.restype = w.HWND
    api.ChildWindowFromPointEx.argtypes = [w.HWND, w.POINT, w.UINT]
    api.ChildWindowFromPointEx.restype = w.HWND
    api.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
    api.SendMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    api.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    api.MapWindowPoints.argtypes = [w.HWND, w.HWND, c.POINTER(w.POINT), w.UINT]
    api.GetDpiForWindow.argtypes = [w.HWND]
    api.SetForegroundWindow.argtypes = [w.HWND]
    api.keybd_event.argtypes = [w.BYTE, w.BYTE, w.DWORD, c.c_void_p]


def window(proc):
    limit = time.monotonic() + 12
    while proc.poll() is None and time.monotonic() < limit:
        hwnd = None
        while hwnd := api.FindWindowExW(None, hwnd, "BloodUiWindowClass", None):
            pid = w.DWORD()
            api.GetWindowThreadProcessId(hwnd, c.byref(pid))
            if pid.value == proc.pid:
                return hwnd
        time.sleep(.025)
    raise ValueError("no application window")


def frame(proc, hwnd):
    proc.stdin.write(b"?")
    proc.stdin.flush()
    api.PostMessageW(hwnd, 0, 0, 0)
    line = proc.stdout.readline(16 * 1024 * 1024)
    if not line:
        raise ValueError("application closed its development pipe")
    return json.loads(line)


def target(hwnd, node, action):
    scale = api.GetDpiForWindow(hwnd) / 96
    x = action.get("x", node["x"])
    y = action.get("y", node["y"])
    point = w.POINT(round(x * scale), round(y * scale))
    child = api.ChildWindowFromPointEx(hwnd, point, 7)
    if not child:
        raise ValueError("target outside client area")
    api.MapWindowPoints(hwnd, child, c.byref(point), 1)
    return child, (point.y << 16) | (point.x & 65535)


def request(proc, hwnd, action):
    op = action["op"]
    state = frame(proc, hwnd)
    if op == "see":
        return state
    if op == "shot":
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", Path(__file__).with_suffix(".ps1"), str(proc.pid)],
            stdout=subprocess.PIPE, timeout=5, check=True)
        return {"png": result.stdout.decode("ascii").strip()}
    elif op == "activate":
        node = next((n for n in state["nodes"] if n["uid"] == action["uid"]), None)
        if not node or node["role"] != 7:
            raise ValueError("expected a visible button")
        result = subprocess.run([sys.executable, "-X", "utf8", Path(__file__).with_name("invoke.py"), str(hwnd)],
                                env=dict(os.environ, APP_CONTROL=node["name"]), timeout=5,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
        if result.returncode:
            raise ValueError(result.stderr.strip() or f"UI Automation exited with status {result.returncode}")
    elif op == "back":
        api.SendMessageW(hwnd, 256, 27, 1)
        api.SendMessageW(hwnd, 257, 27, 1)
    else:
        node = next((n for n in state["nodes"] if n["uid"] == action["uid"]), None)
        if not node:
            raise ValueError("stale target")
        child, xy = target(hwnd, node, action)
        if op == "tap":
            api.SendMessageW(child, 513, 1, xy)
            api.SendMessageW(child, 514, 0, xy)
        elif op == "select":
            if not node["focused"] or node["role"] != 8:
                raise ValueError("expected focused editor")
            count = int(action.get("text") or 0)
            api.SetForegroundWindow(hwnd)
            time.sleep(.05)
            api.keybd_event(0x10, 0, 0, None)
            time.sleep(.05)
            api.SendMessageW(child, 256, 36, 1)
            api.SendMessageW(child, 257, 36, 1)
            for _ in range(count):
                api.SendMessageW(child, 256, 39, 1)
                api.SendMessageW(child, 257, 39, 1)
            time.sleep(.05)
            api.keybd_event(0x10, 0, 2, None)
        elif not node["focused"] or node["role"] != 8:
            raise ValueError("expected focused editor")
        elif op in ("type", "enter"):
            text = "\r" if op == "enter" else action["text"]
            for ch in memoryview(text.encode("utf-16-le")).cast("H"):
                api.SendMessageW(child, 258, ch, 1)
        elif op in ("left", "end"):
            key = 37 if op == "left" else 35
            api.SendMessageW(child, 256, key, 1)
            api.SendMessageW(child, 257, key, 1)
        else:
            raise ValueError("unsupported operation")
    time.sleep(.045)
    return {"ok": True}


def main():
    token = os.environ.pop("APP_AGENT_TOKEN", "")
    if len(token) != 64 or not hmac.compare_digest(sys.stdin.buffer.readline(66), (token + "\n").encode()):
        return
    root = Path(__file__).resolve().parents[2]
    build = root / ("." + (root / "tools/name").read_text().strip()) / "windows/dev"
    binary = build / os.environ.get("APP_NAMESPACE", "notes") / (os.environ.get("APP_NAME", "Notes") + ".exe")
    if sys.platform != "win32" or not binary.is_file():
        output({"error": "Unsupported", "message": "run on Windows with a Windows dev build"})
        return
    windows_api()
    with subprocess.Popen([binary], cwd=os.environ["APP_FILES_DIR"], env=dict(os.environ, APP_AGENT_TOKEN=token),
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            proc.stdin.write(token.encode())
            hwnd = window(proc)
            for line in sys.stdin.buffer:
                try:
                    output(request(proc, hwnd, json.loads(line)))
                except (ValueError, subprocess.SubprocessError) as err:
                    output({"error": "Unsupported", "message": str(err)})
        finally:
            proc.kill()


if __name__ == "__main__":
    main()
