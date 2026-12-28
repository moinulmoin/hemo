"""Build a Windows x64 app on a Windows machine with Visual Studio and LLVM."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from generate import assemble

BLOOD_SHA = "4ccd1918b849cb54553112a2b00e8241a4e9b2b5f195dd6adef20937a86e1ab2"
SLUG = (ROOT / "tools/name").read_text().strip()
CACHE = ROOT / ("." + SLUG)
SDK = CACHE / "blood-0.0.24-windows"


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def fetch(path, url, digest):
    if not path.exists():
        tmp = path.with_suffix(".part")
        run("curl.exe", "--retry", "3", "-fsSL", url, "-o", tmp)
        tmp.replace(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise SystemExit(f"Checksum mismatch: {path}")


def search_path():
    llvm = Path(os.environ["ProgramFiles"]) / "LLVM/bin"
    nsis = Path(os.environ["ProgramFiles(x86)"]) / "NSIS"
    os.environ["PATH"] = os.pathsep.join([str(SDK / "bin"), str(llvm), str(nsis), os.environ["PATH"]])


def visual_studio():
    fix = "Install Visual Studio 2022 Build Tools with Desktop development with C++ and the Windows SDK"
    vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
    if not vswhere.is_file():
        raise SystemExit(fix)
    location = subprocess.check_output(
        [vswhere, "-latest", "-products", "*", "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
         "-property", "installationPath", "-utf8"], encoding="utf-8").strip()
    setup = Path(location) / "Common7/Tools/VsDevCmd.bat"
    if not location or not setup.is_file():
        raise SystemExit(fix)
    return setup


def toolchain(window=False):
    programs = Path(os.environ["ProgramFiles"])
    setup = visual_studio()
    env = subprocess.check_output(f'cmd.exe /u /d /s /c "call "{setup}" -no_logo -arch=x64 -host_arch=x64 >nul && set"',
                                  encoding="utf-16-le")
    for line in env.splitlines():
        key, sep, value = line.partition("=")
        if key and sep:
            os.environ[key] = value
    search_path()
    for tool in ("clang.exe", "lld-link.exe", "llvm-rc.exe", "git.exe"):
        if not shutil.which(tool):
            raise SystemExit(f"Missing dependency: {tool}")
    bash = programs / "Git/bin/bash.exe"
    if window and not shutil.which("magick.exe"):
        raise SystemExit("Install ImageMagick 7 and add magick.exe to PATH")
    if window and not bash.is_file():
        raise SystemExit(f"Install Git for Windows with Git Bash at {bash}")
    return bash


def install_compiler():
    CACHE.mkdir(exist_ok=True)
    binary = CACHE / "blood-0.0.24-windows-x86_64.zip"
    fetch(binary, f"https://github.com/anomalyco/blood/releases/download/v0.0.24/{binary.name}", BLOOD_SHA)
    with zipfile.ZipFile(binary) as release:
        release.extractall(SDK)
    run(SDK / "bin/blood.exe", "--version")


def headless(app, env):
    shutil.copy2(ROOT / "hosts/windows/storage.c", app)
    shutil.copy2(ROOT / "pkg" / SLUG / "win_device.c", app)
    shutil.copy2(ROOT / "hosts/macos/headless/presentation.c", app)
    (app / "identity.h").write_text(f'#define APP_ID L"{env["APP_ID"]}"\n')
    package = app / "package.blood"
    package.write_text(package.read_text().replace('common: Link { c_sources: [',
        'windows: Link { c_sources: ["win_device.c", "presentation.c", ').replace(
        'libs: ["curl"]', 'libs: ["advapi32", "winhttp", "shell32"]'))
    run("blood", "pkg", "lock", cwd=app)
    flags = [] if env["APP_MODE"] == "release" else ["--dev"]
    run("blood", "build", env["APP_NAMESPACE"] + ".main", *flags, "-o", env["APP_NAME"] + ".exe", cwd=app)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("release", "dev", "check", "probe"))
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--app", type=Path, default=ROOT / "examples/notes")
    parser.add_argument("--installer", action="store_true")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("On Linux and macOS use tools/build windows")
    if args.mode == "probe":
        visual_studio()
        return
    if args.mode == "check" and not args.headless:
        parser.error("check requires --headless")
    if args.installer and (args.mode != "release" or args.headless):
        parser.error("--installer requires release mode")
    src = args.app.resolve()
    os.chdir(ROOT)
    bash = toolchain(window=not args.headless)
    pins = dict(re.findall(r"^(\w+)=(\S+)$", Path("tools/downloads").read_text(), re.M))
    rev = pins["rev"]
    if pins["version"] != "0.0.24":
        raise SystemExit("Update Windows Blood archive checksum")
    target = "headless" if args.headless else "windows"
    dest = CACHE / target / args.mode
    dest.mkdir(parents=True, exist_ok=True)
    if not (SDK / "bin/blood.exe").is_file() or not os.environ.get("APP_ROOT"):
        install_compiler()
    source = CACHE / f"{rev}.tar.gz"
    fetch(source, f"https://codeload.github.com/anomalyco/blood/tar.gz/{rev}", pins["source_sha"])
    if (dest / "pkg").exists():
        shutil.rmtree(dest / "pkg")
    run("tar.exe", "xzf", source, "-C", dest, "--strip-components=1", f"blood-{rev}/pkg")
    checksums = Path("patches/SHA256SUMS").read_text().splitlines()
    prefix = dest.relative_to(ROOT).as_posix()
    patches = {"composition.patch": [], "windows-atlas.patch": [], "windows-cleartype.patch": [], "field-geometry.patch": []}
    if args.headless:
        patches["linux-host.patch"] = [f"--exclude={prefix}/pkg/ui/package.blood", f"--include={prefix}/pkg/ui/*.blood"]
    for name, filters in patches.items():
        patch = Path("patches") / name
        data = patch.read_bytes().replace(b"\r\n", b"\n")
        if f"{hashlib.sha256(data).hexdigest()}  {patch.as_posix()}" not in checksums:
            raise SystemExit(f"Invalid Windows host patch checksum: {patch}")
        run("git.exe", "apply", "--directory=" + prefix, *filters, "-", input=data)
    env = assemble(src, dest, target, args.mode)
    app = Path(env["APP_DEST"])
    if args.headless:
        headless(app, env)
        print(app / (env["APP_NAME"] + ".exe"))
        return
    compiler = app / "clang-native.exe"
    clang = shutil.which("clang.exe")
    run(clang, "clang-native.c", "-o", compiler, cwd=app)
    os.environ.update(BLOOD_WIN_CLANG=clang, BLOOD_WIN_RESOURCE=str(app / "app.res"),
                      BLOOD_CC=str(compiler), BLOOD_WIN_DIRECT_LLD="0")
    run(bash, "package.sh", args.mode, env["APP_NAMESPACE"], env["APP_NAME"], env["APP_ID"], env["APP_ICON"],
        "installer" if args.installer else "portable", cwd=app)
    exe = app / (env["APP_NAME"] + ".exe")
    pe = exe.read_bytes()
    offset = int.from_bytes(pe[60:64], "little")
    if pe[offset:offset + 6] != b"PE\0\0\x64\x86" or pe[offset + 92:offset + 94] != b"\x02\0":
        raise SystemExit("Expected a Windows x64 GUI executable")
    print(exe)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
