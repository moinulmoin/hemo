from pathlib import Path
import shutil
import subprocess

root = Path(__file__).resolve().parent
out = root / "generated"
flutter = shutil.which("flutter") or "flutter"
if not (out / ".metadata").exists():
    subprocess.run([flutter, "create", "--project-name", "notes", "--org",
                    "org.notesbench", "--platforms", "linux,windows,macos,android,ios",
                    "--empty", "--no-pub", str(out)], check=True)
for name in ("pubspec.yaml", "pubspec.lock", "lib/main.dart"):
    if (root / name).exists():
        shutil.copyfile(root / name, out / name)
for name, old, new in [
    ("linux/runner/my_application.cc", "1280, 720", "900, 600"),
    ("windows/runner/main.cpp", "1280, 720", "900, 600"),
    ("macos/Runner/MainFlutterWindow.swift", "self.frame", "NSRect(x: 0, y: 0, width: 900, height: 600)"),
]:
    file = out / name
    file.write_text(file.read_text().replace(old, new))
subprocess.run([flutter, "pub", "get"], cwd=out, check=True)
