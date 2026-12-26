import json
import os
from pathlib import Path
import re
import sys

KEY = r"[A-Za-z0-9_.-]+"


def declarations(directory):
    paths, lines = {}, {}
    parents = []
    function = None
    code = (directory / "app.blood").read_text(encoding="utf-8")
    views = {"v", *re.findall(r"\bmut\s+(\w+)\s*:\s*ui\.View\b", code)}
    view = "(?:" + "|".join(sorted(views)) + ")"
    widget = re.compile(rf'(?:\b{view}\.\w+\(|\b(?:kit_\w+|show_editor)\([^()]*?mut\s+{view},)\s*"({KEY})(\$\{{[^}}]+\}})?"')

    def remember(key):
        if lines.setdefault(key, (number, function)) != (number, function):
            lines[key] = None

    for number, line in enumerate(code.splitlines(), 1):
        line = line.split("//", 1)[0]
        if not line.strip():
            continue
        definition = re.match(r"\s*(?:pub\s+)?fn\s+(\w+)", line)
        if definition:
            function = definition.group(1)
        indent = len(line) - len(line.lstrip())
        while parents and parents[-1][0] >= indent:
            parents.pop()
        for match in widget.finditer(line):
            key = match.group(1)
            if match.group(2):
                remember(key + "*")
                continue
            remember(key)
            path = "/".join([p[1] for p in parents] + [key])
            paths[path] = key
            if "=>" in line[match.end():]:
                parents.append((indent, key))
    manifest = directory / "app.json"
    if manifest.exists():
        for editor in json.loads(manifest.read_text(encoding="utf-8")).get("editors", []):
            path = editor["path"]
            paths[path] = path.split("/")[-1]
    overrides = directory / "ids.json"
    if overrides.exists():
        for key, path in json.loads(overrides.read_text(encoding="utf-8")).items():
            paths[path] = key
            leaf = path.split("/")[-1]
            if leaf in lines:
                lines.setdefault(key, lines[leaf])
    return paths, lines


def generate(directory, dest):
    namespace = os.environ.get("APP_NAMESPACE", "notes")
    if not re.fullmatch(r"[a-zA-Z_]\w*", namespace):
        raise ValueError("invalid namespace")
    paths, _ = declarations(directory)
    manifest = directory / "app.json"
    editors = json.loads(manifest.read_text(encoding="utf-8")).get("editors", []) if manifest.exists() else [{"path": "root/text"}]
    if os.environ.get("APP_TARGET") in ("headless", "linux"):
        for editor in editors:
            path = editor["path"]
            paths[path + "/line0"] = path.split("/")[-1]
    output = [f"namespace {namespace}", "", "fn agent_id(id: ui.Id) -> str {"]
    for path, key in paths.items():
        parts = path.split("/")
        if not all(re.fullmatch(KEY, part) for part in [*parts, key]):
            raise ValueError(f"invalid agent key or path: {path}")
        expr = f'ui.key("{parts[0]}")' + "".join(f'.child("{p}")' for p in parts[1:])
        output.append(f'    if id.bits == {expr}.bits {{ return "{key}" }}')
    output.extend(['    ""', "}"])
    code = (directory / "app.blood").read_text(encoding="utf-8")
    if re.search(r"(?m)^\s*(?:pub )?fn dynamic_id\(", code):
        output.extend(["fn agent_resolve(s: State, id: ui.Id) -> str {", "    let key = agent_id(id)",
                       '    if key == "" { return dynamic_id(s, id) }', "    key", "}"])
    else:
        output.append("fn agent_resolve(_s: State, id: ui.Id) -> str { agent_id(id) }")
    (dest / "agent_ids.blood").write_text("\n".join(output) + "\n", encoding="utf-8")


if __name__ == "__main__":
    generate(*map(Path, sys.argv[1:]))
