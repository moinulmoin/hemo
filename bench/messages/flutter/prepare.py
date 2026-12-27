from pathlib import Path
import shutil
import subprocess

root = Path(__file__).resolve().parent
out = root / "generated"
flutter = shutil.which("flutter") or "flutter"
if not (out / ".metadata").exists():
    subprocess.run([flutter, "create", "--project-name", "messages", "--org",
                    "org.messagesbench", "--platforms", "linux,windows,macos,android,ios",
                    "--empty", "--no-pub", str(out)], check=True)
for name in ("pubspec.yaml", "pubspec.lock", "lib/main.dart"):
    if (root / name).exists():
        shutil.copyfile(root / name, out / name)
if (root / "lib" / "dataset.dart").exists():
    shutil.copyfile(root / "lib" / "dataset.dart", out / "lib" / "dataset.dart")
for name, old, new in [
    ("linux/runner/my_application.cc", "1280, 720", "1080, 720"),
    ("windows/runner/main.cpp", "1280, 720", "1080, 720"),
    ("macos/Runner/MainFlutterWindow.swift", "self.frame", "NSRect(x: 0, y: 0, width: 1080, height: 720)"),
    ("linux/runner/my_application.cc", '"messages"', '"Messages"'),
    ("windows/runner/main.cpp", 'L"messages"', 'L"Messages"'),
]:
    file = out / name
    if file.exists():
        file.write_text(file.read_text().replace(old, new))
macos_window = out / "macos" / "Runner" / "MainFlutterWindow.swift"
if macos_window.exists():
    text = macos_window.read_text()
    if 'self.title = "Messages"' not in text:
        macos_window.write_text(text.replace(
            "super.awakeFromNib()",
            'self.title = "Messages"\n    super.awakeFromNib()',
        ))
analysis_options = out / "analysis_options.yaml"
if analysis_options.exists():
    analysis_options.unlink()
subprocess.run([flutter, "pub", "get"], cwd=out, check=True)
