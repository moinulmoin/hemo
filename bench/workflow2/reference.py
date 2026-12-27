"""Positive control edits only; never copy these into the agent workspace."""

from prepare import SDK, replace


def solution(app, task, project):
    if task == "selection":
        return
    if app == "hemo":
        hemo(task, project / "app.blood")
    elif app == "flutter":
        flutter(task, project / "lib/main.dart")
    else:
        web(task, project / "web/notes.js")


def web(task, path):
    if task == "priority":
        replace(
            path,
            "const title = i =>",
            "const title = i => (notes[i].startsWith('!') ? 'Urgent ' : '') + raw(i);\nconst raw = i =>",
        )
    elif task == "layout":
        css = path.with_name("style.css")
        replace(css, "599px", "719px")
        replace(css, "48px", "64px")
    elif task == "shortcut":
        replace(
            path,
            "store.load()",
            """note.onkeydown = e => {
  if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 's') {
    e.preventDefault();
    $('#save').click();
  }
};
store.load()""",
        )
    elif task == "migration":
        replace(path, "let notes,", "let reviewed = [], notes,")
        replace(
            path,
            "row.textContent = label;",
            "row.textContent = (reviewed[i] ? 'Reviewed ' : '') + label;",
        )
        replace(
            path,
            "const data = JSON.stringify({ bodies: notes });",
            """reviewed[current] = true;
  list();
  const data = JSON.stringify({bodies: notes, reviewed});""",
        )
        replace(
            path,
            "data === JSON.stringify({ bodies: notes })",
            "data === JSON.stringify({bodies: notes, reviewed})",
        )
        replace(
            path,
            "if (!Array.isArray(notes)",
            "if (data !== null) reviewed = JSON.parse(data).reviewed ?? [];\n  if (!Array.isArray(notes)",
        )


def flutter(task, path):
    if task == "priority":
        replace(
            path,
            "return text.isEmpty",
            "if (widget.notes[i].startsWith('!')) return 'Urgent $text';\n    return text.isEmpty",
        )
    elif task == "layout":
        replace(path, ">= 600", ">= 720")
        replace(path, "itemExtent: 48", "itemExtent: 64")
    elif task == "shortcut":
        replace(
            path,
            "import 'dart:io';",
            "import 'dart:io';\nimport 'package:flutter/services.dart';",
        )
        replace(
            path,
            "return PopScope(",
            """return CallbackShortcuts(
      bindings: {const SingleActivator(LogicalKeyboardKey.keyS, control: true, shift: true): () { if (!saving) save(); }},
      child: PopScope(""",
        )
        replace(
            path,
            "            ],\n          ),\n        ),\n      ),\n    );",
            "            ],\n          ),\n        ),\n      ),\n    ));",
        )
    elif task == "migration":
        replace(
            path,
            "final notes = await file.exists()\n        ? List<String>.from(jsonDecode(await file.readAsString())['bodies'])\n        : List.filled(1000, '');",
            """final data = await file.exists() ? jsonDecode(await file.readAsString()) : {'bodies': List.filled(1000, '')};
    final notes = List<String>.from(data['bodies']);
    final reviewed = Set<int>.from(data['reviewed'] ?? []);""",
        )
        replace(path, "Notes(file:", "Notes(reviewed: reviewed, file:")
        replace(
            path,
            "const Notes({",
            "final Set<int> reviewed;\n  const Notes({required this.reviewed, ",
        )
        replace(
            path,
            "saving = true;",
            "saving = true;\n      widget.reviewed.add(current);",
        )
        replace(
            path,
            "jsonEncode({'bodies': widget.notes})",
            "jsonEncode({'bodies':widget.notes,'reviewed':widget.reviewed.toList()})",
        )
        replace(
            path,
            "title(i),",
            "widget.reviewed.contains(i) ? 'Reviewed ${title(i)}' : title(i),",
        )


def hemo(task, path):
    if task == "priority":
        replace(
            path,
            "if line.len > 0",
            'if body.starts_with("!") { return "Urgent ${line}" }\n    if line.len > 0',
        )
    elif task == "layout":
        replace(path, "env.size is .Regular", "v.width() >= 720.0")
        kit = (SDK / "kit/paper.blood").read_text()
        item = kit[kit.index("fn kit_item") :].split("\n}", 1)[0] + "\n}\n"
        replace(path, "kit_item(", "tall_item(")
        path.write_text(
            path.read_text()
            + "\n"
            + item.replace("kit_item", "tall_item").replace("48.0", "64.0")
        )
    elif task == "shortcut":
        replace(
            path,
            "kit_navigation(",
            "v.key(.Char { ch: 115 }, ui.Mods { cmd: true, shift: true }, .Save)\n            kit_navigation(",
        )
    elif task == "migration":
        replace(
            path,
            "struct State {",
            """@derive(std.Json)
struct ReviewedBook { book: Notebook, reviewed: Vec<u64> }

struct State {
    reviewed: Vec<u64> = []""",
        )
        replace(
            path,
            "if (try std.json.decode<Notebook>",
            """if (try std.json.decode<ReviewedBook>(launch.text)).ok() is .Some(data) && data.book.bodies.len() == 1000 {
            s.reviewed = move data.reviewed
            s.book = move data.book
            s.entry = editor(s.book.bodies[0], 0, 0)
            return move s
        }
        if (try std.json.decode<Notebook>""",
        )
        replace(
            path,
            "kit_item(",
            """for n in s.reviewed {
                        if n == i { label = "Reviewed ${label}"; break }
                    }
                    kit_item(""",
        )
        replace(
            path,
            "s.ticket += 1",
            """let found = false
            for n in s.reviewed { if n == s.current { found = true } }
            if !found { s.reviewed.push(s.current) }
            s.ticket += 1""",
        )
        replace(
            path,
            "std.json.encode(s.book)",
            "std.json.encode(ReviewedBook { book: s.book.clone(), reviewed: s.reviewed.clone() })",
        )
