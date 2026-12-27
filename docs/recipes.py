"""Examples compiled in the context of docs/blood.md by docs/check."""

DRAW = {
    "ui.View.width": ("width screen size window dimensions viewport responsive breakpoint",
                      'let width = v.width()\nv.label("Window: ${width}")'),
    "ui.View.height": ("height screen size window dimensions viewport",
                       'let height = v.height()\nv.label("Height: ${height}")'),
    "ui.View.new": ("create view", "let view = ui.View.new<Msg>(32, 400.0, 300.0)\nview.begin()"),
    "ui.View.empty": ("empty view", "let view = ui.View.empty<Msg>(400.0, 300.0)\nview.begin()"),
    "ui.View.row": ("row height horizontal layout spacing fixed width",
                    'v.row("line", ui.Box { h: .Fixed(36.0), gap: 8.0 }) { mut v => v.label("Wind") }'),
    "ui.View.col": ("column vertical layout padding",
                    'v.col("panel", ui.Box { pad: ui.Insets.all(8.0) }) { mut v => v.label("Sky") }'),
    "ui.View.scroll": ("scroll list scrolling overflow",
                       'v.scroll("days", ui.Box { h: .Fill }) { mut v => v.label("Friday") }'),
    "ui.View.list": ("list virtual rows",
                     'let rows = ui.VList.from(1, 0, [32], [false], 96.0, 0.0)\n'
                     'v.list("days", ui.Box {}, rows.shown()) { mut v => v.label("Friday") }'),
    "ui.View.grid": ("grid columns tracks",
                     'v.grid("days", ui.Box {}, [ui.GridTrack.fr(1.0)]) { mut v => v.label("Friday") }'),
    "ui.View.stack": ("stack overlay layers",
                      'v.stack("layers", ui.Box {}) { mut v => v.label("Clouds") }'),
    "ui.View.text": ("text label", 'v.text("unit", "km", ui.StyleId.none())'),
    "ui.View.button": ("button click press tap", 'v.button("plus", "Add", .Add)'),
    "ui.View.on_click": ("click tap gesture", 'v.label("Add")\nv.on_click(.Add)'),
    "ui.View.on_drag": ("drag gesture pointer", 'v.label("Move")\nv.on_drag(|_event| .Some(.Add))'),
    "ui.View.button_box": ("button size height width",
                           'v.button_box("plus", "Add", .Fill, .Fixed(52.0), ui.StyleId.none(), .Add)'),
    "ui.View.key": ("shortcut keyboard ctrl control hotkey key binding shift alt command cmd modifiers save",
                    "v.key(.Char { ch: 'j' }, ui.Mods { cmd: true }, .Add)"),
    "ui.View.on_key": ("focused keyboard shortcut enter",
                       'v.button("plus", "Add", .Add)\nv.on_key(.Enter, ui.Mods {}, .Add)'),
    "ui.View.field": ("input text field single line number numeric",
                      'v.field("town", "Town", "", ui.FieldSpec {}, |move _value| .Add)'),
    "ui.View.text_field": ("controlled text input selection",
                           'v.text_field("city", "City", ui.TextField {}, ui.FieldSpec {}, |move _change| .Add)'),
    "ui.View.toggle_on": ("switch checkbox toggle",
                          'v.toggle_on("alerts", "Alerts", false, |_checked| .Add)'),
    "ui.kit.checkbox": ("checkbox check box",
                        'ui.kit.checkbox(mut v, "alerts", "Alerts", .Unchecked, .Add, paper(env.dark).theme)'),
    "ui.kit.select": ("dropdown drop down picker select options",
                      'ui.kit.select(mut v, "city", "City", ["Lima", "Oslo"], .None, false, '
                      'paper(env.dark).theme, .Add, |i| .Pick(i))'),
    "ui.kit.radio_group": ("radio buttons choice group",
                           'ui.kit.radio_group(mut v, "units", ["km", "mi"], 0, paper(env.dark).theme, |i| .Pick(i))'),
    "ui.kit.tabs": ("tabs tab bar",
                    'ui.kit.tabs(mut v, "range", ["Day", "Week"], 0, .Underline, paper(env.dark).theme, |i| .Pick(i))'),
    "ui.kit.slider": ("slider range control",
                      'ui.kit.slider(mut v, "level", "Level", 0.5, ui.kit.SliderSpec {}, paper(env.dark).theme, |_value| .Add)'),
    "ui.kit.spinner": ("loading spinner busy indicator",
                       'ui.kit.spinner(mut v, "busy", 24.0, paper(env.dark).accent)'),
    "ui.kit.progress_bar": ("progress bar",
                            'ui.kit.progress_bar(mut v, "progress", 0.5, 180.0, paper(env.dark).theme)'),
    "ui.View.style": ("background color text font style make red",
                      'let ink = v.style(ui.Style { color: .Some(pigment(0xcc2222)) })\n'
                      'v.text("unit", "km", ink)'),
    "ui.Color.from_rgb": ("color rgb hex opacity alpha",
                          'let tint = ui.Color.from_rgb(0x126060, 0.8)\nlet st = v.style(ui.Style { bg: .Some(tint) })\nv.rect("tile", ui.Box { style: st })'),
    "ui.Box": ("box size padding full width fill", 'v.rect("tile", ui.Box { w: .Fill, h: .Fixed(40.0) })'),
    "Env": ("environment dark theme platform size class reduced motion scale narrow wide layout responsive",
            'if env.size is .Compact { v.label("Compact") } else { v.label("Regular") }'),
    "Platform": ("platform os host", 'if env.platform is .Linux { v.label("Linux") }'),
    "paper": ("palette theme dark mode follow system", 'let p = paper(env.dark)\nkit_heading(mut v, "town", "Lima", p, .Page)'),
    "ui.View.spacer": ("vertical space spacer", 'v.spacer("gap", .Fill, .Fixed(12.0))'),
    "pigment": ("color hex", 'let ink = pigment(0x126060)\nlet st = v.style(ui.Style { color: .Some(ink) })\nv.text("city", "Lima", st)'),
    "kit_page": ("page root", 'let p = paper(env.dark)\nkit_page(mut v, "page", p) { mut v =>\n'
                 '    let st = type_style(mut v, p.ink, 16.0, 0)\n    v.text("city", "Lima", st)\n}'),
    "kit_sidebar": ("sidebar rail", 'kit_sidebar(mut v, "rail", paper(env.dark), env, false) { mut v => v.label("Cities") }'),
    "kit_detail": ("detail pane", 'kit_detail(mut v, "main", env, false) { mut v => v.label("Weather") }'),
    "kit_heading": ("title heading", 'kit_heading(mut v, "town", "Lima", paper(env.dark), .Section)'),
    "kit_button": ("styled primary button touch tap target", 'kit_button(mut v, "add", "Add", .Add, paper(env.dark), .Primary)'),
    "kit_item": ("selectable list item", 'kit_item(mut v, "lima", "Lima", false, .Pick(3), paper(env.dark))'),
    "kit_search": ("search input", 'kit_search(mut v, "find", ui.TextField {}, paper(env.dark), |move _edit| .Add)'),
    "form_row": ("form label", 'form_row(mut v, "city", "City", paper(env.dark)) { mut v => v.label("Lima") }'),
    "notice": ("message warning", 'notice(mut v, "info", "Offline", "Try again later", paper(env.dark), true)'),
    "kit_navigation": ("navigation split panes", 'kit_navigation(mut v, true, false, |mut v| v.label("Cities"), |mut v| v.label("Weather"))'),
    "kit_dialog": ("modal dialog alert confirm delete", 'kit_dialog(mut v, "ask", "Rain", "Add alert?", paper(env.dark)) { mut v => v.button("add", "Add", .Add) }'),
    "show_editor": ("multiline text input editor", 'show_editor(s.entry, mut v, "text", "Draft")'),
    "type_style": ("font face size text typography", 'let st = type_style(mut v, pigment(0x126060), 16.0, 0)\nv.text("city", "Lima", st)'),
    "kit_editor_style": ("editor style", 'let st = kit_editor_style(mut v)\nv.text("city", "Lima", st)'),
}

