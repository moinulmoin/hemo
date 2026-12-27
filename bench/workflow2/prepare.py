"""Stage one isolated Notes working tree from a clean checkout and warmed SDKs."""

import argparse
import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urljoin, urlsplit

BENCH = Path(__file__).resolve().parents[1]
SDK = BENCH.parent
HEMO = "c791316a56850bbd05e6fdeedd69cd1de52bd02f"
TASKS = json.loads(Path(__file__).with_name("tasks.json").read_text())


def replace(path, old, new):
    source = path.read_text()
    if source.count(old) != 1:
        raise ValueError(f"Unexpected fixture: {path}")
    path.write_text(source.replace(old, new))


def seed(project, app):
    if app == "hemo":
        file = project / "app.blood"
        replace(
            file,
            "            for i in 0..s.book.bodies.len() {",
            "            let index = 0u64\n            for i in 0..s.book.bodies.len() {",
        )
        replace(
            file, ".Select(i), p)", ".Select(index), p)\n                    index += 1"
        )
    elif app == "flutter":
        file = project / "lib/main.dart"
        replace(file, "current = i;", "current = index;")
        replace(
            file, "body.text = widget.notes[i];", "body.text = widget.notes[index];"
        )
    else:
        file = project / "web/notes.js"
        replace(
            file,
            "row.onclick = () => select(i);",
            "const index = fragment.childElementCount;\n    row.onclick = () => select(index);",
        )


def copy_sdk(source, dest):
    subprocess.run(
        ["cp", "-a", "--reflink=auto", Path(source).resolve(), dest], check=True
    )


def hemo_tools(sdk, home):
    installed = Path.home() / ".local/share/hemo"
    version = "blood-0.0.24"
    compiler = installed / version
    if not (compiler / "blood").is_file():
        compiler = (
            Path(shutil.which("blood") or Path.home() / ".blood/bin/blood")
            .resolve()
            .parent
        )
    destination = home / ".local/share/hemo" / version
    destination.parent.mkdir(parents=True)
    copy_sdk(compiler, destination)
    digest = next(
        line.split("=", 1)[1]
        for line in (sdk / "tools/downloads").read_text().splitlines()
        if line.startswith("wgpu_sha=")
    )
    wgpu = Path(os.environ.get("WGPU_PREFIX", installed / f"wgpu-{digest}"))
    if not (wgpu / "lib/libwgpu_native.so").is_file():
        wgpu = Path("/usr/local")
    (sdk / "wgpu/lib").mkdir(parents=True)
    shutil.copy2(wgpu / "lib/libwgpu_native.so", sdk / "wgpu/lib")
    shutil.copytree(wgpu / "include/webgpu", sdk / "wgpu/include/webgpu")


