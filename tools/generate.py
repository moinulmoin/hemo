import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


def require(ok, message):
    if not ok:
        raise ValueError(message)


def app_sources(src):
    return [src / "app.blood", *(p for p in sorted(src.glob("*.blood"))
            if p.name not in ("app.blood", "test.blood") and p.is_file())]


def descriptor(src):
    file = src / "app.json"
    d = json.loads(file.read_text())
    ident = r"[a-z][a-z0-9_]*"
    require(re.fullmatch(ident, d["namespace"]) and d["namespace"] not in ("pkg", "std", "ui"), "invalid namespace")
    require(re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]{0,62}", d["name"]) and not d["name"].endswith(" "), "invalid display name")
    require(re.fullmatch(r"[a-z][a-z0-9]*(\.[a-z][a-z0-9]*)+", d["id"]), "expected reverse DNS id")
    require(re.fullmatch(r"[a-z0-9_.-]{0,96}", d.get("launchFiles", "")), "invalid launchFiles prefix")
    if "underTitlebar" in d:
        require(type(d["underTitlebar"]) is bool, "invalid underTitlebar flag")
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
        with icon.open("rb") as image:
            require(image.read(8) == b"\x89PNG\r\n\x1a\n", "expected PNG icon")
    return d


def bindings(d, source, sync_measured=False):
    fields = d.get("editors", [])
    session = f's.{d["session"]} = session' if "session" in d else ""
    focus = f's.{d["focus"]}' if "focus" in d else "false"
    setter = f"{focus} = focus" if "focus" in d else ""
    status = f's.{d["status"]}.clone()' if "status" in d else '""'
    text = f'editor_text(s.{fields[0]["field"]})' if fields else '""'
    yield f'namespace {d["namespace"]}'
    yield f'fn launch_prefix() -> str {{ "{d.get("launchFiles", "")}" }}'
    yield f'fn window_title() -> str {{ "{d["name"]}" }}'
    yield f'fn under_titlebar() -> bool {{ {"true" if d.get("underTitlebar", False) else "false"} }}'
    hooks = set(re.findall(r"^\s*(?:pub\s+)?fn\s+(restore|started)\s*\(", source, re.M))
    restore = "restore(mut s, draft)" if "restore" in hooks else "s = draft.clone()"
    started = "started(mut s, mut out)" if "started" in hooks else ""
    yield f'fn app_restore(mut s: State, draft: State) {{ {restore} }}'
    yield f'fn app_started(mut s: State, mut out: Vec<Request>) {{ {started} }}'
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
    msg = 'Field(index, change.clone())' if len(fields) > 1 else 'Edit(change.clone())'
    yield f'fn editor_message(index: u64, change: Edit) -> Msg {{ .Host(.{msg}) }}'
    if not sync_measured:
        yield 'fn sync_measured(mut _s: State, _decl: ui.engine.Decl, _laid: ui.engine.Laid) -> bool { false }'


def assemble(src, dest, target, mode):
    d = descriptor(src)
    ns = d["namespace"]
    app = dest / ns
    slug = Path("tools/name").read_text().strip()
    runtime = Path("pkg") / slug
    require(not src.is_relative_to(app), "source inside output")
    if app.exists() and (mode == "release" or not (app / ".generated").exists()):
        shutil.rmtree(app)
    app.mkdir(exist_ok=True)
    workspace = dest / "workspace.blood"
    extra = '"oneg_host", ' if "APP_HOT_HOST" in os.environ else ""
    members = f'Workspace {{ members: ["{ns}", {extra}"pkg/**"] }}\n'
    if not workspace.exists() or workspace.read_text() != members:
        workspace.write_text(members)
    env = dict(APP_DIR=str(src), APP_DEST=str(app), APP_NAMESPACE=ns, APP_NAME=d["name"],
               APP_TITLE=d["name"], APP_ID=d["id"], APP_TARGET=target, APP_MODE=mode,
               APP_ICON=str((src / d["icon"]).resolve()) if d.get("icon") else "")
    os.environ.update(env)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        stage = Path(tmp)
        generate(src, stage, target, mode, d, runtime)
        if "APP_HOT_HOST" in os.environ:
            reload_package(stage, ns, target)
        manifest = app / ".generated"
        names = sorted(p.name for p in stage.iterdir())
        if manifest.exists():
            for old in set(manifest.read_text().splitlines()) - set(names):
                if Path(old).name == old:
                    (app / old).unlink(missing_ok=True)
        for file in stage.iterdir():
            out = app / file.name
            if not out.is_file() or out.read_bytes() != file.read_bytes():
                file.replace(out)
        manifest.write_text("\n".join(names))
    sources = {str(app / p.name): str(p) for p in app_sources(src)}
    if target == "headless" and mode != "dev" and (src / "test.blood").exists():
        sources[str(app / "main.blood")] = str(src / "test.blood")
    (dest / "sources.json").write_text(json.dumps(sources))
    return env


