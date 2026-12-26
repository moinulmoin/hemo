import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def descriptor(src):
    file = src / "app.json"
    if not file.exists() and src == Path("examples/notes").resolve():
        return dict(namespace="notes", name="Notes", id="app.notes", session="session",
                    status="status", focus="focus", editors=[dict(field="entry", path="root/text")])
    d = json.loads(file.read_text())
    ident = r"[a-z][a-z0-9_]*"
    require(re.fullmatch(ident, d["namespace"]) and d["namespace"] not in ("pkg", "std", "ui"), "invalid namespace")
    require(re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]{0,62}", d["name"]), "invalid display name")
    require(re.fullmatch(r"[a-z][a-z0-9]*(\.[a-z][a-z0-9]*)+", d["id"]), "expected reverse DNS id")
    for key in ("session", "status", "focus"):
        if key in d:
            require(re.fullmatch(ident, d[key]), f"invalid {key} field")
    seen = set()
    for e in d.get("editors", []):
        require(re.fullmatch(ident, e["field"]), "invalid editor field")
        require(re.fullmatch(r"[\w-]+(/[\w-]+)*", e["path"], re.ASCII), "invalid editor path")
        leaf = e["path"].split("/")[-1]
        require(leaf not in seen, "editor leaf keys must be unique")
        seen.add(leaf)
    if d.get("icon"):
        icon = (src / d["icon"]).resolve()
        require(src in icon.parents and icon.is_file(), "expected local icon file")
    return d


def bindings(d, runtime):
    fields = d.get("editors", [])
    session = f's.{d["session"]} = session' if "session" in d else ""
    focus = f's.{d["focus"]}' if "focus" in d else "false"
    setter = f"{focus} = focus" if "focus" in d else ""
    status = f's.{d["status"]}.clone()' if "status" in d else '""'
    text = f'editor_text(s.{fields[0]["field"]})' if fields else '""'
    yield f'namespace {d["namespace"]}'
    yield f'fn bind_session(mut s: State, session: u64) {{ {session} }}'
    yield f'fn app_focus(s: State) -> bool {{ {focus} }}'
    yield f'fn set_app_focus(mut s: State, focus: bool) {{ {setter} }}'
    yield f'fn app_status(s: State) -> str {{ {status} }}'
    yield f'fn app_text(s: State) -> str {{ {text} }}'
    yield f'fn editor_count() -> u64 {{ {len(fields)} }}'
    yield 'fn field_id(index: u64) -> ui.Id {'
    for i, e in enumerate(fields):
        root, *parts = e["path"].split("/")
        path = f'ui.key("{root}")' + "".join(f'.child("{p}")' for p in parts)
        yield f'    if index == {i} {{ return {path} }}'
    yield '    ui.key("missing-editor")\n}'
    yield 'fn editor_id() -> ui.Id { field_id(0) }'
    yield 'fn field_index(key: str) -> u64 {'
    for i, e in enumerate(fields):
        yield f'    if key == "{e["path"].split("/")[-1]}" {{ return {i} }}'
    yield '    editor_count()\n}'
    yield 'fn field_editor(s: State, index: u64) -> Editor {'
    for i, e in enumerate(fields):
        yield f'    if index == {i} {{ return s.{e["field"]}.clone() }}'
    yield '    editor("", 0, 0)\n}'
    yield 'fn set_field_editor(mut s: State, index: u64, value: Editor) {'
    for i, e in enumerate(fields):
        yield f'    if index == {i} {{ s.{e["field"]} = value.clone(); return }}'
    yield '}'
    msg = 'Field(index, move change)' if len(fields) > 1 else 'Edit(move change)'
    yield f'fn editor_message(index: u64, change: Edit) -> Msg {{ .Host(.{msg}) }}'


