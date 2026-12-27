"""Add one actionable lookup to Blood 0.0.24 diagnostics, preserving the original."""

from difflib import get_close_matches
import re

from search import reference, SLUG, words

ALIASES = {
    ("Env", "width"): ("v.width() in draw", "width"),
    ("View", "shortcut"): ("v.key(key, mods, msg) in draw", "shortcut"),
    ("View", "spacing"): ("ui.Box { gap: 8.0 } for sibling spacing or v.space() for a spacer", "spacing"),
    ("View", "input"): ("v.field(...) for text or v.on_input(...) for raw events", "v.field"),
    ("View", "checkbox"): ("ui.kit.checkbox(...) or v.toggle_on(...)", "checkbox"),
    ("View", "slider"): ("ui.kit.slider(...)", "slider"),
    ("View", "dropdown"): ("ui.kit.select(...)", "dropdown"),
    ("Box", "spacing"): ("ui.Box { gap: 8.0 }", "spacing"),
    ("", "kit_text"): ("v.text(key, text, style)", "v.text"),
    ("", "kit_label"): ("v.label(text) or v.text(key, text, style)", "v.text"),
    ("Cmds", "timer"): ("cmds.after(delay, msg)", "timer"),
    ("Box", "width"): ("ui.Box { w: .Fill }", "ui.Box"),
    ("Box", "height"): ("ui.Box { h: .Fixed(36.0) }", "row height"),
    ("Box", "padding"): ("ui.Box { pad: ui.Insets.all(8.0) }", "ui.Box"),
    ("Style", "background"): ("ui.Style { bg: .Some(pigment(0x126060)) }", "ui.Style"),
}

MODIFIERS = {
    "control": "cmd", "command": "cmd", "primary": "cmd", "meta": "cmd",
    "alt": "opt", "option": "opt", "super": "ctrl", "win": "ctrl", "windows": "ctrl",
}
PLATFORMS = {
    "mac": "MacOS", "macos": "MacOS", "darwin": "MacOS", "osx": "MacOS",
    "ios": "IOS", "iphone": "IOS", "ipad": "IOS", "win": "Windows", "win32": "Windows",
    "windows": "Windows", "android": "Android", "linux": "Linux", "headless": "Headless",
}


def literal_owner(log, name, sources):
    excerpt = re.search(r"^\d+ \| (.*)", log, re.M)
    if not excerpt:
        return ""
    text = excerpt[1]
    for source in sources:
        position = re.search(r"--> " + re.escape(str(source)) + r":(\d+):\d+", log)
        if position and source.is_file():
            line = int(position[1])
            text = "\n".join(source.read_text(encoding="utf-8", errors="replace").splitlines()[max(0, line-12):line])
            break
    literal = re.search(r"\b(\w+)\s*\{[^{}]*\b" + re.escape(name) + r"\s*:[^\n]*$", text)
    return literal[1] if literal else ""


def suggestion(log, sources=()):
    match = re.search(r"rejected (unknown_field|dot_call|unbound_name|extra_struct_field|argument_arity_mismatch): ([^\n]+)", log)
    if not match:
        return ""
    kind, message = match.groups()
    owner = ""
    if kind == "argument_arity_mismatch":
        if "expected 4 arguments, got 3" in message and re.search(r"^\d+ \| .*\bv\.text\(", log[match.end():], re.M):
            return f"Try v.text(key, text, ui.StyleId.none()). See {SLUG} docs v.text"
        return ""
    if kind == "unbound_name":
        name = message.split()[0]
    elif kind == "extra_struct_field":
        name = message.split()[0]
        owner = literal_owner(log[match.end():], name, sources)
        if not owner:
            return ""
    else:
        missing = re.search(r"no (?:method |variant )?`\.?(\w+)`(?: field)? on `?(?:\w+\.)*(\w+)", message)
        if not missing:
            return ""
        name, owner = missing.groups()
    if owner == "Mods" and name.casefold() in MODIFIERS:
        field = MODIFIERS[name.casefold()]
        replacement, query = f"ui.Mods {{ {field}: true }}", "shortcut"
    elif owner == "Platform" and name.casefold() in PLATFORMS:
        replacement, query = "." + PLATFORMS[name.casefold()], "Platform"
    elif (owner, name) in ALIASES:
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
