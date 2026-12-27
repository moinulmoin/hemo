"""Stage one isolated Notes working tree from a clean checkout and warmed SDKs."""

import argparse
import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1]
SDK = BENCH.parent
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


def prepare(app, task, root):
    project = root / "project"
    root.mkdir(parents=True)
    launch = root / "start"
    shutil.copyfile(Path(__file__).with_name("tool.py"), root / "tool")
    (root / "tool").chmod(0o755)
    if app == "hemo":
        subprocess.run(
            [SDK / "tools/cli", "new", project, "--template", "notes"], check=True
        )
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
        (root / "hemo").symlink_to(SDK / "tools/cli")
        build = 'exe=$(hemo build --app .); cp -r "$(dirname "$exe")" "$RUN/bin"'
        command = '"$RUN/bin/Notes"'
        docs = "hemo docs"
    elif app == "flutter":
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
        )
        for name in ("lib/main.dart", "pubspec.yaml", "pubspec.lock"):
            shutil.copyfile(BENCH / "flutter" / name, project / name)
        file = project / "linux/runner/my_application.cc"
        file.write_text(file.read_text().replace("1280, 720", "900, 600"))
        subprocess.run(["flutter", "pub", "get", "--offline"], cwd=project, check=True)
        build = "flutter build linux --debug"
        command = "build/linux/x64/debug/bundle/notes"
        docs = str(
            Path(shutil.which("flutter")).resolve().parents[1] / "packages/flutter/lib"
        )
    elif app == "tauri":
        shutil.copytree(
            BENCH / "tauri",
            project / "src-tauri",
            ignore=shutil.ignore_patterns("target", "gen"),
        )
        shutil.copytree(BENCH / "web", project / "web")
        build = "cd src-tauri; cargo build --locked --offline"
        command = '"$CARGO_TARGET_DIR/debug/notes"'
        docs = str(
            next(
                Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo")).glob(
                    "registry/src/*/tauri-2.13.1/src"
                )
            )
        )
    else:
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
    if task == "selection":
        seed(project, app)
    env = {
        "RUN": str(root),
        "PATH": f"{root}:{os.environ['PATH']}",
        "CARGO_TARGET_DIR": str(root / "target"),
        "CARGO_PROFILE_DEV_DEBUG": "0",
        "APP_FILES_DIR": str(root / "profile"),
        "NOTES_PORTABLE_DIR": str(root / "profile"),
    }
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
  exec "$RUN/tool" --build
elif [[ $1 == _build ]]; then
  rm -rf "$RUN/bin"
  {build}
elif [[ $1 == run ]]; then
  exec {command}
else
  exit 2
fi
""")
    launch.chmod(0o755)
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
