import base64
import json
import os
from pathlib import Path
import secrets
import struct
import subprocess
import tempfile
import time
import zlib


def decode_png_rgb(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    pos = 8
    raw = bytearray()
    width = height = bit_depth = color_type = 0
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            width, height, bit_depth, color_type = struct.unpack(">IIBB", chunk[:10])
        elif kind == b"IDAT":
            raw.extend(chunk)
        elif kind == b"IEND":
            break
    if bit_depth != 8 or color_type not in (2, 6):
        raise ValueError(f"unsupported PNG format: depth={bit_depth} type={color_type}")
    bpp = 4 if color_type == 6 else 3
    stride = width * bpp
    buf = zlib.decompress(bytes(raw))
    rows = []
    i = 0
    prev = bytearray(stride)
    for _ in range(height):
        filt = buf[i]
        i += 1
        row = bytearray(buf[i:i + stride])
        i += stride
        if filt == 1:
            for x in range(bpp, stride):
                row[x] = (row[x] + row[x - bpp]) & 0xFF
        elif filt == 2:
            for x in range(stride):
                row[x] = (row[x] + prev[x]) & 0xFF
        elif filt == 3:
            for x in range(stride):
                left = row[x - bpp] if x >= bpp else 0
                row[x] = (row[x] + ((left + prev[x]) >> 1)) & 0xFF
        elif filt == 4:
            for x in range(stride):
                a = row[x - bpp] if x >= bpp else 0
                b = prev[x]
                c = prev[x - bpp] if x >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                row[x] = (row[x] + pr) & 0xFF
        rows.append(row)
        prev = row
    return width, height, bpp, rows


def sample_rgb(png_bytes, fx, fy):
    w, h, bpp, rows = decode_png_rgb(png_bytes)
    x = min(w - 1, max(0, int(w * fx)))
    y = min(h - 1, max(0, int(h * fy)))
    row = rows[y]
    return w, h, (row[x * bpp], row[x * bpp + 1], row[x * bpp + 2])


def resize_window(pid, width, height):
    swift = """
import ApplicationServices
import Foundation
let args = CommandLine.arguments
guard args.count >= 4, let pid = Int32(args[1]), let w = Double(args[2]), let h = Double(args[3]) else { exit(2) }
let app = AXUIElementCreateApplication(pid)
var windowsRef: CFTypeRef?
let err = AXUIElementCopyAttributeValue(app, kAXWindowsAttribute as CFString, &windowsRef)
guard err == .success, let windows = windowsRef as? [AXUIElement], let win = windows.first else {
    fputs("AX windows error: \\(err.rawValue)\\n", stderr)
    exit(1)
}
var size = CGSize(width: w, height: h)
guard let val = AXValueCreate(.cgSize, &size),
      AXUIElementSetAttributeValue(win, kAXSizeAttribute as CFString, val) == .success else {
    fputs("AX set size failed\\n", stderr)
    exit(1)
}
"""
    res = subprocess.run(["swift", "-", str(pid), str(width), str(height)],
                         input=swift, text=True, capture_output=True)
    return res.returncode == 0, res.stderr.strip()


def fullscreen_window(pid):
    swift = """
import ApplicationServices
import Foundation
let args = CommandLine.arguments
guard args.count >= 2, let pid = Int32(args[1]) else { exit(2) }
let app = AXUIElementCreateApplication(pid)
var windowsRef: CFTypeRef?
let err = AXUIElementCopyAttributeValue(app, kAXWindowsAttribute as CFString, &windowsRef)
guard err == .success, let windows = windowsRef as? [AXUIElement], let win = windows.first else {
    fputs("AX windows error: \\(err.rawValue)\\n", stderr)
    exit(1)
}
guard AXUIElementSetAttributeValue(win, "AXFullScreen" as CFString, kCFBooleanTrue) == .success else {
    fputs("AX set fullscreen failed\\n", stderr)
    exit(1)
}
"""
    res = subprocess.run(["swift", "-", str(pid)],
                         input=swift, text=True, capture_output=True)
    return res.returncode == 0, res.stderr.strip()


def main():
    root = Path(__file__).resolve().parents[1]
    slug = (root / "tools/name").read_text().strip()
    exe = root / f".{slug}/macos/dev/notes/Notes.app/Contents/MacOS/Notes"
    if not exe.is_file():
        raise SystemExit(f"Build macos dev first: {exe}")
    token = secrets.token_hex(32)
    with tempfile.TemporaryDirectory() as files_dir:
        env = dict(os.environ, APP_AGENT_TOKEN=token, APP_FILES_DIR=files_dir)
        proc = subprocess.Popen([str(exe)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            def send(q):
                req = Path(files_dir) / "request"
                resp = Path(files_dir) / "response"
                tmp = Path(files_dir) / "posting"
                tmp.write_text(json.dumps(dict(q, token=token)))
                tmp.replace(req)
                deadline = time.monotonic() + 15
                while not resp.exists():
                    if time.monotonic() > deadline or proc.poll() is not None:
                        raise TimeoutError(f"timeout on {q}")
                    time.sleep(0.005)
                data = json.loads(resp.read_text())
                resp.unlink()
                return data

            deadline = time.monotonic() + 15
            frame = None
            while time.monotonic() < deadline:
                try:
                    frame = send({"op": "see"})
                    if frame.get("nodes"):
                        break
                except Exception:
                    pass
                time.sleep(0.05)
            assert frame and frame.get("nodes"), "Notes did not become ready"
            time.sleep(0.25)

            # 1. Verify Retina screenshot dimensions (if Screen Recording available)
            def shot():
                r = send({"op": "shot"})
                if "png" not in r:
                    return None
                return base64.b64decode(r["png"])

            light_png = shot()
            if light_png is None:
                print("SKIP: ScreenCaptureKit unavailable on this runner")
                return

            w, h, light_rgb = sample_rgb(light_png, 0.7, 0.5)
            scale_out = subprocess.run(
                ["swift", "-e", "import AppKit; print(NSScreen.main?.backingScaleFactor ?? 1.0)"],
                capture_output=True, text=True,
            )
            scale = float(scale_out.stdout.strip()) if scale_out.returncode == 0 and scale_out.stdout.strip() else 1.0
            min_w = int(820 * scale)
            min_h = int(580 * scale)
            print(f"Initial: {w}x{h} (expected >= {min_w}x{min_h} at {scale}x), editor_center_rgb={light_rgb}")
            if w < min_w or h < min_h:
                raise AssertionError(f"unexpected screenshot size: {w}x{h} (expected >= {min_w}x{min_h} at {scale}x)")

            # 2. Theme toggle while idle (NO extra see() wake before shot!)
            theme = next(n for n in frame["nodes"] if n["id"] == "theme")
            send({"op": "tap", "uid": theme["uid"], "x": theme["x"], "y": theme["y"]})
            time.sleep(0.35)
            dark_png = shot()
            dw, dh, dark_rgb = sample_rgb(dark_png, 0.7, 0.5)
            print(f"After theme toggle (no extra wake): {dw}x{dh}, editor_center_rgb={dark_rgb}")
            light_luma = sum(light_rgb) / 3
            dark_luma = sum(dark_rgb) / 3
            if abs(light_luma - dark_luma) < 100:
                raise AssertionError(
                    f"Editor background stayed stale after theme toggle: light={light_rgb} dark={dark_rgb}"
                )
            print("PASS: macOS theme toggle stays in sync without extra wake")

            # 3. Resize across compact breakpoint (820x580 -> 500x480) while idle (NO extra see()!)
            ed = next(n for n in frame["nodes"] if n["id"] == "text")
            send({"op": "tap", "uid": ed["uid"], "x": ed["x"], "y": ed["y"]})
            send({"op": "type", "uid": ed["uid"], "text": "Resize sync check"})
            time.sleep(0.2)
            ok, err = resize_window(proc.pid, 500, 480)
            if not ok:
                print(f"SKIP: compact resize check unavailable ({err})")
            else:
                time.sleep(0.45)
                compact_png = shot()
                cw, ch, _ = sample_rgb(compact_png, 0.5, 0.5)
                _, _, left_rgb = sample_rgb(compact_png, 0.25, 0.85)
                _, _, right_rgb = sample_rgb(compact_png, 0.85, 0.85)
                diff = sum(abs(a - b) for a, b in zip(left_rgb, right_rgb))
                print(f"After compact resize {cw}x{ch} (no extra wake): left={left_rgb} right={right_rgb} diff={diff}")
                if diff > 15:
                    raise AssertionError(
                        f"Stale NSTextView overlapped compact view after resize: left={left_rgb} right={right_rgb}"
                    )
                print("PASS: macOS compact resize stays in sync without extra wake")

            # 4. Full screen must drop the safe top inset to a real 0 (no 28 pt gap)
            resized_back, resize_err = resize_window(proc.pid, 820, 580)
            if not resized_back:
                print(f"SKIP: full screen check unavailable (regular resize failed: {resize_err})")
            else:
                time.sleep(1.0)
                windowed = send({"op": "see"})
                new_windowed = next((n for n in windowed["nodes"] if n["id"] == "new"), None)
                if new_windowed is None:
                    print("SKIP: full screen check unavailable (sidebar control not visible)")
                else:
                    ok, err = fullscreen_window(proc.pid)
                    if not ok:
                        print(f"SKIP: full screen check unavailable ({err})")
                    else:
                        time.sleep(2.5)
                        fs = send({"op": "see"})
                        new_fs = next((n for n in fs["nodes"] if n["id"] == "new"), None)
                        if new_fs is None:
                            raise AssertionError("sidebar control disappeared in full screen")
                        dropped = new_windowed["y"] - new_fs["y"]
                        print(f"After full screen: y windowed={new_windowed['y']:.1f} fullscreen={new_fs['y']:.1f} dropped={dropped:.1f}")
                        if dropped < 8.0:
                            raise AssertionError(
                                f"Sidebar title bar inset was not removed in full screen: dropped only {dropped:.1f} pt"
                            )
                        print("PASS: macOS full screen drops the sidebar title bar inset to the base edge")
        finally:
            proc.kill()
            proc.wait(timeout=5)


if __name__ == "__main__":
    main()
