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
if os.environ["APP_MODE"] == "dev":
    ET.SubElement(root, "instrumentation", {
        f"{{{ns}}}name": "app.notes.Agent",
        f"{{{ns}}}targetPackage": identifier,
    })
    Path("Agent.java.in").replace("Agent.java")
    Path("agent.blood").write_text(Path("agent.blood.in").read_text().replace(
        "namespace notes", "namespace " + os.environ["APP_NAMESPACE"]))
    with Path("files.c").open("a") as out:
        out.write(Path("agent.c.in").read_text())
    package = Path("package.blood")
    package.write_text(package.read_text().replace('"android_preview"',
                        '"android_preview", "android_agent_write", "android_agent_draft"'))
    host = Path("host.blood")
    host.write_text(host.read_text().replace("start(launch_data()", "android_start(launch_data()")
                    .replace('fn preview(amount:', '''
    fn draft(mut bytes: [u8]) -> u64 = "android_agent_draft";
    fn publish(frame: [u8]) = "android_agent_write";
    fn preview(amount:''').replace("if a == 1 {", """if a == 43 {
            Bridge.publish(std.bytes.of_str(std.json.encode(inspect_android(h.surface.inner.window, h.app, "ticks=${h.ticks} steps=${h.steps} measured=${h.measured_hits} frames=${h.surface.inner.window.frames} decl=${h.surface.inner.window.slab.v.decl.len()} laid=${h.surface.inner.window.slab.laid.target.len()} laidlen=${h.surface.inner.window.slab.laid.target.len}"))))
        }
        if a == 44 {
            Bridge.publish(std.bytes.of_str(std.json.encode(AndroidDraft { snapshot: draft_bytes(h.app.state) })))
        }
        if a == 1 {"""))
    main = Path("Main.java")
    main.write_text(main.read_text().replace("getFilesDir().getAbsolutePath()", "Agent.directory(this)")
                    .replace("private BloodView view;", "BloodView view;"))
if icon := os.getenv("APP_ICON"):
    target = Path("res/drawable-nodpi/icon.png")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(icon, target)
    app.set(f"{{{ns}}}icon", "@drawable/icon")
manifest.write("AndroidManifest.xml", encoding="utf-8")
