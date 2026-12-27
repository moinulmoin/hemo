"""Decodes screenshots with zlib alone and checks that they show the app.

A screenshot passes when it decodes, has real colour variety (not a blank frame), is not black,
and carries the app's outgoing bubble colour where the newest message sits. Run this file
directly to check its own PNG handling: python3 tests/messages_shots.py
"""
import struct
import sys
import zlib

OUTGOING = (0x25, 0x63, 0xEB)
MAGIC = b"\x89PNG\r\n\x1a\n"


class ShotError(AssertionError):
    pass


def _unfilter(raw, width, height, bpp):
    stride = width * bpp
    rows = []
    prev = bytes(stride)
    at = 0
    for _ in range(height):
        kind = raw[at]
        at += 1
        line = bytearray(raw[at:at + stride])
        at += stride
        if kind == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 255
        elif kind == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 255
        elif kind == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 255
        elif kind == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa = abs(p - a)
                pb = abs(p - b)
                pc = abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        elif kind != 0:
            raise ShotError(f"bad PNG row filter {kind}")
        rows.append(line)
        prev = bytes(line)
    return rows


class Shot:
    """One decoded screenshot, kept as raw rows to stay small on phone-sized images."""

    def __init__(self, data):
        if not data.startswith(MAGIC):
            raise ShotError("not a PNG")
        at = len(MAGIC)
        header = None
        parts = []
        while at + 8 <= len(data):
            size, kind = struct.unpack(">I4s", data[at:at + 8])
            body = data[at + 8:at + 8 + size]
            at += 12 + size
            if kind == b"IHDR":
                header = struct.unpack(">IIBBBBB", body)
            elif kind == b"IDAT":
                parts.append(body)
            elif kind == b"IEND":
                break
        if header is None:
            raise ShotError("PNG has no header")
        width, height, depth, colour, _, _, interlace = header
        if depth != 8 or colour not in (2, 6) or interlace != 0:
            raise ShotError(f"unsupported PNG: depth {depth}, colour type {colour}, interlace {interlace}")
        self.width = width
        self.height = height
        self.bpp = 3 if colour == 2 else 4
        try:
            raw = zlib.decompress(b"".join(parts))
        except zlib.error as error:
            raise ShotError(f"PNG data does not inflate: {error}") from None
        if len(raw) != height * (width * self.bpp + 1):
            raise ShotError("PNG pixel data has the wrong size")
        self.rows = _unfilter(raw, width, height, self.bpp)

    def pixels(self, y, x0=0, x1=None, step=1):
        row = self.rows[y]
        bpp = self.bpp
        for x in range(x0, self.width if x1 is None else x1, step):
            at = x * bpp
            yield row[at], row[at + 1], row[at + 2]

    def colors(self, step=3):
        seen = set()
        for y in range(0, self.height, step):
            for colour in self.pixels(y, 0, None, step):
                seen.add(colour)
        return len(seen)

    def mean_luma(self, step=3):
        total = 0.0
        count = 0
        for y in range(0, self.height, step):
            for r, g, b in self.pixels(y, 0, None, step):
                total += 0.2126 * r + 0.7152 * g + 0.0722 * b
                count += 1
        return total / max(count, 1)

    def share(self, colour, y0=0.0, y1=1.0, tol=24, step=2):
        """Fraction of sampled pixels in rows y0..y1 whose channels all lie within tol."""
        r0, g0, b0 = colour
        lo = max(0, int(self.height * y0))
        hi = min(self.height, int(self.height * y1))
        hit = 0
        count = 0
        for y in range(lo, hi, step):
            for r, g, b in self.pixels(y, 0, None, step):
                count += 1
                if abs(r - r0) <= tol and abs(g - g0) <= tol and abs(b - b0) <= tol:
                    hit += 1
        return hit / max(count, 1)

    def bright_share(self, y0=0.0, y1=1.0, min_luma=170.0, step=2):
        """Fraction of sampled pixels in rows y0..y1 brighter than min_luma."""
        lo = max(0, int(self.height * y0))
        hi = min(self.height, int(self.height * y1))
        hit = 0
        count = 0
        for y in range(lo, hi, step):
            for r, g, b in self.pixels(y, 0, None, step):
                count += 1
                if 0.2126 * r + 0.7152 * g + 0.0722 * b >= min_luma:
                    hit += 1
        return hit / max(count, 1)

    def check(self, name, *, colours=24, luma=12.0, max_luma=None, bubbles=(), bright=None):
        """Asserts the shot shows the app; returns the decoded shot for more checks.

        bubbles: (minimum share, first row fraction, last row fraction) for the outgoing bubble
        colour. bright: (minimum share, first row fraction, last row fraction) for light pixels,
        used on iOS where the status bar text sits in the top band. max_luma caps the mean
        luminance for apps expected in a dark theme.
        """
        if self.width < 240 or self.height < 240:
            raise ShotError(f"{name}: screenshot is only {self.width}x{self.height}")
        seen = self.colors()
        if seen < colours:
            raise ShotError(f"{name}: blank or flat frame ({seen} distinct colours)")
        mean = self.mean_luma()
        if mean < luma:
            raise ShotError(f"{name}: black frame (mean luminance {mean:.1f})")
        if max_luma is not None and mean > max_luma:
            raise ShotError(f"{name}: expected a dark frame, got mean luminance {mean:.1f}")
        for share, y0, y1 in bubbles:
            got = self.share(OUTGOING, y0, y1)
            if got < share:
                raise ShotError(f"{name}: outgoing bubble covers {got:.3%} of rows {y0:.0%}-{y1:.0%}, expected at least {share:.1%}")
        if bright is not None:
            share, y0, y1 = bright
            got = self.bright_share(y0, y1)
            if got < share:
                raise ShotError(f"{name}: light pixels cover {got:.3%} of rows {y0:.0%}-{y1:.0%}, expected at least {share:.1%}")
        return self


