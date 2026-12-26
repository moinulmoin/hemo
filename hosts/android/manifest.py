import os
from pathlib import Path
import re
import shutil
import xml.etree.ElementTree as ET

ns = "http://schemas.android.com/apk/res/android"
ET.register_namespace("android", ns)
manifest = ET.parse("AndroidManifest.xml")
root = manifest.getroot()
app = root.find("application")
identifier = os.environ.get("APP_ID", "app.notes")
if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+", identifier):
    raise SystemExit("InvalidDescriptor: invalid Android application ID")
root.set("package", identifier)
app.set(f"{{{ns}}}label", os.environ.get("APP_TITLE", "Notes"))
app.set(f"{{{ns}}}debuggable", str(os.environ["APP_MODE"] == "dev").lower())
if icon := os.getenv("APP_ICON"):
    target = Path("res/drawable-nodpi/icon.png")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(icon, target)
    app.set(f"{{{ns}}}icon", "@drawable/icon")
manifest.write("AndroidManifest.xml", encoding="utf-8")
