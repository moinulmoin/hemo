"""Alternative implementations and plausible mistakes, never included in trials."""

from prepare import replace
from reference import solution


def probe(app, task, project, correct):
    if app == "hemo":
        hemo(task, project / "app.blood", correct)
    elif app == "flutter":
        flutter(task, project / "lib/main.dart", correct)
    else:
        web(task, project / "web/notes.js", correct)


def web(task, path, correct):
    if task == "selection":
        target = (
            "Number(row.dataset.index)"
            if correct
            else "notes.findIndex((_, j) => title(j) === label)"
        )
        replace(
            path,
            "row.onclick = () => select(i);",
            f"row.dataset.index = String(i);\n    row.onclick = () => select({target});",
        )
    elif task == "priority":
        condition = "" if correct else "i === current && "
        replace(
            path,
            "function list() {",
            """function heading(element, i) {
  element.textContent = title(i);
  if ("""
            + condition
            + """notes[i].startsWith('!')) {
    const badge = document.createElement('span');
    badge.className = 'badge';
    badge.textContent = 'Urgent';
    element.prepend(badge, ' ');
  }
}
function list() {""",
        )
        replace(path, "row.textContent = label;", "heading(row, i);")
        for index in ("i", "current"):
            replace(
                path,
                f"$('strong').textContent = title({index});",
                f"heading($('strong'), {index});",
            )
        css = path.with_name("style.css")
        css.write_text(
            css.read_text()
            + ".badge { background: #e5484d; color: #fff; border-radius: 4px; padding: 2px 6px; font-size: 13px; font-weight: 600 }\n"
        )
    elif task == "layout":
        css = path.with_name("style.css")
        replace(css, "(max-width:599px)", "(width < 720px)")
        replace(css, "height: 48px;", "min-height: 4rem; flex: none;")
        replace(
            css,
            "nav { overflow-y: auto }",
            "nav { overflow-y: auto; display: flex; flex-direction: column }",
        )
        if not correct:
            replace(
                css,
                "#back { display: block }",
                "#back { display: block }\n  nav button { min-height: 48px }",
            )
    elif task == "migration":
        replace(
            path,
            "let notes,",
            "const reviewed = new Set(JSON.parse(localStorage.getItem('r') || '[]'));\nlet notes,",
        )
        replace(
            path,
            "row.textContent = label;",
            "row.textContent = (reviewed.has(i) ? 'Reviewed ' : '') + label;",
        )
        replace(
            path,
            "const data =",
            ("" if correct else "reviewed.clear(); ")
            + "reviewed.add(current); localStorage.setItem('r', JSON.stringify([...reviewed])); list();\n  const data =",
        )
    elif correct:
        replace(
            path,
            "store.load()",
            """document.addEventListener('keydown', event => {
  if (event.ctrlKey && event.shiftKey && event.code === 'KeyS') {
    event.preventDefault();
    $('#save').click();
  }
});
store.load()""",
        )
    else:
        replace(path, "note.oninput =", "let autosave;\nnote.oninput =")
        replace(
            path,
            "  list();\n};",
            "  list();\n  clearTimeout(autosave);\n  autosave = setTimeout(() => $('#save').click(), 300);\n};",
        )


