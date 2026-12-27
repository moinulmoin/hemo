"""Search the installed guides and current Blood declarations without a network."""

import argparse
import json
from pathlib import Path
import re
import sys

from recipes import DRAW, ON, NOTES, platforms

ROOT = Path(__file__).resolve().parents[1]
SLUG = (ROOT / "tools/name").read_text().strip()


def reference():
    sources = {ROOT / "tools/blank/app.blood": "init draw on can_back save load"}
    for path in sorted((ROOT / "examples/notes").glob("*.blood")):
        sources[path] = "restore started"
    sources[ROOT / "hosts/linux/editor.blood"] = "editor editor_text editor_revision editor_selection show_editor apply_edit"
    runtime = "Launch Env Platform SizeClass Event Ticket Failure Outcome Request DeviceAction DeviceCall Memory MemoryItem replace_editor"
    for path in sorted((ROOT / "pkg" / SLUG).glob("*.blood")):
        sources[path] = runtime
    for path in sorted((ROOT / "kit").glob("*.blood")):
        sources[path] = None
    for path, names in sources.items():
        source = path.read_text(encoding="utf-8")
        for m in re.finditer(r"^(?:pub )?(fn|struct|enum) (\w+)", source, re.M):
            kind, name = m.groups()
            if names and name not in names.split():
                continue
            end = source.index("{", m.end())
            if kind != "fn":
                depth = 1
                while depth:
                    end += 1
                    depth += (source[end] == "{") - (source[end] == "}")
                end += 1
            yield dict(title=name, path=str(path.relative_to(ROOT)),
                       line=source.count("\n", 0, m.start()) + 1,
                       text=source[m.start():end].strip())
            if name in ("DeviceAction", "Request"):
                for variant in re.finditer(r"(?:^|[,\n])\s*([A-Z]\w+)(\([^)]*\)| \{[^}]*\})?",
                                           source[source.index("{", m.end()) + 1:end]):
                    yield dict(title=name + "." + variant[1], path=str(path.relative_to(ROOT)),
                               line=source.count("\n", 0, m.start()) + 1,
                               text=name + "." + variant[1] + (variant[2] or ""))
    for row in Path(__file__).with_name("ui.tsv").read_text(encoding="utf-8").splitlines():
        title, path, line, text = row.split("\t")
        yield dict(title=title, path=path, line=int(line), text=text.replace("\\n", "\n"))


def call(item):
    signature = item["text"]
    if not re.match(r"(?:pub )?fn ", signature):
        return ""
    params = signature.split("(", 1)[1]
    args = re.findall(r"(?:^|,)\s*((?:(?:move|mut) )?\w+)\s*:", params)
    name = item["title"]
    if name.startswith(("ui.View.", "ui.Cmds.")) and args and args[0] in ("v", "mut v", "c", "mut c"):
        receiver = "v" if name.startswith("ui.View.") else "cmds"
        name = receiver + "." + name.split(".")[-1]
        args.pop(0)
    return name + "(" + ", ".join(args) + ")"


def describe(item):
    name = item["title"]
    if item["path"].endswith(".md"):
        return item
    item["platforms"] = platforms(name)
    recipe = DRAW.get(name) or ON.get(name)
    if recipe:
        item["example"] = recipe[1]
        item["note"] = NOTES.get(name, "In draw:" if name in DRAW else "In on:")
        if name == "Request" or (name.startswith(("DeviceAction.", "Request.")) and name != "Request.Cancel"):
            item["note"] = ("In on, allocate a fresh Ticket { session: s.session, id } each time. "
                            "Use launch.session and increasing IDs starting at 1; match .Host(.Result(ticket, outcome)). "
                            f"See {SLUG} docs requests.")
    elif name in ("restore", "started"):
        item.update(example=item["text"] + " { }", note="Optional hook in app.blood; supply your own body:")
    elif example := call(item):
        item.update(example=example, note="With the parameters above in scope:")
    return item


def guides():
    for path in sorted((ROOT / "docs").glob("*.md")):
        if path.name == "AGENTS.md":
            continue
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"^# (.+)", text, re.M):
            yield dict(title=m[1], path=str(path.relative_to(ROOT)), line=1,
                       text=text[m.end():].strip())


def words(text):
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return re.findall(r"[a-z0-9]+", text.casefold().replace("colour", "color"))