def load(path):
    return Shot(path.read_bytes())


def _chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def encode(width, height, rows, colour=2):
    """Builds a PNG from raw 8-bit rows, using the row filter given as each row's last item."""
    bpp = 3 if colour == 2 else 4
    raw = bytearray()
    prev = None
    for row, kind in rows:
        stride = width * bpp
        line = bytearray(row)
        out = bytearray(stride)
        for i in range(stride):
            left = line[i - bpp] if i >= bpp else 0
            up = prev[i] if prev is not None else 0
            corner = prev[i - bpp] if prev is not None and i >= bpp else 0
            if kind == 1:
                out[i] = (line[i] - left) & 255
            elif kind == 2:
                out[i] = (line[i] - up) & 255
            elif kind == 3:
                out[i] = (line[i] - ((left + up) >> 1)) & 255
            elif kind == 4:
                p = left + up - corner
                pa = abs(p - left)
                pb = abs(p - up)
                pc = abs(p - corner)
                out[i] = (line[i] - (left if pa <= pb and pa <= pc else up if pb <= pc else corner)) & 255
            else:
                out[i] = line[i]
        raw += bytes([kind]) + out
        prev = line
    head = struct.pack(">IIBBBBB", width, height, 8, colour, 0, 0, 0)
    return MAGIC + _chunk(b"IHDR", head) + _chunk(b"IDAT", zlib.compress(bytes(raw))) + _chunk(b"IEND", b"")


def _self_test():
    width, height = 320, 320
    bpp = 3
    base = bytes((17, 19, 24)) * width
    # Each filter kind round-trips to the same pixels.
    rows = []
    for y in range(height):
        line = bytearray(base)
        for x in range(0, width, 4):
            line[x * bpp:x * bpp + 3] = bytes((y % 256, (x * 3) % 256, 200))
        rows.append((line, y % 5))
    decoded = Shot(encode(width, height, rows))
    for y in range(0, height, 7):
        expected = rows[y][0]
        for x in range(0, width, 5):
            got = next(decoded.pixels(y, x, x + 1))
            want = tuple(expected[x * bpp:x * bpp + 3])
            if got != want:
                raise ShotError(f"filter round-trip failed at {x},{y}: {got} != {want}")

    flat = bytes((17, 19, 24)) * width
    blank = Shot(encode(width, height, [(flat, 0)] * height))
    try:
        blank.check("blank")
    except ShotError:
        pass
    else:
        raise ShotError("blank frame passed")

    black = Shot(encode(width, height, [(bytes(width * 3), 0)] * height))
    try:
        black.check("black")
    except ShotError:
        pass
    else:
        raise ShotError("black frame passed")

    good_rows = []
    for y in range(height):
        line = bytearray(flat)
        if y > height * 0.6:
            for x in range(20, 300):
                line[x * bpp:x * bpp + 3] = bytes(OUTGOING)
        if y < 8:
            line[0:27] = bytes((240, 240, 240)) * 9
        good_rows.append((line, 0))
    good = Shot(encode(width, height, good_rows))
    good.check("good", colours=3, bubbles=((0.2, 0.5, 0.9),), bright=(0.001, 0.0, 0.05))
    try:
        good.check("good-no-bubble", colours=3, bubbles=((0.2, 0.0, 0.4),))
    except ShotError:
        pass
    else:
        raise ShotError("missing bubble colour passed")
    print("messages_shots self-test passed")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        _self_test()
    else:
        print("usage: tests/messages_shots.py --self-test")
        sys.exit(2)
