import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, "/tmp/wf-frozen/bench/workflow")
from verify import App, shell, x

idx, name, task, root = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4])
out = Path("/tmp/wf-diag")
app = App(name, root)
log = {"idx": int(idx)}

def snap(tag):
    x("mousemove", 1, 1)
    time.sleep(0.4)
    shell("import", "-window", app.window, str(out / f"{idx}-{tag}.png"))

with tempfile.TemporaryDirectory() as home, app.run(Path(home)):
    if task == "priority":
        app.write(app.editor, "!Cedar")
        snap("urgent")
        app.write(app.editor, "Cedar")
        snap("plain")
        log["plain_ocr"] = app.list_words()
        app.row(1)
        log["unselected_ocr"] = app.list_words()
        snap("unselected")
    else:
        app.click(95, app.top + 111)
        app.write(app.editor, "Pine")
        app.save()
        app.resize(690)
        app.click(48, 36)
        snap("back690")
        log["back_ocr"] = app.list_words()
        app.click(95, app.top + 111)
        snap("detail690")
        app.resize(390)
        app.click(48, 36)
        snap("back390")
        app.click(95, app.top + 111)
        snap("detail390")
        app.resize(720)
        snap("wide720")
print(json.dumps(log))