def prepare(app, task, root):
    project = root / "project"
    root.mkdir(parents=True)
    home = root / "home"
    home.mkdir()
    sdk = root / "sdk"
    env = {
        "HOME": str(home),
        "PATH": f"{root}:{sdk}/bin:{home}/.local/share/hemo/blood-0.0.24:/usr/local/bin:/usr/bin:/bin",
    }
    launch = root / "start"
    shutil.copyfile(Path(__file__).with_name("tool.py"), root / "tool")
    (root / "tool").chmod(0o755)
    if app == "hemo":
        sdk.mkdir()
        archive = subprocess.check_output(
            [
                "git",
                "archive",
                HEMO,
                "agent",
                "docs",
                "hosts",
                "kit",
                "patches",
                "pkg",
                "skills",
                "tools",
                "examples/notes",
                "LICENSE",
            ],
            cwd=SDK,
        )
        subprocess.run(["tar", "-xC", sdk], input=archive, check=True)
        hemo_tools(sdk, home)
        env["WGPU_PREFIX"] = str(sdk / "wgpu")
        (sdk / ".hemo").mkdir()
        for file in (SDK / ".hemo").glob("*.tar.gz"):
            shutil.copyfile(file, sdk / ".hemo" / file.name)
        subprocess.run(
            [sdk / "tools/cli", "new", project, "--template", "notes"],
            check=True,
            env={**os.environ, **env},
        )
        shutil.rmtree(sdk / "examples")
        (sdk / "docs/notes.md").unlink()
        for path in project.glob("*.blood"):
            path.unlink()
        shutil.copyfile(Path(__file__).with_name("app.blood"), project / "app.blood")
        manifest = project / "app.json"
        metadata = json.loads(manifest.read_text())
        del metadata["launchFiles"]
        manifest.write_text(json.dumps(metadata, indent=2) + "\n")
        ids = project / "ids.json"
        bindings = json.loads(ids.read_text())
        bindings["title"] = "root/detail/actions/title"
        ids.write_text(
            json.dumps(
                {k: bindings[k] for k in ("search", "save", "status", "title", "back")},
                indent=2,
            )
            + "\n"
        )
        (root / "hemo").symlink_to(sdk / "tools/cli")
        build = 'exe=$(hemo build --app .); cp -r "$(dirname "$exe")" "$RUN/bin"'
        command = '"$RUN/bin/Notes"'
        docs = "hemo docs"
    elif app == "flutter":
        copy_sdk(Path(shutil.which("flutter")).resolve().parents[1], sdk)
        shutil.rmtree(sdk / "examples", ignore_errors=True)
        cache = home / ".pub-cache"
        pub = Path(os.environ.get("PUB_CACHE", Path.home() / ".pub-cache"))
        cache.mkdir()
        for directory in ("hosted", "hosted-hashes"):
            copy_sdk(pub / directory, cache / directory)
        env["PUB_CACHE"] = str(cache)
        env["FLUTTER_SUPPRESS_ANALYTICS"] = "true"
        subprocess.run(
            [
                "flutter",
                "create",
                "--project-name",
                "notes",
                "--org",
                "org.notesbench",
                "--platforms",
                "linux",
                "--empty",
                "--no-pub",
                project,
            ],
            check=True,
            env={**os.environ, **env},
        )
        for name in ("lib/main.dart", "pubspec.yaml", "pubspec.lock"):
            shutil.copyfile(BENCH / "flutter" / name, project / name)
        file = project / "lib/main.dart"
        replace(
            file,
            "jsonDecode(await file.readAsString())",
            "jsonDecode(await file.readAsString())['bodies']",
        )
        replace(
            file, "jsonEncode(widget.notes)", "jsonEncode({'bodies': widget.notes})"
        )
        file = project / "linux/runner/my_application.cc"
        file.write_text(file.read_text().replace("1280, 720", "900, 600"))
        subprocess.run(
            ["flutter", "pub", "get", "--offline"],
            cwd=project,
            check=True,
            env={**os.environ, **env},
        )
        build = "flutter build linux --debug"
        command = "build/linux/x64/debug/bundle/notes"
        config = project / ".dart_tool/package_config.json"
        docs = ", ".join(
            urlsplit(urljoin(config.as_uri(), p["rootUri"])).path.rstrip("/") + "/lib"
            for p in json.loads(config.read_text())["packages"]
            if p["name"] in {"flutter", "material_ui"}
        )
    elif app == "tauri":
        sdk.mkdir()
        cargo = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))
        for directory in ("bin", "registry"):
            copy_sdk(cargo / directory, sdk / directory)
        copy_sdk(
            os.environ.get("RUSTUP_HOME", Path.home() / ".rustup"), home / ".rustup"
        )
        env.update(CARGO_HOME=str(sdk), RUSTUP_HOME=str(home / ".rustup"))
        shutil.copytree(
            BENCH / "tauri",
            project / "src-tauri",
            ignore=shutil.ignore_patterns("target", "gen"),
        )
        shutil.copytree(BENCH / "web", project / "web")
        build = "cd src-tauri; cargo build --locked --offline"
        command = '"$CARGO_TARGET_DIR/debug/notes"'
        docs = str(next(sdk.glob("registry/src/*/tauri-2.13.1/src")))
    else:
        (sdk / "bin").mkdir(parents=True)
        shutil.copy2(shutil.which("node"), sdk / "bin/node")
        shutil.copytree(
            BENCH / "electron",
            project,
            ignore=shutil.ignore_patterns("node_modules", "web", "dist"),
        )
        shutil.copytree(BENCH / "web", project / "web")
        pkg = project / "package.json"
        data = json.loads(pkg.read_text())
        data["scripts"]["build"] = data["scripts"]["build"].split(" && ")[-1]
        pkg.write_text(json.dumps(data, indent=2))
        subprocess.run(
            ["npm", "ci", "--no-audit", "--no-fund"], cwd=project, check=True
        )
        subprocess.run(["node", "-e", "require('electron')"], cwd=project, check=True)
        build = ":"
        command = "node_modules/.bin/electron ."
        docs = "node_modules/electron/electron.d.ts"
    if app in ("electron", "tauri"):
        file = project / "web/notes.js"
        replace(file, "JSON.parse(data);", "JSON.parse(data).bodies;")
        file.write_text(
            file.read_text().replace(
                "JSON.stringify(notes)", "JSON.stringify({ bodies: notes })"
            )
        )
    if task == "selection":
        seed(project, app)
    env.update(
        {
            "RUN": str(root),
            "CARGO_TARGET_DIR": str(root / "target"),
            "CARGO_PROFILE_DEV_DEBUG": "0",
            "APP_FILES_DIR": str(root / "profile"),
            "NOTES_PORTABLE_DIR": str(root / "profile"),
        }
    )
    (root / "profile").mkdir()
    (root / "env").write_text(
        "".join(f"export {k}={shlex.quote(v)}\n" for k, v in env.items())
        + 'if [[ -f "$RUN/display" && -z "${GRADE:-}" ]]; then source "$RUN/display"; fi\n'
        + 'cd "$RUN/project"\n'
    )
    launch.write_text(f"""#!/bin/bash
set -eu
source "$(dirname "$0")/env"
if [[ $1 == build ]]; then
  rm -rf "$RUN/bin"
  {build}
elif [[ $1 == run ]]; then
  exec {command}
else
  exit 2
fi
""")
    launch.chmod(0o755)
    shutil.rmtree(home / ".capy", ignore_errors=True)
    (root / "prompt").write_text(
        f"""Work only in the clean Notes project at {project}. Use only shell calls, each exactly {root}/tool CATEGORY 'COMMAND' (category: read/search/edit/build/test/run/docs/other). It sources the environment and starts in the project. Use shell commands for reading and patching too. Redirect background app output to a file. Use the shell, project files, installed SDK and official docs only. Official API reference: {docs}. Do not inspect other projects, benchmark files, or parent directories. Do not change the launch helpers. Use $RUN/start build synchronously and $RUN/start run for Linux. A disposable X display and profile are provided; xdotool, ImageMagick, xclip and tesseract are available. Do not use other displays or profiles. No git or external publishing. No delegation. Budget: 12 minutes, 40 model turns, 1200000 total tokens including context. Report changes and actual checks succinctly. Task: {TASKS[task]}\n"""
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("app", choices=["hemo", "flutter", "tauri", "electron"])
    parser.add_argument("task", choices=TASKS)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    prepare(args.app, args.task, args.root.resolve())
