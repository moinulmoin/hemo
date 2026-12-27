"""Install or run the shared Blood CLI on Windows."""
import os
from pathlib import Path
import subprocess
import sys

from native import CACHE, ROOT, SDK, SLUG, install_compiler, search_path, toolchain


def main():
    if sys.platform != "win32":
        sys.exit("On Linux and macOS use bash install")
    caller = Path.cwd()
    os.chdir(ROOT)
    install = len(sys.argv) == 1
    if install:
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
        folder = Path.home() / ".local/bin"
        folder.mkdir(parents=True, exist_ok=True)
        launcher = folder / (SLUG + ".cmd")
        launcher.write_text(f'@"{sys.executable}" -X utf8 "{Path(__file__).resolve()}" --run %*\n')
        print(f"Installed {launcher}. Keep this checkout and add {folder} to PATH.")
        return 0
    return subprocess.call([command, *sys.argv[2:]])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