def reload_package(app, ns, target):
    from preview import instrument

    host = Path(os.environ["APP_HOT_HOST"])
    require(ns != host.name, "reserved reload namespace")
    host.mkdir(exist_ok=True)
    templates = Path("hosts/desktop/reload")
    runtime = app / "runtime.blood"
    runtime.write_text(runtime.read_text().replace("struct Env {", "struct Env {\n    oneg_preview: OnegPreview = OnegPreview {}"))
    source = app / "app.blood"
    source.write_text(instrument(source.read_text()))
    manifest = (app / "package.blood").read_text().replace('symbols: [', 'symbols: ["reload_*", "oneg_run", "oneg_probe", ')
    (app / "package.blood").write_text(manifest)
    native = manifest.replace(f'"{ns}"', '"oneg_host"').replace(f'"{ns}.main"', '"oneg_host.main"')
    native = native.replace('c_sources: [', 'c_sources: ["loader.c", ')
    (host / "package.blood").write_text(native)
    shutil.copy2(templates / "host.blood", host / "main.blood")
    shutil.copy2(templates / "loader.c", host)
    for file in app.iterdir():
        if file.suffix in (".c", ".h", ".m"):
            shutil.copy2(file, host)
    services = "Wire, LinuxEditor" if target == "linux" else "Apple, MacReload"
    for name in ("entry", target):
        code = (templates / (name + ".blood")).read_text()
        (app / (name + "_reload.blood")).write_text(code.replace("namespace notes", "namespace " + ns)
                                                   .replace("PLATFORM_SERVICES", services))


def generate(src, app, target, mode, d, runtime):
    ns = d["namespace"]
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
            if target == "headless" and sys.platform == "darwin":
                copy(runtime, "apple_device.m")
                copy("hosts/macos/headless")
    template = re.search(r"^namespace (\w+)", (runtime / "runtime.blood").read_text(), re.M)[1]
    for file in app.glob("*.blood"):
        if file.name == "main.blood" and target == "headless" and mode != "dev" and (src / "test.blood").exists():
            continue
        code = re.sub(r"^namespace \w+", "namespace " + ns, file.read_text(), flags=re.M)
        code = re.sub(rf'\b{template}\.(draw|on|main)\b', ns + r'.\1', code)
        if file.name == "package.blood":
            code = code.replace(f'name: "{template}"', f'name: "{ns}"')
            code = code.replace('"device_close"', '"device_close", "device_scan", "device_next", "device_end"')
        file.write_text(code)
    reserved = {"bindings.blood", "agent_ids.blood", "meta.blood", "entry_reload.blood",
                "linux_reload.blood", "macos_reload.blood", "main.blood", "package.blood"}
    reserved.update(p.name.casefold() for p in app.glob("*.blood"))
    for source in app_sources(src):
        require(source.name.casefold() not in reserved, f"{source.name} conflicts with another source or the host")
        require(not source.name.startswith(("-", ".")) and "\n" not in source.name, f"invalid source name: {source.name}")
        reserved.add(source.name.casefold())
        shutil.copy2(source, app)
    sync_measured = any(re.search(r"^\s*(?:pub\s+)?fn\s+sync_measured\s*\(", p.read_text(), re.M) for p in app_sources(src))
    generated = bindings(d, (app / "app.blood").read_text(), sync_measured)
    (app / "bindings.blood").write_text("\n".join(generated) + "\n")
    if mode == "dev":
        subprocess.run([sys.executable, "agent/generate.py", src, app], check=True)


if __name__ == "__main__":
    try:
        env = assemble(Path(sys.argv[1]).resolve(), Path(sys.argv[2]), *sys.argv[3:])
        import shlex
        for key, value in env.items():
            print(f"export {key}={shlex.quote(value)}")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        sys.exit(f"InvalidApp: {sys.argv[1]}: {exc}")
