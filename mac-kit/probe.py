import json
import os
import signal
import subprocess
import time
from pathlib import Path

proc = subprocess.Popen(["cua-driver", "mcp", "--legacy-mcp", "--direct"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)


def rpc(method, **params):
    msg = dict(jsonrpc="2.0", method=method, params=params)
    if not method.startswith("notifications"):
        msg["id"] = time.time_ns() // 1000000
    print(json.dumps(msg), file=proc.stdin, flush=True)
    if "id" in msg:
        for line in proc.stdout:
            reply = json.loads(line)
            if reply.get("id") == msg["id"]:
                if "error" in reply:
                    raise RuntimeError(reply["error"])
                return reply["result"]


session = "messages-protocol-check"
def call(tool, **args):
    r = rpc("tools/call", name=tool, arguments=dict(session=session, **args))
    print(tool, "error?", r.get("isError"), [(c.get("type"), len(c.get("data", ""))) for c in r.get("content", [])])
    print(str(r.get("structuredContent") or r["content"][0].get("text"))[:1200])
    if r.get("isError"):
        raise RuntimeError(tool)
    return r.get("structuredContent", {})


rpc("initialize", protocolVersion="2024-11-05", capabilities={}, clientInfo=dict(name="messages", version="1"))
rpc("notifications/initialized")
pid = None
try:
    call("get_guide", topic="overview")
    for tool in rpc("tools/list")["tools"]:
        if tool["name"] in ("launch_app","agent_display","get_window_state","list_apps","quit_app","end_session","screenshot","get_guide"):
            print(tool["name"], str(tool["inputSchema"])[:2500])
    call("check_permissions")
    display = call("agent_display", action="create", width=1440, height=900, name="Test")
    launch = call("launch_app", name=str(Path(".oneg/macos/release/messages/Messages.app").resolve()))
    pid = launch["pid"]
    assert launch["self_activation_suppressed"]
    time.sleep(0.5)
    wid = call("list_windows", pid=pid)["windows"][0]["window_id"]
    call("set_window_frame", pid=pid, window_id=wid, x=display["x"]+40, y=display["y"]+40, width=820, height=580)
    call("list_windows", pid=pid)
    call("get_window_state", pid=pid, window_id=wid, include_screenshot=True, include_accessibility_tree=False, display_only=True)
    print("apps", call("list_apps").keys())
    call("get_window_state", pid=pid, window_id=wid, include_screenshot=False, include_accessibility_tree=True)
finally:
    if pid:
        os.kill(pid, signal.SIGTERM)
    call("end_session")
    proc.stdin.close()
    print(proc.wait(timeout=10))
