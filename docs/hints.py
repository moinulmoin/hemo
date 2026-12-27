"""Add one actionable lookup to Blood 0.0.24 diagnostics, preserving the original."""

from difflib import get_close_matches
import re

from search import reference, SLUG, words

ALIASES = {
    ("Env", "width"): ("v.width() in draw", "width"),
    ("View", "shortcut"): ("v.key(key, mods, msg) in draw", "shortcut"),
    ("Cmds", "timer"): ("cmds.after(delay, msg)", "timer"),
    ("Box", "width"): ("ui.Box { w: .Fill }", "ui.Box"),
    ("Box", "height"): ("ui.Box { h: .Fixed(36.0) }", "row height"),
    ("Box", "padding"): ("ui.Box { pad: ui.Insets.all(8.0) }", "ui.Box"),
    ("Style", "background"): ("ui.Style { bg: .Some(pigment(0x126060)) }", "ui.Style"),
}


def suggestion(log):
    match = re.search(r"rejected (unknown_field|dot_call|unbound_name|extra_struct_field): ([^\n]+)", log)
    if not match:
        return ""
    kind, message = match.groups()
    owner = ""
    if kind == "unbound_name":
        name = message.split()[0]
    elif kind == "extra_struct_field":
        name = message.split()[0]
        literal = re.search(r"\d+ \| .*?\b(\w+) \{[^{}]*\b" + re.escape(name) + r"\s*:", log[match.end():])
        if not literal:
            return ""
        owner = literal[1]
    else:
        missing = re.search(r"no (?:method |variant )?`\.?(\w+)`(?: field)? on `?(?:\w+\.)*(\w+)", message)
        if not missing:
            return ""
        name, owner = missing.groups()
    if (owner, name) in ALIASES:
        replacement, query = ALIASES[owner, name]
    else:
        items = {i["title"]: i["text"] for i in reference()}
        if owner:
            base = "ui." + owner if "ui." + owner in items else owner
            if base not in items:
                return ""
            choices = {n.split(".")[-1]: n for n in items if n.startswith(base + ".")}
            for field in re.findall(r"\b(\w+)\s*:", items[base]):
                choices.setdefault(field, base)
        else:
            choices = {n: n for n in items}
        close = [n for n in choices if sorted(words(n)) == sorted(words(name))]
        if not close:
            close = get_close_matches(name, choices, n=1, cutoff=.7)
        if not close:
            return f"See {SLUG} docs {base}" if owner else ""
        query = choices[close[0]]
        replacement = f"{owner}.{close[0]}" if owner else close[0]
        if owner == "View":
            replacement = f"v.{close[0]}(...)"
    return f"Try {replacement}. See {SLUG} docs {query}"
