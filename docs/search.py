"""Search the installed guides and current Blood declarations without a network."""

import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def reference():
    sources = {path: "init draw on can_back save load"
               for path in sorted((ROOT / "examples/notes").glob("*.blood"))}
    sources[ROOT / "hosts/linux/editor.blood"] = "editor editor_text editor_selection show_editor apply_edit"
    runtime = "Launch Env Platform SizeClass Event Ticket Failure Outcome Request DeviceAction DeviceCall Memory MemoryItem replace_editor"
    for path in sorted((ROOT / "pkg" / (ROOT / "tools/name").read_text().strip()).glob("*.blood")):
        sources[path] = runtime
    for path in sorted((ROOT / "kit").glob("*.blood")):
        sources[path] = None
    for path in sorted((ROOT / "kit/documents").glob("*.blood")):
        sources[path] = ("TextDocument DocumentBook DocumentTask DocumentQueue OpenDocuments "
                         "open_documents seed_documents start_documents write_documents document_result "
                         "document_subset merge_documents current_body current_id find_row valid_book")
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


def guides():
    for path in sorted((ROOT / "docs").glob("*.md")):
        if path.name == "AGENTS.md":
            continue
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"^# (.+)", text, re.M):
            yield dict(title=m[1], path=str(path.relative_to(ROOT)), line=1,
                       text=text[m.end():].strip())


def search(query):
    key = query.casefold()
    if key == "api":
        return list(reference())
    aliases = {"trace": "testing", "traces": "testing", "linux": "dev", "macos": "dev",
               "windows": "dev", "android": "dev", "ios": "dev"}
    topic = aliases.get(key, key)
    pages = list(guides())
    for page in pages:
        if Path(page["path"]).stem == topic:
            return [page]
    declarations = list(reference())
    exact = [item for item in declarations if item["title"].casefold() == key]
    if exact:
        return exact
    terms = set(re.findall(r"\w+", key))
    hits = []
    for item in [*pages, *declarations]:
        title = item["title"].casefold()
        body = title + " " + item["text"].casefold()
        if terms and all(word in body for word in terms):
            score = (title.startswith(key),
                     sum(word in title for word in terms),
                     sum(body.count(word) for word in terms))
            hits.append((score, item))
    return [item for _, item in sorted(hits, key=lambda pair: pair[0], reverse=True)[:5]]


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
                print("{title} ({path}:{line})\n{text}\n".format(**r))
        sys.stdout.flush()
    except BrokenPipeError:
        sys.stdout = None
    raise SystemExit(0 if results else 1)