def flutter(task, path, correct):
    if task == "selection":
        target = (
            "hits[index]" if correct else "hits.firstWhere((j) => title(j) == title(i))"
        )
        replace(path, "current = i;", f"current = {target};")
        replace(
            path, "body.text = widget.notes[i];", "body.text = widget.notes[current];"
        )
    elif task == "priority":
        condition = "" if correct else "i == current && "
        replace(
            path,
            "title(i),",
            condition
            + "widget.notes[i].startsWith('!') ? 'Urgent ${title(i)}' : title(i),",
        )
        replace(
            path,
            "title(current),",
            "widget.notes[current].startsWith('!') ? 'Urgent ${title(current)}' : title(current),",
        )
    elif task == "layout":
        replace(path, ">= 600", ">= 720")
        replace(
            path,
            "itemExtent: 48,",
            "itemExtent: 64," if correct else "itemExtent: wide ? 64 : 48,",
        )
        if correct:
            replace(path, "dense: true,", "minTileHeight: 64,")
    elif task == "migration":
        replace(
            path,
            "bool saving = false, list = false;",
            """bool saving = false, list = false;
  late final flags = File('${widget.file.path}.flags');
  late final reviewed = flags.existsSync() ? Set<int>.from(jsonDecode(flags.readAsStringSync())) : <int>{};""",
        )
        replace(
            path,
            "saving = true;",
            "saving = true;\n      "
            + ("" if correct else "reviewed.clear(); ")
            + "reviewed.add(current);\n      flags.writeAsStringSync(jsonEncode(reviewed.toList()), flush: true);",
        )
        replace(
            path,
            "title(i),",
            "reviewed.contains(i) ? 'Reviewed ${title(i)}' : title(i),",
        )
    elif correct:
        solution("flutter", task, path.parents[1])
        replace(
            path,
            "const SingleActivator(LogicalKeyboardKey.keyS, control: true, shift: true)",
            "LogicalKeySet(LogicalKeyboardKey.control, LogicalKeyboardKey.shift, LogicalKeyboardKey.keyS)",
        )
    else:
        replace(
            path,
            "status = 'Edited';\n            }),",
            "status = 'Edited';\n              save();\n            }),",
        )


def hemo(task, path, correct):
    if task == "selection":
        if correct:
            replace(path, ".Select(i), p)", ".Select(i + 1), p)")
            replace(
                path, ".Select(i) => {", ".Select(id) => {\n            let i = id - 1"
            )
        else:
            replace(
                path,
                ".Select(i) => {",
                """.Select(index) => {
            let i = index
            for j in 0..index {
                if title(s.book.bodies[j], j + 1) == title(s.book.bodies[index], index + 1) { i = j; break }
            }""",
            )
    elif task == "priority":
        condition = "" if correct else "i == s.current && "
        replace(
            path,
            "kit_item(",
            "if "
            + condition
            + 'body.starts_with("!") { label = "Urgent ${label}" }\n                    kit_item(',
        )
        replace(
            path,
            'v.text_box("title", title(s.book.bodies[s.current], s.current + 1),',
            """let plain = title(s.book.bodies[s.current], s.current + 1)
            let top = if s.book.bodies[s.current].starts_with("!") { "Urgent ${plain}" } else { plain.clone() }
            v.text_box("title", top,""",
        )
    elif task == "layout":
        if correct:
            replace(path, "env.size is .Regular", "v.width() >= 720.0")
            replace(
                path.parents[1] / "sdk/kit/paper.blood",
                ".Fixed(48.0), st, move msg)",
                ".Fixed(64.0), st, move msg)",
            )
        else:
            solution("hemo", task, path.parent)
            replace(
                path,
                ".Fixed(64.0)",
                ".Fixed(if v.width() >= 720.0 { 64.0 } else { 48.0 })",
            )
    elif task == "migration":
        replace(
            path,
            "struct Notebook { bodies: Vec<str> = [] }",
            "struct Notebook { bodies: Vec<str> = [], reviewed: Vec<bool> = [] }",
        )
        replace(
            path,
            "s.book = move book\n",
            "s.book = move book\n            while s.book.reviewed.len() < 1000 { s.book.reviewed.push(false) }\n",
        )
        replace(
            path,
            's.book.bodies.push("") }',
            's.book.bodies.push(""); s.book.reviewed.push(false) }',
        )
        replace(
            path,
            "kit_item(",
            'if s.book.reviewed[i] { label = "Reviewed ${label}" }\n                    kit_item(',
        )
        replace(
            path,
            "s.ticket += 1",
            (
                ""
                if correct
                else "for j in 0..1000 { s.book.reviewed[j] = false }\n            "
            )
            + "s.book.reviewed[s.current] = true\n            s.ticket += 1",
        )
    elif correct:
        replace(
            path,
            "show_editor(s.entry,",
            "v.key(.Char { ch: 115 }, ui.Mods { cmd: true, shift: true }, .Save)\n        show_editor(s.entry,",
        )
    else:
        replace(
            path,
            's.status = "Edited"\n',
            """s.status = "Edited"
                s.ticket += 1
                s.saving = true
                s.status = "Saving"
                out.push(.Write { ticket: Ticket { session: s.session, id: s.ticket }, text: std.json.encode(s.book) })
""",
        )
