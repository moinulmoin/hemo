import json
import re


HEADER = re.compile(r'^(?:pub )?fn draw\(\w+: State, (\w+): Env, mut v: ui\.View<Msg>\) \{$', re.M)
LABEL = re.compile(r'^[ \t]*(?:v\.(?:text|button)\(|kit_button\(mut v, )"[\w-]+", ("[^"\\$\r\n]*"),')
GAP = re.compile(r'^[ \t]*v\.(?:row|col|scroll)\("[\w-]+", ui\.Box \{ gap: ((?:0|[1-9]\d{0,3})\.0)(?=,| \})', re.ASCII)


def sites(source):
    match = HEADER.search(source)
    if not match or any(token in source for token in ('"""', '/*', '`')):
        return
    offset = match.end()
    depth = 1
    for line in source[offset:].splitlines(keepends=True):
        literal = LABEL.match(line) or GAP.match(line)
        if literal:
            yield offset + literal.start(1), offset + literal.end(1), match[1]
        rest = re.sub(r'"(?:[^"\\\n]|\\.)*"|//.*', '', line)
        if '"' in rest or "'" in rest:
            return
        for char in rest:
            depth += (char == "{") - (char == "}")
            if not depth:
                return
        offset += len(line)


def instrument(source):
    parts = []
    previous = 0
    for index, (start, end, env) in enumerate(sites(source), 1):
        value = source[start:end]
        field = 'text.clone()' if value.startswith('"') else 'number.to_f32()'
        parts.extend([source[previous:start],
                      f'if {env}.oneg_preview.index == {index} {{ {env}.oneg_preview.{field} }} else {{ {value} }}'])
        previous = end
    return ''.join(parts) + source[previous:]


def preview(old, new):
    for index, ((a, b, _), (c, d, _)) in enumerate(zip(sites(old), sites(new)), 1):
        if a != c or old[:a] != new[:c]:
            return None
        if old[a:b] == new[c:d]:
            continue
        if old[b:] != new[d:]:
            return None
        value = new[c:d]
        text = value.startswith('"')
        return json.dumps(dict(index=index, text=value[1:-1] if text else "",
                               number=0 if text else int(value[:-2])), ensure_ascii=False)
    return None
