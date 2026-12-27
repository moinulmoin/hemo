"""Install or run the shared Blood CLI on Windows."""
import json
import os
from pathlib import Path
import subprocess
import sys

from native import CACHE, ROOT, SDK, compiler, toolchain


def main():
    caller = Path.cwd()
    os.chdir(ROOT)
    install = len(sys.argv) == 1
    if install:
        toolchain()
        compiler()
    elif sys.argv[1] != "--run":
        sys.exit("Run python hosts/windows/cli.py without arguments to install")
    else:
        programs = Path(os.environ["ProgramFiles"])
        nsis = Path(os.environ["ProgramFiles(x86)"]) / "NSIS"
        os.environ["PATH"] = os.pathsep.join([str(SDK / "bin"), str(programs / "LLVM/bin"), str(nsis), os.environ["PATH"]])
    os.environ.update(APP_ROOT=str(ROOT), APP_CALLER=str(caller), APP_SYSTEM="Windows",
                      APP_PYTHON=sys.executable, PYTHONUTF8="1")
    command = CACHE / "command.exe"
    sources = ROOT / "tools/command"
    if install or not command.exists() or any(p.stat().st_mtime > command.stat().st_mtime for p in sources.glob("*.blood")):
        if not install:
            toolchain()
        temp = CACHE / f"command-{os.getpid()}.exe"
        subprocess.run(["blood.exe", "build", "command.main", "-o", temp], cwd=sources, check=True, stdout=sys.stderr)
        temp.replace(command)
    if install:
        folder = Path.home() / ".local/bin"
        folder.mkdir(parents=True, exist_ok=True)
        launcher = folder / (CACHE.name[1:] + ".cmd")
        launcher.write_text(f'@"{sys.executable}" -X utf8 "{Path(__file__).resolve()}" --run %*\n')
        print(f"Installed {launcher}. Keep this checkout and add {folder} to PATH.")
        return 0
    result = subprocess.run([command, *sys.argv[2:]], stdout=subprocess.PIPE)
    if result.returncode == 125:
        return subprocess.call(json.loads(result.stdout))
    sys.stdout.buffer.write(result.stdout)
    return result.returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
