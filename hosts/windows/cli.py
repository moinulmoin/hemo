"""Install or run the shared Blood CLI on Windows."""
import os
from pathlib import Path
import subprocess
import sys

from native import CACHE, ROOT, SDK, SLUG, install_compiler, search_path, toolchain


def launcher_script():
    python = sys.executable.replace("%", "%%")
    script = str(Path(__file__).resolve()).replace("%", "%%")
    return (
        "@echo off\n"
        "setlocal DisableDelayedExpansion\n"
        'for /f "tokens=2 delims=:" %%p in (\'chcp\') do set "oneg_cp=%%p"\n'
        "chcp 65001 >nul\n"
        f'"{python}" -X utf8 "{script}" --run %*\n'
        'set "oneg_exit=%errorlevel%"\n'
        "if defined oneg_cp chcp %oneg_cp% >nul\n"
        "exit /b %oneg_exit%\n"
    ).replace("\n", "\r\n").encode("utf-8")


def main():
    if sys.platform != "win32":
        sys.exit("On Linux and macOS use bash install")
    caller = Path.cwd()
    os.chdir(ROOT)
    install = len(sys.argv) == 1
    if install:
        if str(ROOT).encode("mbcs", "replace").decode("mbcs") != str(ROOT):
            sys.exit("Windows tar.exe cannot read this checkout path in the system code page. "
                     "Move the checkout to an ASCII path such as C:\\oneg and run the installer again.")
        launcher = Path.home() / ".local/bin" / (SLUG + ".cmd")
        script = launcher_script()
        if launcher.is_symlink() or (launcher.exists() and (not launcher.is_file() or launcher.read_bytes() != script)):
            print(f"Refusing to replace {launcher}; move it aside and run the installer again", file=sys.stderr)
            return 2
        toolchain()
        install_compiler()
    elif sys.argv[1] != "--run":
        sys.exit("Run python hosts/windows/cli.py without arguments to install")
    else:
        if not (SDK / "bin/blood.exe").is_file():
            sys.exit("Run python -X utf8 hosts/windows/cli.py again to install Blood")
        search_path()
    os.environ.update(APP_ROOT=str(ROOT), APP_CALLER=str(caller), APP_SYSTEM="Windows",
                      APP_PYTHON=sys.executable, PYTHONUTF8="1")
    command = CACHE / "command.exe"
    sources = ROOT / "tools/command"
    if install or not command.exists() or any(p.stat().st_mtime > command.stat().st_mtime for p in sources.glob("*.blood")):
        if not install:
            toolchain()
        temp = CACHE / f"command-{os.getpid()}.exe"
        subprocess.run([SDK / "bin/blood.exe", "build", "command.main", "-o", temp], cwd=sources, check=True, stdout=sys.stderr)
        temp.replace(command)
    if install:
        launcher.parent.mkdir(parents=True, exist_ok=True)
        if not launcher.exists():
            with launcher.open("xb") as out:
                out.write(script)
        old = launcher.with_name("hemo.cmd")
        if old.exists():
            try:
                text = old.read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = ""
            if str(ROOT).lower() in text.lower():
                print(f"Kept existing {old}; it calls this checkout's CLI and keeps working. Remove it if you no longer want the old name.")
            else:
                print(f"Left existing {old} in place. Remove it if you no longer want the old name.")
        print(f"Installed {launcher}. Keep this checkout and add {launcher.parent} to PATH.")
        return 0
    return subprocess.call([command, *sys.argv[2:]])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
