import json
import os
from pathlib import Path
import re
import sys

KEY = r"[A-Za-z0-9_.-]+"


def app_files(directory):
    return [p for p in sorted(directory.glob("*.blood")) if p.name != "test.blood" and p.is_file()]


def scan(path, paths, lines):
    parents = []
    function = None
    code = path.read_text(encoding="utf-8")
    filename = path.name
    views = {"v", *re.findall(r"\bmut\s+(\w+)\s*:\s*ui\.View\b", code)}
    view = "(?:" + "|".join(sorted(views)) + ")"
    widget = re.compile(rf'(?:\b{view}\.\w+\(|\b(?:kit_\w+|show_editor)\([^()]*?mut\s+{view},)\s*"({KEY})(\$\{{[^}}]+\}})?"')

    def remember(key):
        found = (filename, number, function)
        if lines.setdefault(key, found) != found:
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
        found_widget = False
        for match in widget.finditer(line):
            found_widget = True
            key = match.group(1)
            if match.group(2):
                remember(key + "*")
                continue
            remember(key)
            paths["/".join([p[1] for p in parents] + [key])] = key
            if "=>" in line[match.end():]:
                parents.append((indent, key))
        if not found_widget:
            wrapper = re.search(rf'\b(?!kit_\w+)\w+\(\s*mut\s+{view},\s*"({KEY})"[^;]*=>', line)
            if wrapper:
                key = wrapper.group(1)
                remember(key)
                paths["/".join([p[1] for p in parents] + [key])] = key
                parents.append((indent, key))


def declarations(directory):
    paths, lines = {}, {}
    for path in app_files(directory):
        scan(path, paths, lines)
    declared = dict(paths)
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
    if manifest.exists() or overrides.exists():
        parents = {}
        for full in paths.keys() - declared.keys():
            parts = full.split("/")
            for index in range(1, len(parts) - 1):
                suffix = "/".join(parts[index:])
                if suffix in declared:
                    parents.setdefault(suffix.rsplit("/", 1)[0], set()).add(full.rsplit("/", 1)[0])
        for path, key in declared.items():
            prefix, _, leaf = path.rpartition("/")
            roots = parents.get(prefix, set())
            if len(roots) == 1:
                paths.setdefault(next(iter(roots)) + "/" + leaf, key)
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
    if any(re.search(r"(?m)^\s*(?:pub )?fn dynamic_id\(", p.read_text(encoding="utf-8")) for p in app_files(directory)):
        output.extend(["fn agent_resolve(s: State, id: ui.Id) -> str {", "    let key = agent_id(id)",
                       '    if key == "" { return dynamic_id(s, id) }', "    key", "}"])
    else:
        output.append("fn agent_resolve(_s: State, id: ui.Id) -> str { agent_id(id) }")
    (dest / "agent_ids.blood").write_text("\n".join(output) + "\n", encoding="utf-8")


if __name__ == "__main__":
    generate(*map(Path, sys.argv[1:]))