ALTERNATIVES = {
    "kit_text": ("ui.View.text", "No kit_text helper. Use v.text with a style; see docs kit_page."),
    "kit_label": ("ui.View.label", "No kit_label helper. Use v.label or v.text for a stable key."),
    "date": ("ui.View.field", "No built-in date picker. Use a text field and validate the date in on."),
    "notification": ("notice", "No system notification request. For an in-app message use notice."),
    "camera": ("ui.View.image", "No camera capture request. v.image only displays an already uploaded image."),
    "vibrate": ("ui.View.style", "No vibration request. Use a visible change of style for feedback."),
    "sound": ("notice", "No audio playback request. For a visible alert use notice."),
}


def search(query):
    key = query.strip().casefold()
    if key in ("api all", "api full"):
        return [describe(item) for item in reference()]
    if key == "api":
        overview = dict(title="Hemo API", path="README.md", line=1, text=(
            f"Search with {SLUG} docs WORDS or {SLUG} docs SYMBOL. Add --json for structured results.\n"
            "Layout: screen size, row height, full width, v.col\n"
            "Input: shortcut, touch, text field, dropdown, back button\n"
            "Effects: timer, read file, copy text, fetch url\n"
            "Guides: blood, platforms, files, requests, live reload, packaging\n"
            f"Full reference (large): {SLUG} docs api all"))
        return [overview, *(item for item in reference() if item["title"] in ("Env", "Ticket", "Request"))]
    aliases = {"trace": "testing", "traces": "testing", "linux": "platforms", "macos": "platforms",
               "windows": "platforms", "android": "platforms", "ios": "platforms", "iphone": "platforms",
               "build all": "packaging", "package": "packaging", "build": "packaging",
               "hot reload": "dev", "live reload": "dev", "reload": "dev", "hot swap": "dev"}
    topic = aliases.get(key, key)
    pages = list(guides())
    for page in pages:
        if Path(page["path"]).stem == topic:
            return [page]
    declarations = list(reference())
    redirects = {"env.width": "ui.View.width", "v.shortcut": "ui.View.key",
                 "ui.box.height": "ui.Box", "ui.box.width": "ui.Box", "cmds.timer": "ui.Cmds.after",
                 "show picture": "ui.View.image", "picture": "ui.View.image", "show image": "ui.View.image",
                 "date picker": "date", "calendar": "date", "notifications": "notification",
                 "vibration": "vibrate", "audio": "sound", "v.input": "ui.View.field",
                 "v.spacing": "ui.View.row", "v.slider": "ui.kit.slider", "v.checkbox": "ui.kit.checkbox"}
    key = key.removesuffix("()")
    key = redirects.get(key, key).casefold()
    if key in ALTERNATIVES:
        name, reason = ALTERNATIVES[key]
        result = describe(next(item for item in declarations if item["title"] == name))
        result["note"] = reason + " " + result["note"]
        return [result]
    tokens = set(words(query))
    terms = tokens - {"the", "a", "of", "how", "to", "in", "or", "and"}
    if "shortcut" in terms or (terms & {"ctrl", "cmd", "command", "control", "hotkey"}
                               and any(len(term) == 1 for term in tokens)):
        key = "ui.view.key"
    key = re.sub(r"^v\.", "ui.view.", key)
    key = re.sub(r"^(view|cmds)\.", r"ui.\1.", key)
    exact = [describe(item) for item in declarations if item["title"].casefold() == key]
    if exact:
        return exact
    hits = []
    for item in declarations:
        title = item["title"].casefold()
        recipe = DRAW.get(item["title"]) or ON.get(item["title"])
        tokens = set(words(item["title"])) | set(title.split("."))
        if recipe:
            tokens.update(recipe[0].split())
        short = title.split(".")[-1] == key
        if short or (terms and terms <= tokens):
            score = (bool(recipe), short, title.startswith("ui.view."), -len(title))
            hits.append((score, item))
    if hits:
        return [describe(item) for _, item in sorted(hits, key=lambda pair: pair[0], reverse=True)[:4]]
    return [describe(item) for item in [*pages, *declarations]
            if terms and all(word in item["text"].casefold() for word in terms)][:4]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    parser.add_argument("query", nargs="+")
    args = parser.parse_args()
    query = " ".join(args.query).strip()
    results = search(query)
    try:
        if args.json:
            print(json.dumps(dict(query=query, results=results)))
        elif not results:
            print("No matches. Try a single task or symbol, e.g. state or Ticket.")
        else:
            for r in results:
                print("{title} ({path}:{line})\n{text}".format(**r))
                if "example" in r:
                    print(r["note"], r["example"], sep="\n")
                if "platforms" in r:
                    print(r["platforms"])
                print()
        sys.stdout.flush()
    except BrokenPipeError:
        sys.stdout = None
    raise SystemExit(0 if results else 1)