ON = {
    "ui.Cmds.after": ("timer delay timeout schedule milliseconds seconds wait two send command", "cmds.after(std.time.millis(2000), .Add)"),
    "ui.Cmds.send": ("send message dispatch command", "cmds.send(.Add)"),
    "ui.Cmds.new": ("command queue", "let queue = ui.Cmds.new<Msg>()\nqueue.send(.Add)"),
    "ui.Cmds.focus": ("focus input", 'cmds.focus(ui.key("root").child("text"))'),
    "editor": ("create editor", 's.entry = editor("Draft", 0, 0)'),
    "editor_text": ("read editor text", "s.status = editor_text(s.entry)"),
    "editor_revision": ("editor revision version", 's.status = "${editor_revision(s.entry)}"'),
    "editor_selection": ("cursor caret selection", "let sel = editor_selection(s.entry)\ns.status = \"${sel.caret}\""),
    "replace_editor": ("replace editor text", 'replace_editor(mut s.entry, "New", ui.FieldSelection {})'),
    "apply_edit": ("edit change input", "if msg is .Host(.Edit(change)) { let changed = apply_edit(mut s.entry, change, mut cmds) }"),
    "Request": ("save document write storage", 'out.push(.Write { ticket, text: "Draft" })'),
    "Request.Write": ("save document write storage", 'out.push(.Write { ticket, text: "Draft" })'),
    "Request.Device": ("device action", "out.push(.Device(ticket, .ListFiles))"),
    "Request.Unsupported": ("unsupported request", "out.push(.Unsupported(ticket))"),
    "Request.Cancel": ("cancel request", "out.push(.Cancel(ticket))"),
    "Ticket": ("session request id", "let next = Ticket { session: s.session, id: ticket.id + 1 }"),
    "Event": ("event result reply completion", 'if msg is .Host(.Result(_, .Saved)) { s.status = "Saved" }'),
    "can_back": ("go back button escape navigation dismiss android previous screen",
                 'if msg is .Host(.Back) { s.focus = false }'),
}

