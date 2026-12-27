#!/usr/bin/env python3
"""Build bench/messages/dataset.json from examples/messages/data.blood.

The Hemo Messages app is the reference: every rival reads the same chats, lines,
timestamps, authors and rules parsed straight from its source so the four apps
show byte-identical content.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]


def graphemes(text):
    # data.blood's preview_of walks Blood graphemes; the dataset strings are BMP
    # text plus a few combining-free symbols, so code points match here.
    return list(text)


def preview_of(text, limit=38):
    g = graphemes(text)
    if len(g) > limit:
        return "".join(g[:limit]) + "…"
    return text


def text_functions(src):
    out = {}
    for name, body in re.findall(r"fn (\w+_text)\(\w+: u64\) -> str \{(.*?)\n\}", src, re.S):
        lines = re.findall(r'^\s*(?:if \w+ == \d+u64 \{ return )?"((?:[^"\\]|\\.)*)"(?: \})?\s*$', body, re.M)
        out[name] = lines
    return out


def main():
    src = (ROOT / "examples/messages/data.blood").read_text(encoding="utf-8")
    funcs = text_functions(src)
    fn_for = {0: "alex_text", 1: "eng_text", 2: "maya_text", 3: "design_text", 4: "tokyo_text",
              5: "sara_text", 6: "release_text", 7: "yuki_text", 8: "omar_text", 9: "book_text",
              10: "core_text", 11: "family_text"}
    ends = {}
    for cid, h, m in re.findall(r"if chat_id == (\d+)u64 \{ return \((\d+)u64, (\d+)u64\) \}", src):
        ends[int(cid)] = [int(h), int(m)]
    ends[11] = [19, 10]
    chats = []
    for m in re.finditer(r'chats\.push\(Chat \{ id: (\d+)u64, name: "([^"]*)", initials: "([^"]*)", accent: 0x([0-9a-f]+)u32, unread: (\d+)u64, time: "([^"]*)", count: (\d+)u64, preview: preview_of\(("[^"]*"|eng_text\(9999u64\))\) \}\)', src):
        cid = int(m.group(1))
        raw = m.group(8)
        if raw == "eng_text(9999u64)":
            lines = funcs["eng_text"]
            text = lines[9999 % len(lines)]
        else:
            text = raw[1:-1]
        chats.append({
            "id": cid,
            "name": m.group(2),
            "initials": m.group(3),
            "accent": "#" + m.group(4),
            "unread": int(m.group(5)),
            "time": m.group(6),
            "count": int(m.group(7)),
            "preview": preview_of(text),
            "end": ends[cid],
            "lines": funcs[fn_for[cid]],
        })
    assert len(chats) == 12, len(chats)
    data = {
        "rules": {
            "fromMeModulo": 3,
            "groupAuthors": ["Alex", "Maya", "Yuki", "Omar", "Sara"],
            "directAuthors": {"0": "Alex", "2": "Maya", "5": "Sara", "7": "Yuki", "8": "Omar"},
            "longThreshold": 200,
            "longStepMinutes": 2,
            "shortStepMinutes": 4,
            "previewGraphemes": 38,
            "sendPreviewGraphemes": 42,
            "firstSentId": 20000,
            "rowBase": 43,
            "rowLine": 20,
            "glyphWidth": 6.8,
            "bubbleInnerMax": 452,
        },
        "chats": chats,
    }
    out = ROOT / "bench/messages/dataset.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out} ({len(chats)} chats, {sum(len(c['lines']) for c in chats)} lines)")


if __name__ == "__main__":
    main()
