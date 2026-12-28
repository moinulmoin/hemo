import contextlib
import json
import sys

from transport import Failure, TARGETS


def tool(name, description):
    return dict(name=name, description=description, inputSchema={
        "type": "object", "required": ["steps"], "additionalProperties": False,
        "properties": {
            "on": {"type": "string", "description": ", ".join(TARGETS) + "; replay also accepts all or CSV"},
            "steps": {"type": "array", "minItems": 1, "items": {
                "type": "object", "required": ["op"], "properties": {
                    "op": {"enum": ["see", "tap", "type", "activate", "back", "wait", "shot", "reopen"]},
                    "target": {"description": "stable id string, {ref}, or {role,name}"},
                    "text": {"type": "string"}, "left": {"type": "integer"}, "end": {"type": "boolean"},
                    "until": {"type": "object", "description": "subset of text/status/pending or {control: ID, name: exact visible name}"},
                    "timeout_ms": {"type": "integer", "minimum": 1, "maximum": 60000},
                    "expect": {"type": "object"},
                },
            }},
        },
    })


TOOLS = [
    dict(name="source", description="Look up the file, line and enclosing function of app control IDs without running the app.",
         inputSchema={"type": "object", "required": ["ids"], "additionalProperties": False,
                      "properties": {"ids": {"type": "array", "minItems": 1, "items": {"type": "string"}}}}),
    tool("ui", "Run steps on a persistent dev host. Tap before typing. Wait needs until and timeout_ms."),
    tool("record", "Run a fresh fixture and return steps with portable semantic expectations. Plaintext."),
    tool("replay", "Run recorded steps on fresh hosts. Stops at the first differing step per host."),
]


def content(value):
    return dict(type="text", text=json.dumps(value, ensure_ascii=False))


def call(ui, params, default, stack, hosts):
    name = params["name"]
    args = params["arguments"]
    if name == "source":
        rows = ui.sources(args.get("ids"))
        return dict(content=[content(row) for row in rows], isError=any("failure" in row for row in rows))
    on = args.get("on", default)
    targets = TARGETS if on == "all" else on.split(",")
    if name not in ("ui", "record", "replay") or (name != "replay" and len(targets) != 1):
        raise Failure("InvalidArguments", "choose ui or record on one host, or replay")
    trace = dict(version=1, steps=args["steps"])
    ui.validate(trace, name == "replay")
    results = []
    failed = False

    def emit(line):
        row = json.loads(line)
        png = row["result"].pop("png", None)
        results.append(content(row))
        if png:
            results.append(dict(type="image", mimeType="image/png", data=png))

    for target in targets:
        try:
            if name == "ui" and target not in hosts:
                hosts[target] = stack.enter_context(ui.session(target))
            ui.run(trace, target, name == "record", emit, hosts.get(target) if name == "ui" else None,
                   replay=name == "replay")
        except Exception as error:
            failed = True
            details = error.details if isinstance(error, Failure) else dict(code="HostError", message=str(error))
            results.append(content(dict(failure=dict(details, host=target))))
            if name == "ui" and target in hosts and details["code"] in ("HostClosed", "HostError", "Timeout", "Protocol"):
                hosts.pop(target).close()
    if name == "record" and not failed:
        results.append(content(trace))
    return dict(content=results, isError=failed)


def serve(ui, default):
    hosts = {}
    with contextlib.ExitStack() as stack:
        for line in sys.stdin:
            response = dict(jsonrpc="2.0", id=None)
            try:
                request = json.loads(line)
                method = request["method"]
                if "id" not in request:
                    continue
                response["id"] = request["id"]
                params = request.get("params", {})
                if method == "initialize":
                    version = params.get("protocolVersion")
                    if version not in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"):
                        version = "2025-11-25"
                    response["result"] = dict(protocolVersion=version, capabilities=dict(tools={}),
                                              serverInfo=dict(name="native-ui", version="0.1.5"))
                elif method == "ping":
                    response["result"] = {}
                elif method == "tools/list":
                    response["result"] = dict(tools=TOOLS)
                elif method == "tools/call":
                    response["result"] = call(ui, params, default, stack, hosts)
                else:
                    response["error"] = dict(code=-32601, message="Method not found")
            except Failure as error:
                response["result"] = dict(content=[content(error.details)], isError=True)
            except json.JSONDecodeError:
                response["error"] = dict(code=-32700, message="Parse error")
            except (KeyError, TypeError, AttributeError):
                response["error"] = dict(code=-32602, message="Invalid parameters")
            print(json.dumps(response), flush=True)