def assemble(src, dest, target, mode):
    d = descriptor(src)
    ns = d["namespace"]
    app = dest / ns
    slug = Path("tools/name").read_text().strip()
    runtime = Path("pkg") / slug
    require(not src.is_relative_to(app), "source inside output")
    if app.exists():
        shutil.rmtree(app)
    app.mkdir()
    (dest / "workspace.blood").write_text(f'Workspace {{ members: ["{ns}", "pkg/**"] }}\n')
    env = dict(APP_DIR=str(src), APP_DEST=str(app), APP_NAMESPACE=ns, APP_NAME=d["name"],
               APP_TITLE=d["name"], APP_ID=d["id"], APP_TARGET=target, APP_MODE=mode,
               APP_ICON=str((src / d["icon"]).resolve()) if d.get("icon") else "")
    os.environ.update(env)

    def copy(folder, pattern="*.blood"):
        for file in Path(folder).glob(pattern):
            if file.is_file():
                shutil.copy2(file, app)

    copy(runtime)
    copy(runtime, "*.h")
    copy(runtime, "win_device.c" if target == "windows" else "storage.c")
    copy("kit")
    host = Path("hosts") / target
    if target in ("ios", "macos"):
        copy(runtime, "apple_device.m")
        copy("hosts/ios", "editor.blood")
        copy(host)
    elif target == "android":
        copy(runtime, "Device.java")
        copy(host, "*")
    else:
        copy("hosts/desktop")
        if target == "windows":
            copy(host, "*")
        else:
            copy("hosts/linux")
            if mode == "dev":
                copy("agent/dev", "*")
                if target == "headless":
                    copy(host, "main.blood")
            elif target == "headless":
                if (src / "test.blood").exists():
                    shutil.copy2(src / "test.blood", app / "main.blood")
                elif src == Path("examples/notes").resolve():
                    copy("tests", "main.blood")
                else:
                    copy("tools", "smoke.blood")
                    (app / "smoke.blood").replace(app / "main.blood")
    if mode == "dev" and (host / "agent-bridge").exists():
        copy("agent/dev", "bridge.blood")
    for file in app.glob("*.blood"):
        if file.name == "main.blood" and target == "headless" and mode == "release" and (src / "test.blood").exists():
            continue
        code = file.read_text().replace("namespace notes", "namespace " + ns)
        code = re.sub(r'\bnotes\.(draw|on|main)\b', ns + r'.\1', code)
        if file.name == "package.blood":
            code = code.replace('name: "notes"', f'name: "{ns}"')
        if file.name == "runner.blood":
            code = code.replace('"Notes"', json.dumps(d["name"]))
        if file.name == "runtime.blood":
            code = re.sub(r"^fn editor_id\(\).*\n", "", code, flags=re.M)
            code = code.replace("s.session = launch.session", "bind_session(mut s, launch.session)")
            if "Field(u64," not in code:
                code = code.replace("    Edit(Edit)", "    Edit(Edit)\n    Field(u64, Edit)")
        if file.name == "bridge.blood":
            code = code.replace("editor_text(r.state.entry)", "app_text(r.state)").replace("r.state.status.clone()", "app_status(r.state)")
        if file.name == "editor.blood" and "r.state.entry.split" in code:
            code = code.replace("r.state.entry", "entry")
            code = code.replace("let .Some(i) = entry.split", "let entry = field_editor(r.state, 0)\n    let .Some(i) = entry.split")
            code = code.replace("entry.split = .None", "entry.split = .None\n    set_field_editor(mut r.state, 0, entry)")
        file.write_text(code)
    (app / "bindings.blood").write_text("\n".join(bindings(d, runtime)) + "\n")
    shutil.copy2(src / "app.blood", app)
    (dest / "sources.json").write_text(json.dumps({str(app / "app.blood"): str(src / "app.blood")}))
    if mode == "dev" and Path("agent/generate.py").exists():
        subprocess.run([sys.executable, "agent/generate.py", src, app], check=True)
    return env


if __name__ == "__main__":
    try:
        env = assemble(Path(sys.argv[1]).resolve(), Path(sys.argv[2]), *sys.argv[3:])
        import shlex
        for key, value in env.items():
            print(f"export {key}={shlex.quote(value)}")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        sys.exit(f"InvalidApp: {sys.argv[1]}: {exc}")
