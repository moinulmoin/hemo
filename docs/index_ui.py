"""Snapshot the app-facing Blood API for offline use before the first build."""

from pathlib import Path
import re
import sys

INDEX = Path(__file__).with_name("ui.tsv")


def declarations(pkg):
    for path in sorted((pkg / "ui").rglob("*.blood")):
        if path.name.endswith("_tests.blood") or "examples" in path.parts:
            continue
        source = path.read_text(encoding="utf-8")
        namespace = ""
        for match in re.finditer(r"^namespace ([\w.]+)|^pub (fn|struct|enum) ([\w.]+)", source, re.M):
            ns, kind, name = match.groups()
            if ns:
                namespace = ns
                continue
            if namespace not in ("ui", "ui.kit", "ui.canvas"):
                continue
            if kind == "fn":
                body = re.search(r"(?<!from )(?<!needs )(?<!fails )\{", source[match.end():])
                signature = source[match.start():match.end() + body.start()]
            else:
                end = source.index("{", match.end())
                depth = 1
                while depth:
                    end += 1
                    if source.startswith("//", end):
                        end = source.index("\n", end)
                    depth += (source[end] == "{") - (source[end] == "}")
                signature = source[match.start():end + 1]
            signature = re.sub(r"//[^\n]*", "", signature)
            signature = re.sub(r"\s*\n\s*", " " if kind == "fn" else r"\\n", signature.strip())
            yield "\t".join((namespace + "." + name, "pkg/" + path.relative_to(pkg).as_posix(),
                             str(source.count("\n", 0, match.start()) + 1), signature))


if __name__ == "__main__":
    data = "".join(line + "\n" for line in declarations(Path(sys.argv[1])))
    if "--write" in sys.argv:
        INDEX.write_text(data, encoding="utf-8")
    elif INDEX.read_text(encoding="utf-8") != data:
        sys.exit(f"Stale API index: python3 docs/index_ui.py {sys.argv[1]} --write")