ACTIONS = {
    "ReadFile": ("open read file load storage", '("city")'),
    "WriteFile": ("write file save data storage", '("city", "Lima")'),
    "DeleteFile": ("delete remove file storage", '("city")'),
    "ListFiles": ("list files storage", ""),
    "GetSetting": ("read get setting preferences key value storage", '("unit")'),
    "SetSetting": ("save write setting preferences key value storage remember", '("unit", "km")'),
    "DeleteSetting": ("delete remove setting preferences storage", '("unit")'),
    "Get": ("http https request get fetch url network read web page", '("https://example.org")'),
    "Post": ("http https request post network", '("https://example.org", "{}")'),
    "ReadClipboard": ("paste read clipboard", ""),
    "WriteClipboard": ("copy write clipboard text", '("Lima")'),
    "OpenLink": ("open link url browser", '("https://example.org")'),
}
for name, (words, args) in ACTIONS.items():
    ON["DeviceAction." + name] = (words, f"out.push(.Device(ticket, .{name}{args}))")

NOTES = {
    "ui.kit.select": "In draw. Store the selected index and open flag in State; replace .Add with your toggle message.",
    "ui.kit.slider": "In draw. Replace the callback with a Msg carrying the new f32 value and update State in on.",
    "can_back": "Return true from can_back only while dismissal is possible (e.g. return s.focus). In on:",
    "ui.View.width": "In draw, read v.width() and v.height() in logical pixels. Env.size is a class, not a width.",
    "ui.View.key": "In draw, before the root for a window shortcut; inside a container for its scope. Replace 'j' with the lowercase letter and .Add with your Msg.",
    "ui.View.text": "In draw. With a Paper background use type_style(mut v, p.ink, 16.0, 0) instead of the default style; see docs kit_page.",
    "kit_heading": "In draw, inside kit_page with the same palette so the heading contrasts with the background.",
    "ui.View.new": "For a test fixture only. In an app, draw already receives mut v.",
    "ui.View.empty": "For a test fixture only. In an app, draw already receives mut v.",
    "ui.View.on_key": "Binds the last declared control when focused. For window shortcuts use v.key.",
    "ui.View.row": "Use ui.Box.w and .h with .Fixed(points), .Fill or .Hug.",
    "kit_item": "Fixed at 48 points. Use v.button_box for custom sizes.",
    "kit_dialog": "Choices are nested under <key>/card/choices. Replace the active panes and handle dismissal in on.",
    "ui.View.field": "Replace the callback with a Msg carrying the new string and update the model in on. For number input, parse and validate the string there; this field does not enforce numeric input.",
}


