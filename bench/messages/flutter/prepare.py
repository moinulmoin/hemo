import re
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
    ("linux/runner/my_application.cc", "1280, 720", "900, 600"),
    ("windows/runner/main.cpp", "1280, 720", "900, 600"),
    ("linux/runner/my_application.cc", '"messages"', '"Messages"'),
    ("windows/runner/main.cpp", 'L"messages"', 'L"Messages"'),
]:
    file = out / name
    if file.exists():
        file.write_text(file.read_text().replace(old, new))
macos_window = out / "macos" / "Runner" / "MainFlutterWindow.swift"
if macos_window.exists():
    text = macos_window.read_text()
    frame = "NSRect(x: 0, y: 0, width: 820, height: 580)"
    if "setContentSize" not in text:
        if re.search(r"self\.setFrame\((\w+), display: true\)", text):
            text = re.sub(
                r"self\.setFrame\((\w+), display: true\)",
                r"self.setFrame(\1, display: true)\n    self.setContentSize(NSSize(width: 820, height: 580))",
                text,
            )
        elif re.search(r"NSRect\(x: [0-9.]+, y: [0-9.]+, width: [0-9.]+, height: [0-9.]+\)", text):
            text = re.sub(r"NSRect\(x: [0-9.]+, y: [0-9.]+, width: [0-9.]+, height: [0-9.]+\)", frame, text)
        else:
            text = text.replace("self.frame", frame)
    if 'self.title = "Messages"' not in text:
        text = text.replace(
            "super.awakeFromNib()",
            'self.title = "Messages"\n    super.awakeFromNib()',
        )
    if "titlebarAppearsTransparent" not in text:
        text = text.replace(
            'self.title = "Messages"',
            'self.title = "Messages"\n'
            '    self.titlebarAppearsTransparent = true\n'
            '    self.titleVisibility = .hidden\n'
            '    self.styleMask.insert(.fullSizeContentView)\n'
            '    self.isMovableByWindowBackground = true',
        )
    macos_window.write_text(text)
analysis_options = out / "analysis_options.yaml"
if analysis_options.exists():
    analysis_options.unlink()
subprocess.run([flutter, "pub", "get"], cwd=out, check=True)
