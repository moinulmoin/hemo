"""Build fresh desktop Notes releases on disposable hosted runners."""

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

from builds import ROOT, build, command, path
from PIL import Image

BENCH = ROOT / "bench"
DIST = BENCH / "dist"


def tool(name):
    found = shutil.which(name)
    if not found:
        raise FileNotFoundError(name)
    return found


def prepare(app, system):
    windows = system == "windows"
    spec = json.loads((BENCH / "linux.json").read_text())["apps"][app]
    if app == "blood":
        output = path("{out}/macos/release/notes/Notes.app")
        spec["build"] = ["bash", "tools/build", "macos", "release"]
        spec["clean"] = [
            sys.executable,
            "-c",
            spec["clean"][2].replace("linux/", system + "/"),
        ]
        exe = output / "Contents/MacOS/Notes"
        if windows:
            output = exe = path("{out}/windows/release/notes/Notes.exe")
            spec["build"] = [
                sys.executable,
                "-X",
                "utf8",
                "hosts/windows/native.py",
                "release",
            ]
    elif app == "tauri":
        if windows:
            icon = BENCH / "tauri/icons/icon.png"
            Image.open(icon).save(icon.with_suffix(".ico"))
        output = exe = (
            BENCH / "tauri/target/release" / ("notes.exe" if windows else "notes")
        )
        command(["cargo", "fetch", "--locked"], BENCH / "tauri")
    elif app == "electron":
        npm = tool("npm")
        command([npm, "ci", "--no-audit", "--no-fund"], BENCH / "electron")
        spec["build"][0] = npm
        output = (
            BENCH
            / "electron/dist"
            / ("Notes-win32-x64" if windows else "Notes-darwin-arm64/Notes.app")
        )
        exe = output / ("Notes.exe" if windows else "Contents/MacOS/Notes")
    elif app == "flutter":
        command([sys.executable, "prepare.py"], BENCH / "flutter")
        spec["clean"][0] = tool("flutter")
        spec["build"] = [tool("flutter"), "build", system, "--release"]
        output = (
            BENCH
            / "flutter/generated/build"
            / (
                "windows/x64/runner/Release"
                if windows
                else "macos/Build/Products/Release/notes.app"
            )
        )
        exe = output / ("notes.exe" if windows else "Contents/MacOS/notes")
    else:
        raise ValueError(app)
    return spec, output, exe


def package(output, app, emit):
    files = [output] if output.is_file() else sorted(output.rglob("*"))
    size = sum(p.stat().st_size for p in files if not p.is_symlink() and p.is_file())
    archive = DIST / f"{app}.zip"
    if sys.platform == "darwin":
        command(["ditto", "-c", "-k", "--keepParent", str(output), str(archive)], BENCH)
    else:
        with zipfile.ZipFile(
            archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as out:
            for file in files:
                if file.is_file():
                    out.write(
                        file,
                        file.relative_to(output.parent if output.is_file() else output),
                    )
    emit("installed_bytes", size, method="logical_payload")
    emit("download_bytes", archive.stat().st_size, method="zip")
    if sys.platform == "darwin":
        archive.unlink()


def smoke(exe):
    import ctypes
    from ctypes import wintypes

    user = ctypes.windll.user32
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        env = dict(
            os.environ,
            APP_FILES_DIR=tmp,
            NOTES_PORTABLE_DIR=tmp,
            WEBVIEW2_USER_DATA_FOLDER=tmp,
        )
        proc = subprocess.Popen([str(exe)], cwd=tmp, env=env)
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def visit(hwnd, _):
            pid = wintypes.DWORD()
            user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            rect = wintypes.RECT()
            if (
                pid.value == proc.pid
                and user.IsWindowVisible(hwnd)
                and user.GetClientRect(hwnd, ctypes.byref(rect))
                and rect.right >= 500
                and rect.bottom >= 300
            ):
                found.append(True)
            return True

        try:
            for _ in range(120):
                if proc.poll() is not None:
                    raise ValueError(f"Release exited with {proc.returncode}")
                user.EnumWindows(visit, 0)
                if found:
                    time.sleep(2)
                    if proc.poll() is None:
                        return
                time.sleep(0.25)
            raise ValueError("No visible release window")
        finally:
            if proc.poll() is None:
                subprocess.run(
                    ["taskkill", "/T", "/F", "/PID", str(proc.pid)], check=False
                )
                proc.wait(timeout=10)


def main():
    system = {"Darwin": "macos", "Windows": "windows"}[platform.system()]
    DIST.mkdir(exist_ok=True)
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    with (DIST / f"{system}.jsonl").open("w", encoding="utf8") as raw:

        def emit(metric, value=None, **more):
            print(
                json.dumps(
                    dict(
                        machine=f"hosted-{system}",
                        platform=system,
                        revision=revision,
                        app=app,
                        metric=metric,
                        value=value,
                        publishable=False,
                        **more,
                    )
                ),
                file=raw,
                flush=True,
            )

        apps = {}
        failed = []
        for app in [
            "blood",
            "electron",
            "flutter",
            "tauri",
        ]:
            try:
                spec, output, exe = prepare(app, system)
                build(spec, emit)
                if not exe.is_file():
                    raise FileNotFoundError(exe)
                package(output, app, emit)
                if system == "windows":
                    smoke(exe)
                    emit("visible_window", 1)
                apps[app] = str(exe)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                print(f"{app}: {exc}", file=sys.stderr)
                emit(
                    "release",
                    error={
                        "code": type(exc).__name__,
                        "message": "Build or packaging failed",
                    },
                )
                failed.append(app)
        if system == "macos" and apps:
            from mac_vm import measure

            measure(apps, raw, revision)
        if system == "windows" and not failed and os.getenv("GITHUB_ACTIONS") == "true":
            from windows_vm import control

            control(DIST, revision)
        if failed:
            raise SystemExit(f"Release failures: {failed}")


if __name__ == "__main__":
    main()