ALL = "macOS, Windows, Linux, iOS and Android"
FILES = ("All five: app keys, not paths. Apple: Application Support; Windows: LocalAppData; "
         "Android: private files; Linux: APP_FILES_DIR or current directory. See docs files.")
KEYS = ("cmd: true means Command on macOS and Ctrl on Windows/Linux. ctrl: true means "
        "Control on macOS and Super/Windows on Linux/Windows. opt is Alt/Option. "
        "iOS forwards Escape, Tab and Return, not letter shortcuts. Keep a visible action on iOS and Android.")
TEXT = ("All five: show_editor uses native text controls on Apple, Windows and Android; "
        "Linux uses the Hemo editor with IBus. Check focus and composition on the target.")
BACK = ("Escape on desktop, system Back on Android when can_back is true. "
        "Provide a visible Back control on iOS; do not depend on a hardware key.")


def platforms(name):
    if name in ("ui.View.key", "ui.View.on_key", "ui.Mods", "ui.KeyIn", "ui.KeyChord"):
        return KEYS
    if name in ("can_back", "Event"):
        return BACK
    if name in ("Env", "Platform", "SizeClass", "ui.View.width", "ui.View.height", "kit_navigation"):
        return ("All five: Compact below 600 logical pixels, Regular otherwise. Read v.width() and v.height() "
                "in draw; env.height can be zero on desktop. Host applies safe areas.")
    if name in ("save", "load", "restore"):
        return "All five: optional UI draft, not a durable save. Do not persist tickets or session IDs."
    if name.startswith("DeviceAction."):
        if "Clipboard" in name:
            return ("Linux needs xclip (X11) or wl-clipboard (Wayland). Windows uses Unicode, Apple uses "
                    "pasteboards, Android uses ClipboardManager. Mobile reads may be denied.")
        if name.endswith(".OpenLink"):
            return "All five: HTTPS only. Linux needs xdg-open. A successful handoff does not prove the page loaded."
        if name.endswith((".Get", ".Post")):
            return "HTTPS only: URLSession on Apple, WinHTTP on Windows, libcurl on Linux, HttpURLConnection on Android."
        return FILES
    if name in ("Launch", "Request.Write", "MemoryItem"):
        return FILES
    if name == "started":
        return "All five: optional hook after init and draft restore. Not called after a failed launch read."
    if name.startswith(("Memory", "DeviceCall")):
        return "Test data or service internals; use Request.Device for real host operations."
    if name.startswith("ui.View.editor"):
        return "Blood SharedDocument editor; for native multiline editing across all five use show_editor and docs text."
    if "editor" in name or name == "apply_edit":
        return TEXT
    if name.startswith(("ui.View.system_symbol", "ui.View.icon")):
        return "SF Symbols are Apple-specific. Provide text or a custom drawing on Windows, Linux and Android."
    if name.startswith(("ui.View.surface", "ui.View.image", "ui.View.platform_field")):
        return "Requires host integration (native slot, uploaded resource or editor). Not a standalone portable control."
    if name.startswith(("ui.View.hover", "ui.View.is_hovered")):
        return "Mouse or trackpad feedback on desktop. Never require hover on iOS or Android."
    if name.startswith(("ui.View.describe", "ui.View.request_a11y")):
        return "Shared semantics; verify with VoiceOver on Apple, Narrator on Windows, AT-SPI on Linux and TalkBack on Android."
    if name in ("ui.Cmds.quit", "ui.Cmds.fullscreen"):
        return "Desktop window request. iOS and Android manage their own activity lifecycle and display."
    if name == "ui.Cmds.after":
        return "All five: foreground UI timer, not a background job. Do not depend on delivery while suspended."
    if name.startswith("ui.Wayland"):
        return "Linux Wayland only, not an X11 or cross-platform app API."
    if name.startswith(("ui.Window", "ui.Scene", "ui.Session", "ui.host_", "ui.Menu")):
        return "Low-level Blood host API, not a portable Hemo app callback. Hemo owns the window and scene."
    if name.startswith(("kit_", "ui.View.button", "ui.View.on_", "ui.View.toggle", "ui.View.action")):
        return "All five: use visible controls for touch on iOS/Android and pointer input on desktop. Allow at least 44 points."
    return ALL + ": shared API; platform preferences and native rendering can differ."
