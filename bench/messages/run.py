#!/usr/bin/env python3
"""Messages benchmark runner for ONeg, Electron, Tauri and Flutter.

See bench/messages/SPEC.md and bench/messages/README.md for the methodology.
Python 3.11+, stdlib + psutil; mss is optional (platform screenshot fallbacks).
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import datetime as _dt
import json
import math
import os
import platform as _platform
import re
import select
import shutil
import signal
import socket
import statistics
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional

try:
    import psutil
except ImportError as exc:  # pragma: no cover - dependency check
    sys.stderr.write("run.py requires psutil: python3 -m pip install psutil\n")
    raise SystemExit(2) from exc

RUNNER_VERSION = "1.0.0"
MB = 1_000_000.0

def content_size(platform: str) -> tuple[int, int]:
    """Default client size the Messages apps launch with on this platform."""
    return (820, 580) if platform == "macos" else (900, 600)


def layout(platform: str) -> dict[str, Any]:
    """Client-relative geometry of the shared Messages UI (see SPEC.md)."""
    w, h = content_size(platform)
    side_top = 30 if platform == "macos" else 14
    view_h = h - 64 - 60 - 2
    header_top = 65
    timeline_bottom = header_top + view_h
    row_tops: list[float] = []
    row_centers: list[tuple[float, float]] = []
    y = float(side_top + 34 + 10 + 38 + 10)
    for unread in (0, 3, 1, 0, 2, 0, 0, 0, 0, 0, 0, 0):
        row_h = 56.0 if unread > 0 else 55.0
        row_tops.append(y)
        row_centers.append((150.0, y + row_h / 2.0))
        y += row_h + 4.0
    input_x = 315.0
    input_w = (w - 14 - 72 - 10) - input_x
    return {
        "w": w,
        "h": h,
        "side_top": side_top,
        "search": (150.0, side_top + 34 + 10 + 19.0),
        "row_tops": row_tops,
        "row_centers": row_centers,
        "sidebar_crop": (8, 8, 284, 172),
        "title_crop": (361, 14, 180, 20),
        "subtitle_crop": (361, 34, 180, 18),
        "header_top": header_top,
        "timeline_bottom": timeline_bottom,
        "view_h": view_h,
        "thread_rect": (316, 80, (w - 16) - 316, (timeline_bottom - 16) - 80),
        "thread_center": (301.0 + (w - 301) / 2.0, header_top + view_h / 2.0),
        "composer_rect": (int(input_x), h - 50, int(input_w), 40),
        "composer_input": (input_x + input_w / 2.0, h - 30.0),
        "send_button": (w - 14 - 36.0, h - 30.0),
        "top_button": (w - 16 - 58 - 10 - 23.0, 32.0),
        "latest_button": (w - 16 - 29.0, 32.0),
    }


CONTENT_W, CONTENT_H = content_size("linux")
SIDEBAR_CROP = (8, 8, 284, 172)

BG_RGB = (0x11, 0x13, 0x18)  # #111318
RAIL_RGB = (0x17, 0x1A, 0x21)  # #171a21
SURFACE_RGB = (0x1E, 0x22, 0x2B)  # #1e222b
SELECTED_RGB = (0x23, 0x2A, 0x3B)  # #232a3b

FIRST_FRAME_BASELINE_DIFF = 0.5
SIDEBAR_RANGE_MIN = 12.0
OPEN_DIFF_THRESHOLD = 2.0
SCROLL_DIFF_THRESHOLD = 1.0
SCROLL_CAPTURE_TARGET_HZ = 60.0
SCROLL_APPROX_HZ = 55.0
BLANK_RANGE_MAX = 3
BLANK_MEAN_TOL = 12.0
BLANK_BAND_MIN_PCT = 20.0
THREAD_RANGE_MIN = 8.0
SETTLE_DIFF = 1.0
SCROLL_TARGET_PX_PER_STEP = 200.0
SCROLL_SETTLE_TARGET_MS = 80.0

FIRST_FRAME_TIMEOUT = 30.0
OPEN_TIMEOUT = 6.0
SEND_TIMEOUT = 3.0
OPEN_IDENTITY_TIMEOUT = 2.0
OPEN_TITLE_WIDTH_RATIO_MIN = 1.10
OPEN_SUBTITLE_WIDTH_RATIO_MIN = 1.15

ALL_APPS = ["oneg", "electron", "tauri", "flutter"]
PLATFORMS = ["linux", "macos", "windows"]

SUMMARY_METRICS = [
    "launch_to_first_frame_ms",
    "launch_memory_mb",
    "open_10k_chat_ms",
    "peak_memory_mb",
    "idle_cpu_pct",
    "scroll_fps",
    "scroll_blank_pct",
    "download_size_mb",
    "unpacked_bytes",
]

# Metrics produced by a launch/run itself. App sizes are measured before any
# launch and must never turn a failed launch into a partial run.
RUN_METRICS = [
    "launch_to_first_frame_ms",
    "launch_memory_mb",
    "open_10k_chat_ms",
    "peak_memory_mb",
    "idle_cpu_pct",
    "scroll_fps",
    "scroll_blank_pct",
]

SOFTWARE_GPU_RE = re.compile(
    r"llvmpipe|lavapipe|softpipe|swiftshader|swrast|software rasterizer|"
    r"microsoft basic render|basic display adapter|\bwarp\b|virgl|"
    r"apple paravirtual|paravirtual device",
    re.I,
)


class MetricError(RuntimeError):
    pass


class BuildError(RuntimeError):
    pass


class CuaDriverError(MetricError):
    def __init__(
        self,
        message: str,
        code: Optional[str] = None,
        details: Optional[dict[str, Any]] = None,
    ):
        super().__init__(message)
        self.code = code
        self.details = details or {}


class PidProc:
    """Minimal Popen-compatible wrapper for a process launched by cua-driver."""

    def __init__(self, pid: int):
        self.pid = int(pid)
        self.returncode: Optional[int] = None

    def poll(self) -> Optional[int]:
        try:
            proc = psutil.Process(self.pid)
            if proc.status() == psutil.STATUS_ZOMBIE or not proc.is_running():
                self.returncode = 0 if self.returncode is None else self.returncode
                return self.returncode
            return None
        except Exception:
            self.returncode = 0 if self.returncode is None else self.returncode
            return self.returncode

    def wait(self, timeout: Optional[float] = None) -> int:
        deadline = time.time() + timeout if timeout is not None else None
        while self.poll() is None:
            if deadline is not None and time.time() > deadline:
                raise subprocess.TimeoutExpired(str(self.pid), timeout or 0.0)
            time.sleep(0.05)
        return int(self.returncode or 0)


@dataclass
class CuaToolResult:
    name: str
    started: float
    delivered: float
    driver_delay_ms: float
    structured: dict[str, Any]
    texts: list[str]

    @property
    def effect(self) -> Optional[str]:
        value = self.structured.get("effect")
        return str(value) if value is not None else None

    @property
    def route(self) -> Optional[str]:
        value = self.structured.get("route")
        return str(value) if value is not None else None

    @property
    def delivery_mode(self) -> Optional[str]:
        delivery = self.structured.get("delivery")
        if isinstance(delivery, dict):
            mode = delivery.get("mode")
            if mode is not None:
                return str(mode)
        mode = self.structured.get("delivery_mode")
        return str(mode) if mode is not None else None

    @property
    def summary(self) -> str:
        summary = self.structured.get("summary")
        if summary:
            return str(summary)
        for text in self.texts:
            if text:
                return text
        return ""


class CuaDriverClient:
    """Persistent stdio MCP client for the installed cua-driver.

    One process serves all calls so a 60 Hz input loop pays a JSON-RPC
    round-trip instead of a fresh CLI process per action. Each call is timed
    from before the request is written to after the driver replies; the reply
    is the delivery acknowledgement, so the caller can start its timer there
    and record the driver delay separately.
    """

    def __init__(
        self,
        bin_path: str,
        session: str,
        socket_path: Optional[str] = None,
        log_path: Optional[Path] = None,
    ):
        resolved = shutil.which(bin_path)
        if not resolved:
            candidate = Path(bin_path).expanduser()
            if candidate.exists():
                resolved = str(candidate)
        if not resolved and bin_path == "cua-driver":
            for candidate in (
                Path.home() / ".local/bin/cua-driver",
                Path("/Applications/CuaDriver.app/Contents/MacOS/cua-driver"),
            ):
                if candidate.exists():
                    resolved = str(candidate)
                    break
        if not resolved:
            raise MetricError(
                f"cua-driver executable not found: {bin_path} (install from https://cua.ai/driver/install.sh)"
            )
        self.bin = resolved
        self.session = session
        self._log_fd = None
        stderr_target: Any = subprocess.DEVNULL
        if log_path is not None:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            self._log_fd = open(log_path, "a")
            stderr_target = self._log_fd
        cmd = [self.bin, "mcp", "--legacy-mcp"]
        if socket_path:
            cmd += ["--socket", socket_path]
        self._next_id = 0
        self.proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stderr_target,
            text=True,
            bufsize=1,
        )
        self._request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "messages-benchmark-runner", "version": RUNNER_VERSION},
            },
            timeout=15.0,
        )
        self._notify("notifications/initialized", {})

    def _write(self, payload: dict[str, Any]) -> None:
        if self.proc.stdin is None:
            raise CuaDriverError("cua-driver MCP stdin is closed")
        try:
            self.proc.stdin.write(json.dumps(payload) + "\n")
            self.proc.stdin.flush()
        except Exception as exc:
            raise CuaDriverError(f"cua-driver MCP write failed: {exc}") from exc

    def _notify(self, method: str, params: dict[str, Any]) -> None:
        self._write({"jsonrpc": "2.0", "method": method, "params": params})

    def _read_response(self, req_id: int, timeout: float) -> dict[str, Any]:
        if self.proc.stdout is None:
            raise CuaDriverError("cua-driver MCP stdout is closed")
        deadline = time.perf_counter() + timeout
        while True:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                raise CuaDriverError(f"cua-driver MCP timed out after {timeout:.1f}s")
            try:
                ready, _, _ = select.select([self.proc.stdout], [], [], remaining)
            except Exception as exc:
                raise CuaDriverError(f"cua-driver MCP select failed: {exc}") from exc
            if not ready:
                continue
            line = self.proc.stdout.readline()
            if not line:
                code = self.proc.poll()
                raise CuaDriverError(f"cua-driver MCP exited (code {code})")
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if message.get("id") == req_id:
                return message

    def _request(self, method: str, params: dict[str, Any], timeout: float) -> dict[str, Any]:
        self._next_id += 1
        req_id = self._next_id
        self._write({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params})
        message = self._read_response(req_id, timeout)
        if "error" in message:
            error = message["error"]
            if isinstance(error, dict):
                raise CuaDriverError(
                    f"cua-driver {method} failed: {error.get('message') or error}",
                    code=str(error.get("code")) if error.get("code") is not None else None,
                    details=error,
                )
            raise CuaDriverError(f"cua-driver {method} failed: {error}")
        return message.get("result") or {}

    def call(self, tool: str, args: Optional[dict[str, Any]] = None, timeout: float = 15.0) -> CuaToolResult:
        payload = dict(args or {})
        payload.setdefault("session", self.session)
        started = time.perf_counter()
        result = self._request("tools/call", {"name": tool, "arguments": payload}, timeout)
        delivered = time.perf_counter()
        texts: list[str] = []
        for item in result.get("content") or []:
            if isinstance(item, dict) and item.get("type") == "text":
                text = item.get("text")
                if text:
                    texts.append(str(text))
        structured = result.get("structuredContent")
        if not isinstance(structured, dict):
            structured = {}
            for text in texts:
                stripped = text.strip()
                if stripped.startswith("{") and stripped.endswith("}"):
                    try:
                        parsed = json.loads(stripped)
                        if isinstance(parsed, dict):
                            structured = parsed
                            break
                    except json.JSONDecodeError:
                        pass
        out = CuaToolResult(
            name=tool,
            started=started,
            delivered=delivered,
            driver_delay_ms=(delivered - started) * 1000.0,
            structured=structured,
            texts=texts,
        )
        is_error = bool(result.get("isError"))
        refused = out.effect == "refused" or structured.get("ok") is False
        if is_error or refused:
            code = structured.get("code") or structured.get("error_code")
            summary = out.summary or "; ".join(texts) or f"{tool} failed"
            raise CuaDriverError(
                f"cua-driver {tool} refused: {code or 'error'}: {summary}",
                code=str(code) if code is not None else None,
                details={"structured": structured, "texts": texts, "tool": tool},
            )
        return out

    def close(self) -> None:
        try:
            self.call("end_session", {"session": self.session}, timeout=3.0)
        except Exception:
            pass
        try:
            if self.proc.stdin is not None:
                self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=2.0)
        except Exception:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=1.0)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        if self._log_fd is not None:
            try:
                self._log_fd.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Small utilities


def run_cmd(argv: list[str], timeout: float = 5.0) -> subprocess.CompletedProcess:
    return subprocess.run(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        errors="replace",
    )


def sleep_until(deadline: float) -> None:
    while True:
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            return
        time.sleep(min(remaining, 0.05))


def read_file_tail(path: Path, max_chars: int = 800) -> str:
    try:
        data = path.read_text(errors="replace")
    except OSError:
        return ""
    data = data.strip()
    return data[-max_chars:]


def safe_float(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and math.isfinite(value):
        return float(value)
    return None


# ---------------------------------------------------------------------------
# Raw screen frames (BGRA or RGB), pixel checks, PNG writer


@dataclass
class Frame:
    width: int
    height: int
    raw: Any  # bytes / bytearray / memoryview
    stride: int = 4
    order: str = "BGRA"  # "BGRA" (4 bytes) or "RGB" (3 bytes)

    def offsets(self) -> tuple[int, int, int]:
        if self.stride == 4:
            return (2, 1, 0)  # B G R A
        return (0, 1, 2)  # R G B

    def crop(self, x: int, y: int, w: int, h: int) -> "Frame":
        x = max(0, min(int(x), self.width))
        y = max(0, min(int(y), self.height))
        w = max(1, min(int(w), self.width - x))
        h = max(1, min(int(h), self.height - y))
        row_bytes = w * self.stride
        out = bytearray(row_bytes * h)
        raw = self.raw
        for yy in range(h):
            src = ((y + yy) * self.width + x) * self.stride
            out[yy * row_bytes : (yy + 1) * row_bytes] = raw[src : src + row_bytes]
        return Frame(w, h, bytes(out), self.stride, self.order)


def mean_abs_diff(a: Frame, b: Frame, step: int = 8) -> float:
    """Mean absolute RGB difference on a subsampled grid (0..255)."""
    if a.width != b.width or a.height != b.height:
        return 255.0
    ra, rb = a.raw, b.raw
    sa, sb = a.stride, b.stride
    w, h = a.width, a.height
    total = 0
    n = 0
    for y in range(0, h, step):
        base_a = y * w * sa
        base_b = y * w * sb
        for x in range(0, w, step):
            ia = base_a + x * sa
            ib = base_b + x * sb
            total += (
                abs(ra[ia] - rb[ib])
                + abs(ra[ia + 1] - rb[ib + 1])
                + abs(ra[ia + 2] - rb[ib + 2])
            )
            n += 3
    return total / n if n else 0.0


def frame_range_rgb(frame: Frame, step: int = 4) -> float:
    """Largest per-channel range (max-min) over a subsampled grid."""
    ro, go, bo = frame.offsets()
    raw = frame.raw
    stride = frame.stride
    w, h = frame.width, frame.height
    lo = [255, 255, 255]
    hi = [0, 0, 0]
    for y in range(0, h, step):
        base = y * w * stride
        for x in range(0, w, step):
            i = base + x * stride
            r = raw[i + ro]
            g = raw[i + go]
            b = raw[i + bo]
            if r < lo[0]:
                lo[0] = r
            if r > hi[0]:
                hi[0] = r
            if g < lo[1]:
                lo[1] = g
            if g > hi[1]:
                hi[1] = g
            if b < lo[2]:
                lo[2] = b
            if b > hi[2]:
                hi[2] = b
    return float(max(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]))


def frame_mean_rgb(frame: Frame, step: int = 8) -> tuple[float, float, float]:
    ro, go, bo = frame.offsets()
    raw = frame.raw
    stride = frame.stride
    w, h = frame.width, frame.height
    sr = sg = sb = 0
    n = 0
    for y in range(0, h, step):
        base = y * w * stride
        for x in range(0, w, step):
            i = base + x * stride
            sr += raw[i + ro]
            sg += raw[i + go]
            sb += raw[i + bo]
            n += 1
    if not n:
        return (0.0, 0.0, 0.0)
    return (sr / n, sg / n, sb / n)


def is_blank_background(frame: Frame, step: int = 8) -> bool:
    """True when the crop is a single uniform colour matching #111318."""
    if frame_range_rgb(frame, step=step) > BLANK_RANGE_MAX:
        return False
    mr, mg, mb = frame_mean_rgb(frame, step=step)
    return (
        abs(mr - BG_RGB[0]) <= BLANK_MEAN_TOL
        and abs(mg - BG_RGB[1]) <= BLANK_MEAN_TOL
        and abs(mb - BG_RGB[2]) <= BLANK_MEAN_TOL
    )


def blank_band_pct(frame: Frame, row_step: int = 4, col_step: int = 8) -> float:
    """Longest contiguous band of unpainted background rows, as % of crop height.

    A row counts as background when at least 90% of its sampled pixels are within
    BLANK_MEAN_TOL of #111318 on every channel. Partial holes (e.g. a half-empty
    pane) therefore count, unlike the whole-pane uniformity test."""
    ro, go, bo = frame.offsets()
    raw = frame.raw
    stride = frame.stride
    w, h = frame.width, frame.height
    bg = BG_RGB
    tol = BLANK_MEAN_TOL
    rows_total = 0
    run = 0
    best = 0
    for y in range(0, h, row_step):
        rows_total += 1
        base = y * w * stride
        n = 0
        bg_n = 0
        for x in range(0, w, col_step):
            i = base + x * stride
            n += 1
            if (
                abs(raw[i + ro] - bg[0]) <= tol
                and abs(raw[i + go] - bg[1]) <= tol
                and abs(raw[i + bo] - bg[2]) <= tol
            ):
                bg_n += 1
        if n and bg_n >= n * 0.9:
            run += 1
            if run > best:
                best = run
        else:
            run = 0
    if rows_total == 0:
        return 0.0
    return best / rows_total * 100.0


def is_blank_frame(frame: Frame) -> bool:
    """True when a contiguous unpainted background band covers >= 20% of the crop."""
    return blank_band_pct(frame) >= BLANK_BAND_MIN_PCT


def row_profile(frame: Frame, col_step: int = 4) -> list[float]:
    """Mean luminance per row, used to estimate scroll distance between frames."""
    ro, go, bo = frame.offsets()
    raw = frame.raw
    stride = frame.stride
    w, h = frame.width, frame.height
    prof: list[float] = []
    for y in range(h):
        base = y * w * stride
        total = 0
        n = 0
        for x in range(0, w, col_step):
            i = base + x * stride
            total += raw[i + ro] + raw[i + go] + raw[i + bo]
            n += 1
        prof.append(total / (n * 3.0) if n else 0.0)
    return prof


def estimate_vertical_shift(
    a: list[float], b: list[float], max_shift: int = 300
) -> tuple[int, float]:
    """Find s >= 0 minimising sum |a[y+s] - b[y]| (content moved up by s rows)."""
    h = min(len(a), len(b))
    limit = min(max_shift, max(0, h - 60))
    best_s = 0
    best_err: Optional[float] = None
    for s in range(0, limit + 1):
        n = h - s
        total = 0.0
        count = 0
        for y in range(0, n, 2):
            total += abs(a[y + s] - b[y])
            count += 1
        if count == 0:
            break
        err = total / count
        if best_err is None or err < best_err:
            best_err = err
            best_s = s
    return best_s, (best_err if best_err is not None else 0.0)


def frame_to_rgb_bytes(frame: Frame) -> bytes:
    if frame.stride == 3 and frame.order == "RGB":
        return bytes(frame.raw)
    ro, go, bo = frame.offsets()
    raw = frame.raw
    stride = frame.stride
    n = frame.width * frame.height
    out = bytearray(n * 3)
    if stride == 4:
        for i in range(n):
            j = i * 4
            k = i * 3
            out[k] = raw[j + ro]
            out[k + 1] = raw[j + go]
            out[k + 2] = raw[j + bo]
    else:
        for i in range(n):
            j = i * 3
            out[j] = raw[j + ro]
            out[j + 1] = raw[j + go]
            out[j + 2] = raw[j + bo]
    return bytes(out)


def write_png(path: Path, frame: Frame) -> None:
    """Minimal dependency-free RGB PNG writer (filter 0)."""
    w, h = frame.width, frame.height
    rgb = frame_to_rgb_bytes(frame)
    rows = bytearray()
    row_len = w * 3
    for y in range(h):
        rows.append(0)
        rows.extend(rgb[y * row_len : (y + 1) * row_len])

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(rows), 6))
    png += chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


# ---------------------------------------------------------------------------
# Screenshot backends


class ScreenshotBackend:
    def __init__(self, platform: str):
        self.platform = platform
        self.scale = 1.0
        self.origin_x = 0.0
        self.origin_y = 0.0
        self.backend = "unavailable"
        self._mss = None
        self._screen_size: Optional[tuple[int, int]] = None
        try:
            import mss  # type: ignore

            self._mss = mss.MSS()
            self.backend = "mss"
            # mss on macOS captures with kCGWindowImageNominalResolution (1x
            # points), so frames and row profiles are already in logical points.
            self.scale = 1.0
            mon = self._mss.monitors[0]
            self.origin_x = float(mon.get("left", 0)) / self.scale
            self.origin_y = float(mon.get("top", 0)) / self.scale
            return
        except Exception:
            self._mss = None
        if platform == "macos":
            raise MetricError(
                "mss is required on macOS for screenshots (install psutil mss "
                "pyobjc-framework-Quartz); the screencapture fallback is not used"
            )
        # Fallbacks when mss is not installed/usable.
        if platform == "linux":
            if shutil.which("import"):
                self.backend = "imagemagick-import"
            else:
                self.backend = "unavailable"
        elif platform == "macos":
            if shutil.which("screencapture"):
                self.backend = "screencapture-bmp"
                logical = macos_logical_screen()
                if logical:
                    self._logical_screen = logical
                else:
                    self._logical_screen = None
                self.scale = 1.0
        elif platform == "windows":
            self.backend = "gdi-bitblt"

    def refresh_display(self) -> None:
        if self.platform != "macos":
            return
        try:
            import mss  # type: ignore

            self._mss = mss.MSS()
            self.backend = "mss"
            self.scale = 1.0
            mon = self._mss.monitors[0]
            self.origin_x = float(mon.get("left", 0)) / self.scale
            self.origin_y = float(mon.get("top", 0)) / self.scale
        except Exception:
            pass

    def grab(self, x: float, y: float, w: float, h: float) -> Frame:
        if self._mss is not None:
            left = int(round(x * self.scale))
            top = int(round(y * self.scale))
            width = max(1, int(round(w * self.scale)))
            height = max(1, int(round(h * self.scale)))
            shot = self._mss.grab(
                {"left": left, "top": top, "width": width, "height": height}
            )
            return Frame(width, height, bytes(shot.raw), 4, "BGRA")
        if self.platform == "linux":
            return self._grab_linux_import(x, y, w, h)
        if self.platform == "macos":
            return self._grab_macos_screencapture(x, y, w, h)
        if self.platform == "windows":
            return self._grab_windows_gdi(x, y, w, h)
        raise MetricError("no screenshot backend available")

    def grab_screen(self) -> Frame:
        if self._mss is not None:
            mon = self._mss.monitors[0]
            shot = self._mss.grab(mon)
            self._screen_size = (int(shot.width), int(shot.height))
            return Frame(int(shot.width), int(shot.height), bytes(shot.raw), 4, "BGRA")
        if self.platform == "linux":
            sw, sh = self._linux_screen_size()
            return self._grab_linux_import(0, 0, sw, sh)
        if self.platform == "macos":
            frame = self._grab_macos_screencapture(None, None, None, None)
            logical = getattr(self, "_logical_screen", None)
            if logical and logical[0] > 0 and frame.width > logical[0]:
                self.scale = round(frame.width / logical[0], 3)
            self._screen_size = (frame.width, frame.height)
            return frame
        if self.platform == "windows":
            user32 = ctypes.windll.user32
            sw = int(user32.GetSystemMetrics(0))
            sh = int(user32.GetSystemMetrics(1))
            self._screen_size = (sw, sh)
            return self._grab_windows_gdi(0, 0, sw, sh)
        raise MetricError("no screenshot backend available")

    def crop_screen(self, screen: Frame, x: float, y: float, w: float, h: float) -> Frame:
        px = int(round((x - self.origin_x) * self.scale))
        py = int(round((y - self.origin_y) * self.scale))
        pw = max(1, int(round(w * self.scale)))
        ph = max(1, int(round(h * self.scale)))
        return screen.crop(px, py, pw, ph)

    def logical_crop(self, frame: Frame, x: float, y: float, w: float, h: float) -> Frame:
        return frame.crop(
            int(round(x * self.scale)),
            int(round(y * self.scale)),
            max(1, int(round(w * self.scale))),
            max(1, int(round(h * self.scale))),
        )

    def _linux_screen_size(self) -> tuple[int, int]:
        if self._screen_size:
            return self._screen_size
        try:
            out = run_cmd(["xdotool", "getdisplaygeometry"], timeout=2).stdout.split()
            if len(out) >= 2:
                self._screen_size = (int(out[0]), int(out[1]))
                return self._screen_size
        except Exception:
            pass
        try:
            out = run_cmd(["xwininfo", "-root"], timeout=2).stdout
            mw = re.search(r"Width:\s*(\d+)", out)
            mh = re.search(r"Height:\s*(\d+)", out)
            if mw and mh:
                self._screen_size = (int(mw.group(1)), int(mh.group(1)))
                return self._screen_size
        except Exception:
            pass
        raise MetricError("cannot determine screen size for ImageMagick screenshot fallback")

    def _grab_linux_import(self, x: float, y: float, w: float, h: float) -> Frame:
        if not shutil.which("import"):
            raise MetricError("mss not installed and ImageMagick import not found")
        cmd = [
            "import",
            "-window",
            "root",
            "-crop",
            f"{int(round(w))}x{int(round(h))}+{int(round(x))}+{int(round(y))}",
            "+repage",
            "-depth",
            "8",
            "rgb:-",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if res.returncode != 0:
            raise MetricError(
                "ImageMagick import failed: " + res.stderr.decode(errors="replace")[:200]
            )
        width, height = int(round(w)), int(round(h))
        expected = width * height * 3
        raw = res.stdout
        if len(raw) < expected:
            raise MetricError(f"ImageMagick import returned {len(raw)} bytes, expected {expected}")
        return Frame(width, height, raw[:expected], 3, "RGB")

    def _grab_macos_screencapture(
        self, x: Optional[float], y: Optional[float], w: Optional[float], h: Optional[float]
    ) -> Frame:
        if not shutil.which("screencapture"):
            raise MetricError("mss not installed and screencapture not found")
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "shot.bmp"
            cmd = ["screencapture", "-x", "-t", "bmp"]
            if x is not None and y is not None and w is not None and h is not None:
                cmd += ["-R", f"{int(round(x))},{int(round(y))},{int(round(w))},{int(round(h))}"]
            cmd.append(str(path))
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if res.returncode != 0 or not path.exists():
                raise MetricError(
                    "screencapture failed: " + res.stderr.decode(errors="replace")[:200]
                )
            return parse_bmp(path.read_bytes())

    def _grab_windows_gdi(self, x: float, y: float, w: float, h: float) -> Frame:
        try:
            user32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32
        except Exception as exc:
            raise MetricError(f"Windows GDI unavailable: {exc}") from exc
        ix, iy, iw, ih = int(round(x)), int(round(y)), max(1, int(round(w))), max(1, int(round(h)))
        user32.GetDC.restype = ctypes.c_void_p
        gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
        gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
        gdi32.CreateCompatibleBitmap.restype = ctypes.c_void_p
        gdi32.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        gdi32.SelectObject.restype = ctypes.c_void_p
        gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        gdi32.BitBlt.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_uint32,
        ]
        gdi32.GetDIBits.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint,
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint,
        ]
        gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
        gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
        user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]

        hdc = user32.GetDC(None)
        mem = gdi32.CreateCompatibleDC(hdc)
        bmp = gdi32.CreateCompatibleBitmap(hdc, iw, ih)
        old = gdi32.SelectObject(mem, bmp)
        SRCCOPY = 0x00CC0020
        ok = gdi32.BitBlt(mem, 0, 0, iw, ih, hdc, ix, iy, SRCCOPY)
        if not ok:
            gdi32.SelectObject(mem, old)
            gdi32.DeleteObject(bmp)
            gdi32.DeleteDC(mem)
            user32.ReleaseDC(None, hdc)
            raise MetricError("GDI BitBlt failed")

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ("biSize", ctypes.c_uint32),
                ("biWidth", ctypes.c_int32),
                ("biHeight", ctypes.c_int32),
                ("biPlanes", ctypes.c_uint16),
                ("biBitCount", ctypes.c_uint16),
                ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32),
                ("biXPelsPerMeter", ctypes.c_int32),
                ("biYPelsPerMeter", ctypes.c_int32),
                ("biClrUsed", ctypes.c_uint32),
                ("biClrImportant", ctypes.c_uint32),
            ]

        bih = BITMAPINFOHEADER()
        bih.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bih.biWidth = iw
        bih.biHeight = -ih  # top-down
        bih.biPlanes = 1
        bih.biBitCount = 32
        bih.biCompression = 0  # BI_RGB
        buf = ctypes.create_string_buffer(iw * ih * 4)
        lines = gdi32.GetDIBits(mem, bmp, 0, ih, buf, ctypes.byref(bih), 0)
        gdi32.SelectObject(mem, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(None, hdc)
        if lines != ih:
            raise MetricError("GDI GetDIBits failed")
        return Frame(iw, ih, bytes(buf.raw), 4, "BGRA")


def parse_bmp(data: bytes) -> Frame:
    if data[:2] != b"BM":
        raise MetricError("not a BMP file")
    pixel_offset = struct.unpack_from("<I", data, 10)[0]
    header_size = struct.unpack_from("<I", data, 14)[0]
    width = struct.unpack_from("<i", data, 18)[0]
    height_raw = struct.unpack_from("<i", data, 22)[0]
    bpp = struct.unpack_from("<H", data, 28)[0]
    compression = struct.unpack_from("<I", data, 30)[0]
    if compression not in (0, 3) or bpp not in (24, 32):
        raise MetricError(f"unsupported BMP format bpp={bpp} compression={compression}")
    top_down = height_raw < 0
    height = abs(height_raw)
    bytes_per_px = bpp // 8
    row_stride = ((width * bytes_per_px + 3) // 4) * 4
    out = bytearray(width * height * 3)
    for y in range(height):
        src_row = y if top_down else (height - 1 - y)
        src = pixel_offset + src_row * row_stride
        dst = y * width * 3
        for x in range(width):
            p = src + x * bytes_per_px
            b = data[p]
            g = data[p + 1]
            r = data[p + 2]
            q = dst + x * 3
            out[q] = r
            out[q + 1] = g
            out[q + 2] = b
    return Frame(width, height, bytes(out), 3, "RGB")


# ---------------------------------------------------------------------------
# GPU / machine metadata


def is_software_renderer(name: Optional[str]) -> Optional[bool]:
    if not name:
        return None
    return bool(SOFTWARE_GPU_RE.search(name))


def detect_gpu(platform: str) -> tuple[Optional[str], Optional[str], Optional[bool]]:
    """Return (renderer, source, software_gpu)."""
    if platform == "linux":
        for argv, source, regex in (
            (["vulkaninfo", "--summary"], "vulkaninfo", r"deviceName\s*=\s*(.+)"),
            (["glxinfo", "-B"], "glxinfo", r"(?:OpenGL renderer string|Device):\s*(.+)"),
        ):
            if not shutil.which(argv[0]):
                continue
            try:
                res = run_cmd(argv, timeout=6)
                text = (res.stdout or "") + "\n" + (res.stderr or "")
                m = re.search(regex, text)
                if m:
                    name = m.group(1).strip()
                    # glxinfo may include a trailing "(0x...)" PCI id; keep the readable name.
                    name = re.sub(r"\s*\(0x[0-9a-fA-F]+\)\s*$", "", name)
                    return name, source, is_software_renderer(name)
            except Exception:
                continue
        if shutil.which("lspci"):
            try:
                res = run_cmd(["lspci"], timeout=4)
                for line in res.stdout.splitlines():
                    if re.search(r"VGA compatible controller|3D controller|Display controller", line):
                        name = line.split(":", 2)[-1].strip()
                        return name, "lspci", is_software_renderer(name)
            except Exception:
                pass
        return None, "unavailable", None
    if platform == "macos":
        try:
            res = run_cmd(["system_profiler", "SPDisplaysDataType", "-json"], timeout=15)
            info = json.loads(res.stdout or "{}")
            items = info.get("SPDisplaysDataType") or []
            names = []
            for item in items:
                for key in ("sppci_model", "_name", "spdisplays_vendor"):
                    val = item.get(key)
                    if val:
                        names.append(str(val))
                        break
            if names:
                name = "; ".join(dict.fromkeys(names))
                return name, "system_profiler", is_software_renderer(name)
        except Exception:
            pass
        try:
            res = run_cmd(["system_profiler", "SPDisplaysDataType"], timeout=15)
            names = re.findall(r"(?:Chipset Model|Model|Graphics/Displays):\s*(.+)", res.stdout or "")
            names = [n.strip() for n in names if n.strip() and "Graphics/Displays" not in n]
            if names:
                name = "; ".join(dict.fromkeys(names))
                return name, "system_profiler text", is_software_renderer(name)
        except Exception:
            pass
        return None, "unavailable", None
    if platform == "windows":
        try:
            ps = (
                "Get-CimInstance Win32_VideoController | "
                "Select-Object -ExpandProperty Name"
            )
            res = run_cmd(
                ["powershell", "-NoProfile", "-Command", ps], timeout=15
            )
            names = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
            if names:
                name = "; ".join(dict.fromkeys(names))
                return name, "Win32_VideoController", is_software_renderer(name)
        except Exception:
            pass
        return None, "unavailable", None
    return None, "unavailable", None


def detect_cpu_model(platform: str) -> Optional[str]:
    if platform == "linux":
        try:
            for line in Path("/proc/cpuinfo").read_text(errors="replace").splitlines():
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
        except OSError:
            pass
        return _platform.processor() or None
    if platform == "macos":
        try:
            res = run_cmd(["sysctl", "-n", "machdep.cpu.brand_string"], timeout=3)
            if res.stdout.strip():
                return res.stdout.strip()
        except Exception:
            pass
        return _platform.processor() or None
    if platform == "windows":
        try:
            res = run_cmd(
                ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor | Select-Object -First 1 -ExpandProperty Name)"],
                timeout=10,
            )
            if res.stdout.strip():
                return res.stdout.strip()
        except Exception:
            pass
        return _platform.processor() or None
    return _platform.processor() or None


def detect_os_release(platform: str) -> str:
    if platform == "linux":
        try:
            for line in Path("/etc/os-release").read_text(errors="replace").splitlines():
                if line.startswith("PRETTY_NAME="):
                    return line.split("=", 1)[1].strip().strip('"')
        except OSError:
            pass
    if platform == "macos":
        try:
            res = run_cmd(["sw_vers", "-productVersion"], timeout=3)
            if res.stdout.strip():
                return f"macOS {res.stdout.strip()}"
        except Exception:
            pass
    return _platform.platform()


def detect_virtualized(platform: str) -> Optional[str]:
    if platform == "linux":
        if shutil.which("systemd-detect-virt"):
            try:
                res = run_cmd(["systemd-detect-virt"], timeout=3)
                val = (res.stdout or "").strip()
                if val:
                    return val
            except Exception:
                pass
        try:
            cpu = Path("/proc/cpuinfo").read_text(errors="replace")
            if re.search(r"^flags\s*:.*\bhypervisor\b", cpu, re.M):
                return "vm (hypervisor flag)"
        except OSError:
            pass
    if platform == "macos":
        try:
            res = run_cmd(["sysctl", "-n", "kern.hv_vmm_present"], timeout=3)
            val = res.stdout.strip()
            if val in ("0", "1"):
                return "vm" if val == "1" else "none"
        except Exception:
            pass
        try:
            res = run_cmd(["sysctl", "-n", "machdep.cpu.brand_string"], timeout=3)
            if "virtual" in (res.stdout or "").lower():
                return "vm"
        except Exception:
            pass
    return None


def is_vm_or_software(meta: dict[str, Any]) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    virt = meta.get("virtualized")
    if virt and str(virt).lower() not in ("none", "0", "false"):
        reasons.append(f"virtualised ({virt})")
    if meta.get("software_gpu") is True:
        reasons.append(f"software GPU ({meta.get('gpu_renderer') or 'unknown'})")
    return bool(reasons), reasons


def macos_logical_screen() -> Optional[tuple[int, int]]:
    try:
        script = 'tell application "Finder" to get bounds of window of desktop'
        res = run_cmd(["osascript", "-e", script], timeout=3)
        nums = [int(float(x)) for x in re.findall(r"-?\d+(?:\.\d+)?", res.stdout)]
        if len(nums) >= 4:
            return (nums[2] - nums[0], nums[3] - nums[1])
    except Exception:
        pass
    return None


def git_commit_info(repo_root: Path) -> tuple[Optional[str], Optional[bool]]:
    try:
        sha = run_cmd(["git", "-C", str(repo_root), "rev-parse", "HEAD"], timeout=3).stdout.strip()
        status = run_cmd(
            ["git", "-C", str(repo_root), "status", "--porcelain", "--untracked-files=no"],
            timeout=3,
        ).stdout
        return (sha or None, bool(status.strip()) if sha else None)
    except Exception:
        sha = os.environ.get("GITHUB_SHA") or None
        return (sha, None)


# ---------------------------------------------------------------------------
# Window info and platform backends


@dataclass
class WindowInfo:
    handle: Any
    client_x: float
    client_y: float
    client_w: float
    client_h: float
    outer_x: float = 0.0
    outer_y: float = 0.0
    outer_w: float = 0.0
    outer_h: float = 0.0
    method: str = ""
    titlebar_h: float = 0.0


class LinuxX11:
    """Minimal libX11 bindings for true root-window client geometry."""

    def __init__(self) -> None:
        self.lib = None
        self.dpy = None
        try:
            name = ctypes.util.find_library("X11") or "libX11.so.6"
            lib = ctypes.CDLL(name)
            lib.XOpenDisplay.restype = ctypes.c_void_p
            lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
            lib.XDefaultRootWindow.restype = ctypes.c_ulong
            lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
            lib.XTranslateCoordinates.restype = ctypes.c_int
            lib.XTranslateCoordinates.argtypes = [
                ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
                ctypes.c_int, ctypes.c_int,
                ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_ulong),
            ]
            lib.XGetGeometry.restype = ctypes.c_int
            lib.XGetGeometry.argtypes = [
                ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint),
                ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint),
            ]
            dpy = lib.XOpenDisplay(None)
            if not dpy:
                return
            self.lib = lib
            self.dpy = ctypes.c_void_p(dpy)
            self.root = lib.XDefaultRootWindow(self.dpy)
        except Exception:
            self.lib = None
            self.dpy = None

    def geometry(self, wid: int) -> Optional[tuple[int, int, int, int]]:
        if self.lib is None or self.dpy is None:
            return None
        try:
            dx = ctypes.c_int()
            dy = ctypes.c_int()
            child = ctypes.c_ulong()
            ok = self.lib.XTranslateCoordinates(
                self.dpy, ctypes.c_ulong(wid), ctypes.c_ulong(self.root), 0, 0,
                ctypes.byref(dx), ctypes.byref(dy), ctypes.byref(child),
            )
            if not ok:
                return None
            root = ctypes.c_ulong()
            gx = ctypes.c_int()
            gy = ctypes.c_int()
            ww = ctypes.c_uint()
            hh = ctypes.c_uint()
            bw = ctypes.c_uint()
            depth = ctypes.c_uint()
            ok = self.lib.XGetGeometry(
                self.dpy, ctypes.c_ulong(wid), ctypes.byref(root),
                ctypes.byref(gx), ctypes.byref(gy), ctypes.byref(ww),
                ctypes.byref(hh), ctypes.byref(bw), ctypes.byref(depth),
            )
            if not ok:
                return None
            return (int(dx.value), int(dy.value), int(ww.value), int(hh.value))
        except Exception:
            return None


class PlatformBackend:
    def __init__(
        self,
        platform: str,
        repo_root: Path,
        input_backend: str = "native",
        cua_driver_bin: str = "cua-driver",
        cua_driver_socket: Optional[str] = None,
        debug_dir: Optional[Path] = None,
    ):
        self.platform = platform
        self.repo_root = repo_root
        self.input_backend = input_backend
        self.cua_driver_bin = cua_driver_bin
        self.cua_driver_socket = cua_driver_socket
        self._cua_debug_dir = debug_dir
        if platform == "windows":
            self._init_windows_dpi()
        self.shot = ScreenshotBackend(platform)
        self.detection_method = ""
        self.placement_method = ""
        self.input_method = ""
        self.wheel_method = ""
        self.memory_method = ""
        self.size_method = ""
        self.cua: Optional[CuaDriverClient] = None
        self.cua_session: Optional[str] = None
        self.cua_display: Optional[dict[str, Any]] = None
        self.cua_version: Optional[str] = None
        self.cua_permissions: Optional[dict[str, Any]] = None
        self.cua_window_read_error: Optional[str] = None
        self.cua_events: list[dict[str, Any]] = []
        self._cua_target: Optional[tuple[int, int]] = None
        self._cua_window: Optional[WindowInfo] = None
        self._cua_last_driver_delay_ms: Optional[float] = None
        self._cua_last_result: Optional[CuaToolResult] = None
        self._cua_window_read_count = 0
        self.x11: Optional[LinuxX11] = None
        self._x11_dpy = None
        self._xtst = None
        self._xtest_ready = False
        self._shift_keycode = 0
        self._cg = None
        self._last_pointer = (0.0, 0.0)
        self._last_pointer_set = False
        self._quartz = None
        self._libproc = None
        self._responsibility_fn = None
        self._macos_window_method = ""
        self._macos_poll_interval = 0.005

        if platform == "linux":
            if not shutil.which("xdotool"):
                raise MetricError("xdotool is required on Linux (apt-get install xdotool)")
            if not os.environ.get("DISPLAY"):
                raise MetricError("DISPLAY is not set; run under X11/Xvfb (see README)")
            self.x11 = LinuxX11()
            self.detection_method = "xdotool search (--pid / --name filtered by _NET_WM_PID) + window-region diff vs baseline + non-uniform sidebar and thread crops"
            cw, ch = content_size("linux")
            self.placement_method = f"xdotool windowmove 0 0 / windowsize {cw} {ch}; client origin from XTranslateCoordinates (xwininfo fallback)"
            self.input_method = "XTest in-process via libXtst (pointer motion, click, wheel, keys, typing); xdotool only for window lookup/placement"
            self.memory_method = "Linux /proc/<pid>/smaps_rollup Pss (psutil pss fallback)"
            self.size_method = "tar.xz preset 6"
            self._init_xtest()
        elif platform == "macos":
            try:
                import Quartz  # type: ignore

                self._quartz = Quartz
                self._macos_window_method = "Quartz CGWindowListCopyWindowInfo"
                self._macos_poll_interval = 0.005
            except Exception:
                self._quartz = None
                if shutil.which("osascript"):
                    self._macos_window_method = "osascript System Events"
                    self._macos_poll_interval = 0.06
                else:
                    self._macos_window_method = "psutil fd heuristic + default centered bounds"
                    self._macos_poll_interval = 0.05
            self._init_macos_cg()
            self._init_macos_proc()
            self.detection_method = f"{self._macos_window_method} + window-region diff vs baseline + non-uniform sidebar and thread crops"
            cw, ch = content_size("macos")
            self.placement_method = f"rely on app default content {cw}x{ch}; read CGWindowList/System Events bounds and compute content origin (titlebar offset from measured outer height); optional System Events move"
            self.input_method = "Quartz CGEvent via ctypes CoreGraphics (mouse move/click/scroll/keyboard)"
            self.memory_method = (
                "macOS proc_pid_rusage ri_phys_footprint per process (footprint -p fallback); "
                "tree = app + children + process group + bundle-path helpers + WebKit XPC helpers "
                "whose responsible pid matches the app"
                if self._libproc is not None
                else "macOS footprint -p phys_footprint per process (psutil uss fallback); "
                "tree = app + children + process group + bundle-path helpers"
            )
            self.size_method = "ditto -c -k --sequesterRsrc --keepParent (ZIP)"
            if input_backend == "cua-driver":
                self._init_cua_driver()
            elif input_backend != "native":
                raise MetricError(f"unknown input backend {input_backend!r}")
        elif platform == "windows":
            self.detection_method = "ctypes EnumWindows + GetWindowThreadProcessId + window-region diff vs baseline + non-uniform sidebar crop"
            cw, ch = content_size("windows")
            self.placement_method = f"ctypes SetWindowPos iterated to client origin (0,0) and client size {cw}x{ch}"
            self.input_method = "ctypes SetCursorPos/mouse_event (click, wheel -200) + SendInput (unicode keys, Enter)"
            self.memory_method = "psutil memory_full_info().uss (private working set)"
            self.size_method = "zip -r (deflate; Python zipfile fallback)"
        else:
            raise MetricError(f"unsupported platform {platform}")

        if input_backend not in ("native", "cua-driver"):
            raise MetricError(f"unknown input backend {input_backend!r}")
        if input_backend == "cua-driver" and platform != "macos":
            raise MetricError("cua-driver input backend is supported on macOS only")
        self.wheel_method = self._wheel_description()

    # -- input setup -------------------------------------------------------

    def _init_xtest(self) -> None:
        try:
            x11 = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
            xtst = ctypes.CDLL(ctypes.util.find_library("Xtst") or "libXtst.so.6")
            x11.XOpenDisplay.restype = ctypes.c_void_p
            x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
            x11.XFlush.argtypes = [ctypes.c_void_p]
            x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
            x11.XStringToKeysym.restype = ctypes.c_ulong
            x11.XStringToKeysym.argtypes = [ctypes.c_char_p]
            x11.XKeysymToKeycode.restype = ctypes.c_ubyte
            x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            try:
                x11.XkbKeycodeToKeysym.restype = ctypes.c_ulong
                x11.XkbKeycodeToKeysym.argtypes = [
                    ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_int, ctypes.c_int,
                ]
            except Exception:
                pass
            xtst.XTestFakeButtonEvent.argtypes = [
                ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong,
            ]
            xtst.XTestFakeMotionEvent.argtypes = [
                ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong,
            ]
            xtst.XTestFakeKeyEvent.argtypes = [
                ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong,
            ]
            dpy = x11.XOpenDisplay(None)
            if dpy:
                self._x11_dpy = ctypes.c_void_p(dpy)
                self._x11_lib = x11
                self._xtst = xtst
                shift_sym = x11.XStringToKeysym(b"Shift_L")
                self._shift_keycode = int(x11.XKeysymToKeycode(self._x11_dpy, shift_sym))
                self._xtest_ready = True
        except Exception:
            self._xtst = None
            self._xtest_ready = False

    def _init_macos_cg(self) -> None:
        try:
            cg = ctypes.CDLL(
                "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
            )
            cf = ctypes.CDLL(
                "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
            )

            class CGPoint(ctypes.Structure):
                _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

            cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p
            cg.CGEventCreateMouseEvent.argtypes = [
                ctypes.c_void_p, ctypes.c_uint32, CGPoint, ctypes.c_uint32,
            ]
            cg.CGEventCreateScrollWheelEvent.restype = ctypes.c_void_p
            cg.CGEventCreateScrollWheelEvent.argtypes = [
                ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int32,
            ]
            try:
                cg.CGEventCreateScrollWheelEvent2.restype = ctypes.c_void_p
                cg.CGEventCreateScrollWheelEvent2.argtypes = [
                    ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
                    ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
                ]
            except Exception:
                pass
            cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
            cg.CGEventCreateKeyboardEvent.argtypes = [
                ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool,
            ]
            cg.CGEventKeyboardSetUnicodeString.restype = None
            cg.CGEventKeyboardSetUnicodeString.argtypes = [
                ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p,
            ]
            cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
            cg.CGEventPost.restype = None
            cf.CFRelease.argtypes = [ctypes.c_void_p]
            cf.CFRelease.restype = None
            self._cg = cg
            self._cf = cf
            self._CGPoint = CGPoint
        except Exception:
            self._cg = None

    def _init_macos_proc(self) -> None:
        try:
            libproc = ctypes.CDLL("/usr/lib/libproc.dylib")
            libproc.proc_pid_rusage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
            libproc.proc_pid_rusage.restype = ctypes.c_int
            self._libproc = libproc
        except Exception:
            self._libproc = None
        try:
            lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
            fn = lib.responsibility_get_pid_responsible_for_pid
            fn.argtypes = [ctypes.c_int]
            fn.restype = ctypes.c_int
            self._responsibility_fn = fn
        except Exception:
            self._responsibility_fn = None

    # -- cua-driver background path (macOS) --------------------------------

    def _init_cua_driver(self) -> None:
        session = f"messages-bench-{os.getpid()}-{int(time.time())}"
        self.cua_session = session
        log_path = (self._cua_debug_dir / "cua-driver.log") if self._cua_debug_dir else None
        client = CuaDriverClient(
            self.cua_driver_bin, session, self.cua_driver_socket, log_path
        )
        try:
            client.call(
                "start_session",
                {"session": session, "cursor_badge": {"show_session_label": False}},
                timeout=10.0,
            )
            try:
                client.call("set_agent_cursor", {"session": session, "enabled": False}, timeout=5.0)
            except CuaDriverError:
                pass
            try:
                health = client.call(
                    "health_report", {"include": ["binary_version"]}, timeout=10.0
                )
                build = health.structured.get("build")
                if isinstance(build, dict) and build.get("version"):
                    self.cua_version = str(build["version"])
            except CuaDriverError:
                self.cua_version = None
            perms = client.call("check_permissions", {}, timeout=10.0).structured
            self.cua_permissions = {
                "accessibility": perms.get("accessibility"),
                "screen_recording": perms.get("screen_recording"),
                "input_monitoring": perms.get("input_monitoring"),
            }
            if perms.get("accessibility") is False or perms.get("screen_recording") is False:
                raise MetricError(
                    "cua-driver permissions are not granted "
                    f"(accessibility={perms.get('accessibility')}, "
                    f"screen_recording={perms.get('screen_recording')}); grant both to "
                    "CuaDriver.app in System Settings -> Privacy & Security, then rerun"
                )
            disp = client.call(
                "agent_display",
                {
                    "action": "create",
                    "width": 1440,
                    "height": 900,
                    "name": "Messages Bench Agent Display",
                },
                timeout=15.0,
            )
            d = disp.structured
            required = ("display_id", "x", "y", "width", "height")
            if any(k not in d for k in required):
                raise MetricError(f"cua-driver agent_display create returned unexpected data: {d}")
            self.cua_display = {
                "display_id": int(d["display_id"]),
                "x": float(d["x"]),
                "y": float(d["y"]),
                "width": float(d["width"]),
                "height": float(d["height"]),
            }
            self.shot.refresh_display()
        except Exception:
            try:
                client.close()
            except Exception:
                pass
            raise
        self.cua = client
        version = f" {self.cua_version}" if self.cua_version else ""
        self.input_method = (
            f"cua-driver{version} background MCP (launch_app, click, type_text, press_key, scroll; "
            "virtual agent_display; no pointer/focus changes)"
        )
        self.placement_method = (
            "cua-driver launch_app (background) + set_window_frame onto a session-owned "
            "agent_display virtual display (1:1, uncovered)"
        )
        self.detection_method = (
            f"{self._macos_window_method} + cua-driver list_windows is_on_screen/on_current_space "
            "check + window-region diff vs baseline + non-uniform sidebar and thread crops"
        )

    def close_cua_driver(self) -> None:
        if self.cua is not None:
            try:
                self.cua.close()
            except Exception:
                pass
            self.cua = None

    def _cua_record_event(
        self,
        action: str,
        started: float,
        ended: float,
        result: Optional[CuaToolResult],
        error: Optional[CuaDriverError] = None,
    ) -> None:
        delay_ms = result.driver_delay_ms if result is not None else (ended - started) * 1000.0
        event: dict[str, Any] = {
            "action": action,
            "driver_delay_ms": round(delay_ms, 3),
        }
        if result is not None:
            event["effect"] = result.effect
            event["route"] = result.route
            event["delivery_mode"] = result.delivery_mode
            if result.summary:
                event["summary"] = result.summary[:240]
        if error is not None:
            event["error"] = str(error)[:240]
            event["code"] = error.code
        self.cua_events.append(event)
        if len(self.cua_events) > 200:
            del self.cua_events[: len(self.cua_events) - 200]

    def _cua_call(
        self,
        tool: str,
        args: Optional[dict[str, Any]] = None,
        timeout: float = 15.0,
        action: Optional[str] = None,
        record: bool = True,
    ) -> CuaToolResult:
        if self.cua is None:
            raise MetricError("cua-driver client is not initialized")
        payload = dict(args or {})
        payload.setdefault("session", self.cua_session)
        label = action or tool
        started = time.perf_counter()
        try:
            try:
                result = self.cua.call(tool, payload, timeout=timeout)
            except CuaDriverError as exc:
                if (
                    exc.code in ("screenshot_context_missing", "window_never_read")
                    and self._cua_target is not None
                    and tool in ("click", "scroll", "type_text", "press_key")
                ):
                    self._cua_read_window()
                    result = self.cua.call(tool, payload, timeout=timeout)
                else:
                    raise
        except CuaDriverError as exc:
            ended = time.perf_counter()
            if record:
                self._cua_record_event(label, started, ended, None, error=exc)
            raise
        ended = time.perf_counter()
        self._cua_last_driver_delay_ms = result.driver_delay_ms
        self._cua_last_result = result
        if record:
            self._cua_record_event(label, started, ended, result)
        return result

    def _cua_read_window(self) -> Optional[CuaToolResult]:
        if self._cua_target is None or self.cua is None:
            return None
        pid, wid = self._cua_target
        fd, name = tempfile.mkstemp(prefix="cua-window-", suffix=".png")
        os.close(fd)
        out_path = Path(name)
        try:
            result = self._cua_call(
                "get_window_state",
                {
                    "pid": pid,
                    "window_id": wid,
                    "include_accessibility_tree": False,
                    "screenshot_out_file": str(out_path),
                    "max_image_dimension": 0,
                },
                timeout=20.0,
                action="get_window_state",
                record=False,
            )
            self.cua_window_read_error = None
            self._cua_window_read_count += 1
            return result
        except CuaDriverError as exc:
            self.cua_window_read_error = str(exc)
            return None
        finally:
            try:
                out_path.unlink()
            except OSError:
                pass

    def _cua_window_record(self, pid: int, window_id: int) -> Optional[dict[str, Any]]:
        try:
            result = self._cua_call(
                "list_windows",
                {"pid": pid},
                timeout=10.0,
                action="list_windows",
                record=False,
            )
        except CuaDriverError:
            return None
        for win in result.structured.get("windows") or []:
            try:
                if int(win.get("window_id")) == int(window_id):
                    return win
            except (TypeError, ValueError):
                continue
        return None

    def cua_idle_focus_baseline(self, pid: int, win: WindowInfo) -> bool:
        if self._cua_target is None:
            return False
        _, wid = self._cua_target
        try:
            self._cua_call(
                "get_window_state",
                {
                    "pid": pid,
                    "window_id": wid,
                    "include_screenshot": False,
                    "include_accessibility_tree": True,
                    "max_elements": 2000,
                    "timeout_ms": 5000,
                },
                timeout=15.0,
                action="idle_focus_baseline",
                record=False,
            )
            return True
        except CuaDriverError:
            return False

    def cua_idle_focus_check(self, pid: int, win: WindowInfo) -> tuple[Optional[bool], str]:
        if self._cua_target is None:
            return None, "cua-driver target not set"
        _, wid = self._cua_target
        text_roles = (
            "textarea",
            "textfield",
            "text field",
            "text area",
            "searchfield",
            "search field",
            "combobox",
            "textinput",
            "text input",
            "edittext",
        )
        last_status: Optional[str] = None
        last_error: Optional[str] = None
        for _ in range(5):
            try:
                result = self._cua_call(
                    "get_window_state",
                    {
                        "pid": pid,
                        "window_id": wid,
                        "include_screenshot": False,
                        "include_accessibility_tree": True,
                        "max_elements": 2000,
                        "timeout_ms": 5000,
                        "since": "latest",
                    },
                    timeout=15.0,
                    action="idle_focus_check",
                    record=False,
                )
            except CuaDriverError as exc:
                last_error = str(exc)
                break
            structured = result.structured
            last_status = str(structured.get("since_status")) if structured.get("since_status") is not None else None
            if "focused_element" in structured:
                focused = structured.get("focused_element")
                if focused is None or str(focused).strip() == "":
                    return True, "no focused element after sidebar header click"
                text = str(focused).lower()
                if any(role in text for role in text_roles):
                    return False, f"focused element is still a text input: {focused}"
                return True, f"focused element is not a text input: {focused}"
            if last_status == "no_change":
                return True, "no focused element after sidebar header click"
            time.sleep(0.2)
        if last_error:
            return None, f"window state read failed: {last_error}"
        return None, f"cua-driver window state did not report focused_element (since_status={last_status})"

    def cua_check_window_state(self, pid: int, win: WindowInfo) -> dict[str, Any]:
        reasons: list[str] = []
        wid = win.handle
        if wid is None:
            reasons.append("target window id missing")
            return {"throttled": True, "reasons": reasons, "record": None}
        record = self._cua_window_record(pid, int(wid))
        if record is None:
            reasons.append("target window missing from cua-driver list_windows")
        else:
            if record.get("is_on_screen") is False:
                reasons.append("window is not on screen")
            if record.get("on_current_space") is False:
                reasons.append("window is on another Space")
            bounds = record.get("bounds")
            disp = self.cua_display
            if disp is not None and isinstance(bounds, dict):
                try:
                    bx = float(bounds.get("x", 0.0))
                    by = float(bounds.get("y", 0.0))
                    bw = float(bounds.get("width", 0.0))
                    bh = float(bounds.get("height", 0.0))
                    inside = (
                        bx >= disp["x"] - 2.0
                        and by >= disp["y"] - 2.0
                        and bx + bw <= disp["x"] + disp["width"] + 2.0
                        and by + bh <= disp["y"] + disp["height"] + 2.0
                    )
                    if not inside:
                        reasons.append("window is outside the agent_display virtual display")
                except (TypeError, ValueError):
                    pass
        if self.cua_window_read_error:
            reasons.append(f"cua-driver window read failed: {self.cua_window_read_error}")
        return {"throttled": bool(reasons), "reasons": reasons, "record": record}

    def find_bundle_pids(self, bundle_path: Path) -> list[int]:
        bundle_str = str(bundle_path)
        prefixes = {bundle_str + os.sep}
        try:
            prefixes.add(os.path.realpath(bundle_str) + os.sep)
        except OSError:
            pass
        pids: list[int] = []
        for proc in psutil.process_iter(["pid", "exe"]):
            try:
                info = proc.info
                if info["pid"] == os.getpid():
                    continue
                exe = info.get("exe") or ""
                if any(exe.startswith(prefix) for prefix in prefixes):
                    pids.append(int(info["pid"]))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return pids

    def cua_launch_bundle(self, bundle_path: Path, timeout: float = 45.0) -> tuple[int, CuaToolResult]:
        result = self._cua_call(
            "launch_app", {"name": str(bundle_path)}, timeout=timeout, action="launch_app"
        )
        try:
            pid = int(result.structured.get("pid"))
        except (TypeError, ValueError):
            raise MetricError(
                f"cua-driver launch_app returned no pid: {result.structured or result.summary}"
            )
        self._cua_launch_result = result
        return pid, result

    def _cua_find_window_id(self, pid: int) -> Optional[int]:
        try:
            result = self._cua_call(
                "list_windows", {"pid": pid}, timeout=10.0, action="list_windows", record=False
            )
        except CuaDriverError:
            return None
        candidates: list[tuple[float, int]] = []
        for rec in result.structured.get("windows") or []:
            try:
                if rec.get("layer") not in (0, None):
                    continue
                bounds = rec.get("bounds") or {}
                w = float(bounds.get("width", 0.0))
                h = float(bounds.get("height", 0.0))
                if w < 200 or h < 150:
                    continue
                candidates.append((w * h, int(rec["window_id"])))
            except (TypeError, ValueError, KeyError):
                continue
        if not candidates:
            return None
        candidates.sort(reverse=True)
        return candidates[0][1]

    def _cua_place_window(self, win: WindowInfo, pid: int) -> WindowInfo:
        disp = self.cua_display
        if disp is None:
            raise MetricError("cua-driver agent_display is not available")
        wid = win.handle
        if wid is None:
            wid = self._cua_find_window_id(pid)
        if wid is None:
            raise MetricError("could not resolve window id for cua-driver placement")
        tw, th = content_size("macos")
        titlebar = win.titlebar_h or max(0.0, win.outer_h - win.client_h) or 28.0
        target_x = disp["x"] + 40.0
        target_y = disp["y"] + 40.0
        target_w = float(tw)
        target_h = float(th) + titlebar
        self._cua_call(
            "set_window_frame",
            {
                "pid": pid,
                "window_id": int(wid),
                "x": target_x,
                "y": target_y,
                "width": target_w,
                "height": target_h,
            },
            timeout=15.0,
            action="set_window_frame",
        )
        deadline = time.time() + 1.5
        new_win: Optional[WindowInfo] = None
        while time.time() < deadline:
            time.sleep(0.05)
            new_win = self._macos_find_window(pid, [pid])
            if new_win is not None:
                break
        if new_win is None:
            raise MetricError("window disappeared after cua-driver set_window_frame")
        if abs(new_win.client_w - tw) > 2 or abs(new_win.client_h - th) > 2:
            actual_titlebar = max(0.0, new_win.outer_h - new_win.client_h)
            actual_border = max(0.0, new_win.outer_w - new_win.client_w)
            corrected_w = float(tw) + actual_border
            corrected_h = float(th) + actual_titlebar
            if abs(corrected_w - target_w) > 0.5 or abs(corrected_h - target_h) > 0.5:
                try:
                    self._cua_call(
                        "set_window_frame",
                        {
                            "pid": pid,
                            "window_id": int(wid),
                            "x": target_x,
                            "y": target_y,
                            "width": corrected_w,
                            "height": corrected_h,
                        },
                        timeout=15.0,
                        action="set_window_frame:correct",
                    )
                    time.sleep(0.15)
                    corrected = self._macos_find_window(pid, [pid])
                    if corrected is not None:
                        new_win = corrected
                except CuaDriverError:
                    pass
        new_win.handle = int(wid)
        new_win.method = "cua-driver set_window_frame onto agent_display"
        new_win.titlebar_h = titlebar
        self._cua_target = (int(pid), int(wid))
        self._cua_window = new_win
        return new_win

    def _macos_phys_footprint(self, pid: int) -> Optional[int]:
        if self._libproc is None:
            return None
        try:
            buf = ctypes.create_string_buffer(1024)
            rc = self._libproc.proc_pid_rusage(int(pid), 4, buf)
            if rc != 0:
                return None
            val = int.from_bytes(buf.raw[72:80], "little")
            return val if val > 0 else None
        except Exception:
            return None

    def _macos_responsible_pid(self, pid: int) -> Optional[int]:
        if self._responsibility_fn is None:
            return None
        try:
            return int(self._responsibility_fn(int(pid)))
        except Exception:
            return None

    def _init_windows_dpi(self) -> None:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

    def _wheel_description(self) -> str:
        if self.platform == "linux":
            return "XTestFakeButtonEvent button 5 press/release (one wheel notch per step; xdotool click 5 fallback)"
        if self.platform == "macos":
            if self.input_backend == "cua-driver":
                return (
                    "cua-driver background scroll tool (pid-targeted wheel at the thread point, "
                    "one line notch per call; no real pointer movement)"
                )
            return "Quartz CGEventCreateScrollWheelEvent pixel unit, -200 per step"
        return "mouse_event MOUSEEVENTF_WHEEL, delta -200 per step"

    # -- launch environment ------------------------------------------------

    def launch_env(self) -> dict[str, str]:
        env = os.environ.copy()
        if self.platform == "linux":
            env.pop("WAYLAND_DISPLAY", None)
            env.setdefault("GDK_BACKEND", "x11")
            env.setdefault("QT_QPA_PLATFORM", "xcb")
            env.setdefault("WINIT_UNIX_BACKEND", "x11")
            env.setdefault("ELECTRON_OZONE_PLATFORM_HINT", "x11")
        return env

    # -- process tree ------------------------------------------------------

    def descendant_pids(self, pid: int) -> list[int]:
        pids = [pid]
        try:
            root = psutil.Process(pid)
            for child in root.children(recursive=True):
                pids.append(child.pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
        return pids

    def collect_tree(
        self, pid: int, launch_time: float, bundle_path: Optional[Path] = None
    ) -> list[psutil.Process]:
        procs: dict[int, psutil.Process] = {}
        try:
            root = psutil.Process(pid)
            procs[pid] = root
            for child in root.children(recursive=True):
                if child.pid != pid:
                    procs[child.pid] = child
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            pass

        if self.platform in ("linux", "macos"):
            pgid = None
            try:
                pgid = os.getpgid(pid)
            except OSError:
                pgid = None
            bundle_str = str(bundle_path) if bundle_path else None
            app_resp = self._macos_responsible_pid(pid) if self.platform == "macos" else None
            try:
                for proc in psutil.process_iter(
                    ["pid", "create_time", "exe", "cmdline", "status", "name"]
                ):
                    try:
                        info = proc.info
                        p = info["pid"]
                        if p in procs or p == os.getpid():
                            continue
                        if info.get("status") == psutil.STATUS_ZOMBIE:
                            continue
                        matched = False
                        ct = info.get("create_time") or 0
                        if pgid is not None and pgid == pid:
                            try:
                                same_group = os.getpgid(p) == pgid
                            except OSError:
                                same_group = False
                            if same_group and ct >= launch_time - 2.0:
                                matched = True
                        if not matched and self.platform == "macos" and bundle_str:
                            exe = info.get("exe") or ""
                            cmdline = " ".join(info.get("cmdline") or [])
                            if (bundle_str in exe or bundle_str in cmdline) and ct >= launch_time - 2.0:
                                matched = True
                        if not matched and self.platform == "macos" and app_resp is not None:
                            # WKWebView XPC helpers (WebContent, Networking, GPU) are
                            # spawned by launchd for the app: match by responsible pid
                            # and a creation time at/after this launch, never another
                            # app's (e.g. Safari's) helpers.
                            name = info.get("name") or ""
                            if (
                                name.startswith("com.apple.WebKit.")
                                and ct >= launch_time - 2.0
                                and self._macos_responsible_pid(p) == app_resp
                            ):
                                matched = True
                        if matched:
                            procs[p] = proc
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue
            except Exception:
                pass

        out = []
        for p in procs.values():
            try:
                if p.is_running() and p.status() != psutil.STATUS_ZOMBIE:
                    out.append(p)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        return out

    def process_footprint(self, proc: psutil.Process) -> tuple[Optional[int], str]:
        pid = proc.pid
        if self.platform == "linux":
            try:
                text = Path(f"/proc/{pid}/smaps_rollup").read_text(errors="replace")
                m = re.search(r"^Pss:\s+(\d+)\s+kB", text, re.M)
                if m:
                    return int(m.group(1)) * 1024, "smaps_rollup_pss"
            except OSError:
                pass
            try:
                return int(proc.memory_full_info().pss), "psutil_pss"
            except Exception:
                try:
                    return int(proc.memory_info().rss), "psutil_rss"
                except Exception:
                    return None, "unavailable"
        if self.platform == "macos":
            fast = self._macos_phys_footprint(pid)
            if fast is not None:
                return fast, "proc_pid_rusage ri_phys_footprint"
            if shutil.which("footprint"):
                try:
                    res = run_cmd(["footprint", "-p", str(pid)], timeout=1.0)
                    text = (res.stdout or "") + "\n" + (res.stderr or "")
                    m = re.search(r"Footprint:[^\n]*\((\d+)\s+bytes\)", text, re.I)
                    if m:
                        return int(m.group(1)), "footprint_phys_footprint"
                    m = re.search(r"Footprint:\s*([0-9.]+)\s*(B|bytes|KB|MB|GB)", text, re.I)
                    if m:
                        val = float(m.group(1))
                        unit = m.group(2).lower()
                        factor = {"b": 1.0, "bytes": 1.0, "kb": 1024.0, "mb": 1024.0 ** 2, "gb": 1024.0 ** 3}[unit]
                        return int(val * factor), "footprint_phys_footprint"
                    m = re.search(r"phys_footprint[^0-9]*([0-9]+)", text, re.I)
                    if m:
                        return int(m.group(1)), "footprint_phys_footprint"
                except Exception:
                    pass
            try:
                return int(proc.memory_full_info().uss), "psutil_uss_fallback"
            except Exception:
                try:
                    return int(proc.memory_info().rss), "psutil_rss_fallback"
                except Exception:
                    return None, "unavailable"
        # Windows
        try:
            return int(proc.memory_full_info().uss), "psutil_uss_private_working_set"
        except Exception:
            try:
                return int(proc.memory_info().rss), "psutil_rss_fallback"
            except Exception:
                return None, "unavailable"

    def tree_memory(
        self, pid: int, launch_time: float, bundle_path: Optional[Path] = None
    ) -> Optional[dict[str, Any]]:
        procs = self.collect_tree(pid, launch_time, bundle_path)
        if not procs:
            return None
        total = 0
        breakdown = []
        methods = set()
        for proc in procs:
            try:
                nbytes, method = self.process_footprint(proc)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            if nbytes is None:
                continue
            total += nbytes
            methods.add(method)
            try:
                name = proc.name()
            except Exception:
                name = "?"
            breakdown.append(
                {
                    "pid": proc.pid,
                    "name": name,
                    "memory_mb": round(nbytes / MB, 3),
                    "bytes": nbytes,
                    "method": method,
                }
            )
        if not breakdown:
            return None
        return {
            "bytes": total,
            "mb": total / MB,
            "processes": breakdown,
            "process_count": len(breakdown),
            "method": ",".join(sorted(methods)),
        }

    def tree_cpu_seconds(
        self, pid: int, launch_time: float, bundle_path: Optional[Path] = None
    ) -> tuple[Optional[float], int]:
        procs = self.collect_tree(pid, launch_time, bundle_path)
        if not procs:
            return None, 0
        total = 0.0
        count = 0
        for proc in procs:
            try:
                ct = proc.cpu_times()
                total += float(ct.user) + float(ct.system)
                count += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        return (total if count else None), count

    def terminate_tree(
        self, proc: subprocess.Popen, launch_time: float, bundle_path: Optional[Path] = None
    ) -> None:
        pid = proc.pid
        if self.platform == "windows":
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                )
            except Exception:
                pass
            for p in self.collect_tree(pid, launch_time, bundle_path):
                try:
                    p.kill()
                except Exception:
                    pass
            try:
                proc.wait(timeout=3)
            except Exception:
                pass
            return

        # Unix: collect helpers before killing, terminate the process group, then
        # SIGKILL anything left.
        pids = [p.pid for p in self.collect_tree(pid, launch_time, bundle_path)]
        if pid not in pids:
            pids.append(pid)
        try:
            pgid = os.getpgid(pid)
        except OSError:
            pgid = None
        if pgid is not None and pgid == pid:
            try:
                os.killpg(pgid, signal.SIGTERM)
            except OSError:
                pass
        for p in pids:
            try:
                os.kill(p, signal.SIGTERM)
            except OSError:
                pass
        deadline = time.time() + 2.0
        while time.time() < deadline:
            if proc.poll() is not None and not any(psutil.pid_exists(p) for p in pids):
                break
            time.sleep(0.05)
        remaining = []
        for p in pids:
            if not psutil.pid_exists(p):
                continue
            try:
                if psutil.Process(p).status() == psutil.STATUS_ZOMBIE:
                    continue
            except Exception:
                continue
            remaining.append(p)
        if remaining:
            if pgid is not None and pgid == pid:
                try:
                    os.killpg(pgid, signal.SIGKILL)
                except OSError:
                    pass
            for p in remaining:
                try:
                    os.kill(p, signal.SIGKILL)
                except OSError:
                    pass
        try:
            proc.wait(timeout=2)
        except Exception:
            pass

    # -- window detection / placement -------------------------------------

    def find_window(self, pid: int, tree_pids: list[int]) -> Optional[WindowInfo]:
        if self.platform == "linux":
            return self._linux_find_window(pid, tree_pids)
        if self.platform == "macos":
            return self._macos_find_window(pid, tree_pids)
        return self._windows_find_window(pid, tree_pids)

    def _linux_window_geom(self, wid: int) -> Optional[tuple[int, int, int, int]]:
        if self.x11 is not None:
            g = self.x11.geometry(wid)
            if g:
                return g
        try:
            out = run_cmd(["xwininfo", "-id", str(wid)], timeout=1.0).stdout
            if "IsViewable" not in out:
                return None
            def grab(key: str) -> Optional[int]:
                m = re.search(rf"{re.escape(key)}:\s*(-?\d+)", out)
                return int(m.group(1)) if m else None
            x = grab("Absolute upper-left X")
            y = grab("Absolute upper-left Y")
            w = grab("Width")
            h = grab("Height")
            if None not in (x, y, w, h):
                return (x, y, w, h)  # type: ignore[return-value]
        except Exception:
            pass
        return None

    def _linux_find_window(self, pid: int, tree_pids: list[int]) -> Optional[WindowInfo]:
        candidates: list[int] = []
        for p in tree_pids:
            try:
                res = run_cmd(["xdotool", "search", "--onlyvisible", "--pid", str(p)], timeout=1.0)
                for tok in res.stdout.split():
                    if tok.isdigit():
                        candidates.append(int(tok))
            except Exception:
                continue
            if candidates:
                break
        if not candidates:
            try:
                res = run_cmd(
                    ["xdotool", "search", "--onlyvisible", "--name", "^Messages$"], timeout=1.0
                )
                for tok in res.stdout.split():
                    if not tok.isdigit():
                        continue
                    wid = int(tok)
                    try:
                        xp = run_cmd(["xprop", "-id", str(wid), "_NET_WM_PID"], timeout=1.0).stdout
                        m = re.search(r"=\s*(\d+)", xp)
                        if m and int(m.group(1)) in tree_pids:
                            candidates.append(wid)
                    except Exception:
                        continue
            except Exception:
                pass
        for wid in dict.fromkeys(candidates):
            geom = self._linux_window_geom(wid)
            if geom and geom[2] >= 200 and geom[3] >= 150:
                x, y, w, h = geom
                return WindowInfo(
                    handle=wid,
                    client_x=x,
                    client_y=y,
                    client_w=w,
                    client_h=h,
                    outer_x=x,
                    outer_y=y,
                    outer_w=w,
                    outer_h=h,
                    method="xdotool search + XTranslateCoordinates/xwininfo",
                )
        return None

    def _macos_window_quartz(
        self, pids: list[int]
    ) -> Optional[tuple[int, float, float, float, float]]:
        if self._quartz is None:
            return None
        try:
            Q = self._quartz
            opts = int(getattr(Q, "kCGWindowListOptionOnScreenOnly", 1)) | int(
                getattr(Q, "kCGWindowListExcludeDesktopElements", 16)
            )
            infos = Q.CGWindowListCopyWindowInfo(opts, int(getattr(Q, "kCGNullWindowID", 0)))
            best = None
            for info in infos:
                owner = info.get("kCGWindowOwnerPID")
                if owner not in pids:
                    continue
                layer = info.get("kCGWindowLayer", 0)
                if layer not in (0, None):
                    continue
                b = info.get("kCGWindowBounds") or {}
                bw = float(b.get("Width", 0))
                bh = float(b.get("Height", 0))
                if bw < 200 or bh < 150:
                    continue
                name = info.get("kCGWindowName") or ""
                score = 1 if name == "Messages" else 0
                wid = int(info.get("kCGWindowNumber", 0))
                if best is None or score > best[0] or (score == best[0] and bw * bh > best[1] * best[2]):
                    best = (score, bw, bh, float(b.get("X", 0)), float(b.get("Y", 0)), wid)
            if best:
                _, bw, bh, bx, by, wid = best
                return (wid, bx, by, bw, bh)
        except Exception:
            return None
        return None

    def _macos_window_bounds_quartz(self, pids: list[int]) -> Optional[tuple[float, float, float, float]]:
        info = self._macos_window_quartz(pids)
        if info is None:
            return None
        _, bx, by, bw, bh = info
        return (bx, by, bw, bh)

    def _macos_window_bounds_osascript(self, pid: int) -> Optional[tuple[float, float, float, float]]:
        script = (
            'tell application "System Events"\n'
            f'  tell (first process whose unix id is {pid})\n'
            '    set p to position of window 1\n'
            '    set s to size of window 1\n'
            '    return ((item 1 of p) as string) & "," & ((item 2 of p) as string) & "," & '
            '((item 1 of s) as string) & "," & ((item 2 of s) as string)\n'
            '  end tell\n'
            'end tell'
        )
        try:
            res = run_cmd(["osascript", "-e", script], timeout=1.5)
            nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", res.stdout)]
            if len(nums) >= 4:
                return (nums[0], nums[1], nums[2], nums[3])
        except Exception:
            pass
        return None

    def _macos_find_window(
        self, pid: int, tree_pids: list[int], titlebar: Optional[float] = None
    ) -> Optional[WindowInfo]:
        handle: Optional[int] = None
        qinfo = self._macos_window_quartz(tree_pids)
        bounds = None
        method = "Quartz CGWindowList"
        if qinfo is not None:
            handle, bx, by, bw, bh = qinfo
            bounds = (bx, by, bw, bh)
        if bounds is None:
            bounds = self._macos_window_bounds_osascript(pid)
            method = "osascript System Events"
        if bounds is None:
            # Documented last-resort heuristic: wait until the process exists and
            # assume the default 1080x720 content window centered on the screen.
            try:
                proc = psutil.Process(pid)
                if proc.status() == psutil.STATUS_ZOMBIE:
                    return None
            except Exception:
                return None
            logical = macos_logical_screen() or (1920, 1080)
            tw, th = content_size("macos")
            bx = max(0.0, (logical[0] - tw) / 2.0)
            by = max(0.0, (logical[1] - th) / 2.0)
            bounds = (bx, by, float(tw), float(th))
            method = "psutil fd heuristic + default centered bounds"
        bx, by, bw, bh = bounds
        # CGWindowList/System Events bounds are the window frame, titlebar included.
        # Apps launch at their default content height, so the difference is the
        # titlebar height for this window; the content width equals the frame width.
        tw, th = content_size("macos")
        if titlebar is None:
            titlebar = max(0.0, bh - float(th))
        titlebar = max(0.0, min(titlebar, max(0.0, bh - 1.0)))
        cx = bx
        cy = by + titlebar
        cw = bw
        ch = bh - titlebar
        return WindowInfo(
            handle=handle,
            client_x=cx,
            client_y=cy,
            client_w=cw,
            client_h=ch,
            outer_x=bx,
            outer_y=by,
            outer_w=bw,
            outer_h=bh,
            method=method,
            titlebar_h=titlebar,
        )

    def _windows_enum_windows(self, pids: list[int]) -> list[tuple[int, str, int, int, int, int]]:
        try:
            user32 = ctypes.windll.user32
        except Exception:
            return []
        from ctypes import wintypes

        LPARAM_T = getattr(wintypes, "LPARAM", ctypes.c_ssize_t)
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, LPARAM_T)
        user32.EnumWindows.argtypes = [WNDENUMPROC, LPARAM_T]
        user32.EnumWindows.restype = wintypes.BOOL
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        user32.GetWindowTextLengthW.restype = ctypes.c_int
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int
        user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.GetClientRect.restype = wintypes.BOOL
        user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        user32.ClientToScreen.restype = wintypes.BOOL
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.GetWindowRect.restype = wintypes.BOOL

        results: list[tuple[int, str, int, int, int, int]] = []

        def callback(hwnd, _lparam):
            try:
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value not in pids:
                    return True
                if not user32.IsWindowVisible(hwnd):
                    return True
                length = user32.GetWindowTextLengthW(hwnd)
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value
                cr = wintypes.RECT()
                user32.GetClientRect(hwnd, ctypes.byref(cr))
                cw, ch = cr.right - cr.left, cr.bottom - cr.top
                if cw < 200 or ch < 150:
                    return True
                pt = wintypes.POINT(0, 0)
                user32.ClientToScreen(hwnd, ctypes.byref(pt))
                wr = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(wr))
                results.append((int(hwnd), title, int(pt.x), int(pt.y), int(cw), int(ch)))
            except Exception:
                pass
            return True

        try:
            user32.EnumWindows(WNDENUMPROC(callback), 0)
        except Exception:
            pass
        return results

    def _windows_find_window(self, pid: int, tree_pids: list[int]) -> Optional[WindowInfo]:
        cands = self._windows_enum_windows(tree_pids)
        if not cands:
            return None
        cands.sort(key=lambda c: (0 if c[1] == "Messages" else 1, -(c[4] * c[5])))
        hwnd, title, cx, cy, cw, ch = cands[0]
        try:
            user32 = ctypes.windll.user32
            from ctypes import wintypes

            user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
            wr = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(wr))
            ox, oy, ow, oh = wr.left, wr.top, wr.right - wr.left, wr.bottom - wr.top
        except Exception:
            ox, oy, ow, oh = cx, cy, cw, ch
        return WindowInfo(
            handle=hwnd,
            client_x=float(cx),
            client_y=float(cy),
            client_w=float(cw),
            client_h=float(ch),
            outer_x=float(ox),
            outer_y=float(oy),
            outer_w=float(ow),
            outer_h=float(oh),
            method="EnumWindows + GetClientRect/ClientToScreen",
        )

    def place_window(self, win: WindowInfo, pid: int) -> WindowInfo:
        if self.platform == "linux":
            return self._linux_place(win)
        if self.platform == "macos":
            if self.input_backend == "cua-driver":
                return self._cua_place_window(win, pid)
            return self._macos_place(win, pid)
        return self._windows_place(win)

    def _linux_place(self, win: WindowInfo) -> WindowInfo:
        wid = str(win.handle)
        tw, th = content_size("linux")
        try:
            subprocess.run(["xdotool", "windowmove", wid, "0", "0"], timeout=2)
            subprocess.run(["xdotool", "windowsize", wid, str(tw), str(th)], timeout=2)
        except Exception as exc:
            raise MetricError(f"xdotool placement failed: {exc}") from exc
        deadline = time.time() + 3.0
        last = None
        while time.time() < deadline:
            geom = self._linux_window_geom(int(win.handle))
            if geom:
                last = geom
                if abs(geom[2] - tw) <= 1 and abs(geom[3] - th) <= 1:
                    # Let the WM settle the origin for one extra poll.
                    time.sleep(0.05)
                    geom2 = self._linux_window_geom(int(win.handle))
                    if geom2:
                        last = geom2
                    break
            time.sleep(0.03)
        if last is None:
            raise MetricError("window disappeared while placing it")
        try:
            subprocess.run(["xdotool", "windowactivate", "--sync", wid], timeout=2)
        except Exception:
            try:
                subprocess.run(["xdotool", "windowfocus", wid], timeout=2)
            except Exception:
                pass
        x, y, w, h = last
        return WindowInfo(
            handle=win.handle,
            client_x=x,
            client_y=y,
            client_w=w,
            client_h=h,
            outer_x=x,
            outer_y=y,
            outer_w=w,
            outer_h=h,
            method="xdotool windowmove/windowsize + XTranslateCoordinates",
        )

    def _macos_place(self, win: WindowInfo, pid: int) -> WindowInfo:
        # Best-effort move to the top-left below the menu bar; keep the app's
        # default 1080x720 content size. All coordinates come from measured bounds.
        try:
            script = (
                'tell application "System Events"\n'
                f'  tell (first process whose unix id is {pid})\n'
                '    set position of window 1 to {0, 25}\n'
                '  end tell\n'
                'end tell'
            )
            run_cmd(["osascript", "-e", script], timeout=1.5)
        except Exception:
            pass
        time.sleep(0.2)
        new_win = self._macos_find_window(pid, [pid])
        if new_win is None:
            return win
        try:
            subprocess.run(["osascript", "-e", 'tell application "System Events" to set frontmost of (first process whose unix id is %d) to true' % pid], timeout=1.5)
        except Exception:
            pass
        new_win.method = win.method
        return new_win

    def _windows_place(
        self, win: WindowInfo, size: Optional[tuple[int, int]] = None
    ) -> WindowInfo:
        target_w, target_h = size if size is not None else content_size("windows")
        try:
            user32 = ctypes.windll.user32
            from ctypes import wintypes

            user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
            user32.GetClientRect.restype = wintypes.BOOL
            user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
            user32.ClientToScreen.restype = wintypes.BOOL
            user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
            user32.GetWindowRect.restype = wintypes.BOOL
            user32.SetWindowPos.argtypes = [
                wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                ctypes.c_int, ctypes.c_int, ctypes.c_uint,
            ]
            user32.SetWindowPos.restype = wintypes.BOOL
            user32.SetForegroundWindow.argtypes = [wintypes.HWND]
            user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
            hwnd = win.handle
            SWP_NOZORDER = 0x0004
            SWP_NOACTIVATE = 0x0010
            for _ in range(4):
                cr = wintypes.RECT()
                user32.GetClientRect(hwnd, ctypes.byref(cr))
                cw, ch = cr.right - cr.left, cr.bottom - cr.top
                pt = wintypes.POINT(0, 0)
                user32.ClientToScreen(hwnd, ctypes.byref(pt))
                wr = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(wr))
                if abs(pt.x) <= 1 and abs(pt.y) <= 1 and abs(cw - target_w) <= 1 and abs(ch - target_h) <= 1:
                    break
                ww, wh = wr.right - wr.left, wr.bottom - wr.top
                new_x = wr.left - pt.x
                new_y = wr.top - pt.y
                new_w = ww + (target_w - cw)
                new_h = wh + (target_h - ch)
                user32.SetWindowPos(
                    hwnd, None, int(new_x), int(new_y), int(new_w), int(new_h),
                    SWP_NOZORDER | SWP_NOACTIVATE,
                )
                time.sleep(0.06)
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
            time.sleep(0.05)
            cr = wintypes.RECT()
            user32.GetClientRect(hwnd, ctypes.byref(cr))
            cw, ch = cr.right - cr.left, cr.bottom - cr.top
            pt = wintypes.POINT(0, 0)
            user32.ClientToScreen(hwnd, ctypes.byref(pt))
            wr = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(wr))
            return WindowInfo(
                handle=hwnd,
                client_x=float(pt.x),
                client_y=float(pt.y),
                client_w=float(cw),
                client_h=float(ch),
                outer_x=float(wr.left),
                outer_y=float(wr.top),
                outer_w=float(wr.right - wr.left),
                outer_h=float(wr.bottom - wr.top),
                method="SetWindowPos + GetClientRect/ClientToScreen",
            )
        except Exception as exc:
            raise MetricError(f"Windows placement failed: {exc}") from exc

    # -- input -------------------------------------------------------------

    def _macos_mouse_event(self, etype: int, x: float, y: float, button: int = 0) -> None:
        if self._cg is None:
            return
        ev = self._cg.CGEventCreateMouseEvent(
            None, etype, self._CGPoint(float(x), float(y)), button
        )
        if ev:
            self._cg.CGEventPost(0, ev)
            self._cf.CFRelease(ev)

    def _macos_key_event(self, keycode: int, down: bool) -> None:
        if self._cg is None:
            return
        ev = self._cg.CGEventCreateKeyboardEvent(None, keycode, bool(down))
        if ev:
            self._cg.CGEventPost(0, ev)
            self._cf.CFRelease(ev)

    def _x11_keycode_for(self, char: str) -> tuple[int, bool]:
        if not (0x20 <= ord(char) <= 0x7E):
            raise MetricError(f"cannot type non-ASCII character {char!r} on Linux")
        sym = ord(char)
        code = int(self._x11_lib.XKeysymToKeycode(self._x11_dpy, sym))
        if code == 0:
            raise MetricError(f"no X11 keycode for character {char!r}")
        need_shift = False
        if hasattr(self._x11_lib, "XkbKeycodeToKeysym"):
            try:
                base = int(self._x11_lib.XkbKeycodeToKeysym(self._x11_dpy, code, 0, 0))
                shifted = int(self._x11_lib.XkbKeycodeToKeysym(self._x11_dpy, code, 0, 1))
                need_shift = base != sym and shifted == sym
            except Exception:
                need_shift = char.isupper()
        return code, need_shift

    def _cua_local_point(self, x_abs: float, y_abs: float) -> tuple[float, float]:
        win = self._cua_window
        if win is None or self._cua_target is None:
            raise MetricError("cua-driver window target is not set")
        # get_window_state captures the whole window frame (titlebar included),
        # so cua-driver pixel coordinates are relative to the outer window
        # origin, not the content origin below the titlebar.
        return (float(x_abs) - win.outer_x, float(y_abs) - win.outer_y)

    def move_pointer(self, x: float, y: float) -> None:
        self._last_pointer = (float(x), float(y))
        self._last_pointer_set = True
        if self.platform == "macos" and self.input_backend == "cua-driver":
            # Background path: never move the user's real pointer. Actions
            # carry window-local coordinates to cua-driver instead.
            return
        if self.platform == "linux":
            if self._xtest_ready:
                self._xtst.XTestFakeMotionEvent(
                    self._x11_dpy, 0, int(round(x)), int(round(y)), 0
                )
                self._x11_lib.XFlush(self._x11_dpy)
                return
            subprocess.run(
                ["xdotool", "mousemove", str(int(round(x))), str(int(round(y)))],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2,
            )
        elif self.platform == "macos":
            self._macos_mouse_event(5, x, y)  # kCGEventMouseMoved
        else:
            try:
                ctypes.windll.user32.SetCursorPos(int(round(x)), int(round(y)))
            except Exception:
                pass

    def click_here(self) -> float:
        """Click at the current pointer position; return when the press is delivered."""
        if self.platform == "linux":
            if self._xtest_ready:
                self._x11_lib.XSync(self._x11_dpy, 0)
                t = time.perf_counter()
                self._xtst.XTestFakeButtonEvent(self._x11_dpy, 1, 1, 0)
                self._xtst.XTestFakeButtonEvent(self._x11_dpy, 1, 0, 0)
                self._x11_lib.XFlush(self._x11_dpy)
                return t
            t = time.perf_counter()
            subprocess.run(
                ["xdotool", "click", "1"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2,
            )
            return t
        if self.platform == "macos":
            if self.input_backend == "cua-driver":
                if self._cua_target is None:
                    raise MetricError("cua-driver window target is not set")
                pid, wid = self._cua_target
                x, y = self._last_pointer
                lx, ly = self._cua_local_point(x, y)
                result = self._cua_call(
                    "click",
                    {
                        "pid": pid,
                        "window_id": wid,
                        "x": lx,
                        "y": ly,
                        "button": "left",
                        "count": 1,
                        "delivery_mode": "background",
                        "post_action_wait": "none",
                    },
                    timeout=15.0,
                    action="click",
                )
                return result.delivered
            x, y = self._last_pointer
            t = time.perf_counter()
            self._macos_mouse_event(1, x, y)  # kCGEventLeftMouseDown
            time.sleep(0.01)
            self._macos_mouse_event(2, x, y)  # kCGEventLeftMouseUp
            return t
        t = time.perf_counter()
        try:
            user32 = ctypes.windll.user32
            user32.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
            time.sleep(0.01)
            user32.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP
        except Exception:
            pass
        return t

    def click(self, x: float, y: float) -> float:
        self.move_pointer(x, y)
        time.sleep(0.03)
        return self.click_here()

    def type_text(self, text: str) -> float:
        if self.platform == "linux":
            if self._xtest_ready:
                t = time.perf_counter()
                for ch in text:
                    code, need_shift = self._x11_keycode_for(ch)
                    if need_shift and self._shift_keycode:
                        self._xtst.XTestFakeKeyEvent(self._x11_dpy, self._shift_keycode, 1, 0)
                    self._xtst.XTestFakeKeyEvent(self._x11_dpy, code, 1, 0)
                    self._xtst.XTestFakeKeyEvent(self._x11_dpy, code, 0, 0)
                    if need_shift and self._shift_keycode:
                        self._xtst.XTestFakeKeyEvent(self._x11_dpy, self._shift_keycode, 0, 0)
                    self._x11_lib.XFlush(self._x11_dpy)
                    time.sleep(0.006)
                    t = time.perf_counter()
                return t
            t = time.perf_counter()
            subprocess.run(
                ["xdotool", "type", "--delay", "12", "--", text],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
            )
            return t
        if self.platform == "macos":
            if self.input_backend == "cua-driver":
                if self._cua_target is None:
                    raise MetricError("cua-driver window target is not set")
                pid, wid = self._cua_target
                args: dict[str, Any] = {
                    "pid": pid,
                    "window_id": wid,
                    "text": text,
                    "literal": True,
                    "delivery_mode": "background",
                    "post_action_wait": "none",
                }
                if self._last_pointer_set:
                    lx, ly = self._cua_local_point(*self._last_pointer)
                    args["x"] = lx
                    args["y"] = ly
                result = self._cua_call(
                    "type_text", args, timeout=20.0, action="type_text"
                )
                return result.delivered
            keycodes = {
                "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7,
                "c": 8, "v": 9, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15,
                "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22,
                "5": 23, "=": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29,
                "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35, "l": 37,
                "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44,
                "n": 45, "m": 46, ".": 47, " ": 49,
            }
            t = time.perf_counter()
            for ch in text:
                if ch in keycodes and self._cg is not None:
                    kc = keycodes[ch]
                    self._macos_key_event(kc, True)
                    time.sleep(0.006)
                    self._macos_key_event(kc, False)
                    time.sleep(0.006)
                elif self._cg is not None:
                    for down in (True, False):
                        ev = self._cg.CGEventCreateKeyboardEvent(None, 0, down)
                        if ev:
                            buf = (ctypes.c_uint16 * 1)(ord(ch))
                            self._cg.CGEventKeyboardSetUnicodeString(
                                ev, 1, ctypes.cast(buf, ctypes.c_void_p)
                            )
                            self._cg.CGEventPost(0, ev)
                            self._cf.CFRelease(ev)
                        time.sleep(0.006)
                t = time.perf_counter()
            return t
        self._windows_send_unicode(text)
        return time.perf_counter()

    def press_enter(self) -> float:
        if self.platform == "linux":
            if self._xtest_ready:
                code = int(self._x11_lib.XKeysymToKeycode(self._x11_dpy, 0xFF0D))
                self._x11_lib.XSync(self._x11_dpy, 0)
                t = time.perf_counter()
                self._xtst.XTestFakeKeyEvent(self._x11_dpy, code, 1, 0)
                self._xtst.XTestFakeKeyEvent(self._x11_dpy, code, 0, 0)
                self._x11_lib.XFlush(self._x11_dpy)
                return t
            t = time.perf_counter()
            subprocess.run(
                ["xdotool", "key", "Return"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2,
            )
            return t
        if self.platform == "macos":
            if self.input_backend == "cua-driver":
                if self._cua_target is None:
                    raise MetricError("cua-driver window target is not set")
                pid, wid = self._cua_target
                args: dict[str, Any] = {
                    "pid": pid,
                    "window_id": wid,
                    "key": "return",
                    "delivery_mode": "background",
                    "post_action_wait": "none",
                }
                if self._last_pointer_set:
                    lx, ly = self._cua_local_point(*self._last_pointer)
                    args["x"] = lx
                    args["y"] = ly
                result = self._cua_call(
                    "press_key", args, timeout=15.0, action="press_enter"
                )
                return result.delivered
            t = time.perf_counter()
            self._macos_key_event(36, True)  # kVK_Return
            time.sleep(0.01)
            self._macos_key_event(36, False)
            return t
        t = time.perf_counter()
        self._windows_send_vk(0x0D)
        return t

    def press_key(self, name: str) -> float:
        """Press one named key: backspace, escape, delete or tab."""
        keysyms = {"backspace": 0xFF08, "escape": 0xFF1B, "delete": 0xFFFF, "tab": 0xFF09}
        keys = {
            "backspace": ("BackSpace", 51, 0x08),
            "escape": ("Escape", 53, 0x1B),
            "delete": ("Delete", 117, 0x2E),
            "tab": ("Tab", 48, 0x09),
        }
        if name not in keys:
            raise MetricError(f"unknown key {name}")
        xkey, mac_kc, vk = keys[name]
        if self.platform == "linux":
            if self._xtest_ready:
                code = int(self._x11_lib.XKeysymToKeycode(self._x11_dpy, keysyms[name]))
                self._x11_lib.XSync(self._x11_dpy, 0)
                t = time.perf_counter()
                self._xtst.XTestFakeKeyEvent(self._x11_dpy, code, 1, 0)
                self._xtst.XTestFakeKeyEvent(self._x11_dpy, code, 0, 0)
                self._x11_lib.XFlush(self._x11_dpy)
                return t
            t = time.perf_counter()
            subprocess.run(
                ["xdotool", "key", xkey],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2,
            )
            return t
        if self.platform == "macos":
            if self.input_backend == "cua-driver":
                if self._cua_target is None:
                    raise MetricError("cua-driver window target is not set")
                pid, wid = self._cua_target
                key_name = {
                    "backspace": "backspace",
                    "escape": "escape",
                    "delete": "delete",
                    "tab": "tab",
                }[name]
                result = self._cua_call(
                    "press_key",
                    {
                        "pid": pid,
                        "window_id": wid,
                        "key": key_name,
                        "delivery_mode": "background",
                        "post_action_wait": "none",
                    },
                    timeout=15.0,
                    action=f"press_key:{key_name}",
                )
                return result.delivered
            t = time.perf_counter()
            self._macos_key_event(mac_kc, True)
            time.sleep(0.01)
            self._macos_key_event(mac_kc, False)
            return t
        t = time.perf_counter()
        self._windows_send_vk(vk)
        return t

    def resize_client(
        self, win: WindowInfo, pid: int, w: int, h: int
    ) -> Optional[WindowInfo]:
        """Resize the app window's client area; None when the host cannot.

        The reason for a refusal is kept in self.resize_error."""
        self.resize_error: Optional[str] = None
        if self.platform == "linux":
            wid = str(win.handle)
            try:
                subprocess.run(["xdotool", "windowsize", wid, str(w), str(h)], timeout=2)
            except Exception as exc:
                self.resize_error = f"xdotool windowsize failed: {exc}"
                return None
            deadline = time.time() + 2.5
            last = None
            while time.time() < deadline:
                geom = self._linux_window_geom(int(win.handle))
                if geom:
                    last = geom
                    if abs(geom[2] - w) <= 2 and abs(geom[3] - h) <= 2:
                        break
                time.sleep(0.03)
            if last is None:
                self.resize_error = "window disappeared while resizing"
                return None
            x, y, cw, ch = last
            if abs(cw - w) > 3 or abs(ch - h) > 3:
                self.resize_error = f"window is {int(cw)}x{int(ch)} after resize"
                return None
            return WindowInfo(
                handle=win.handle, client_x=x, client_y=y, client_w=cw, client_h=ch,
                outer_x=x, outer_y=y, outer_w=cw, outer_h=ch, method=win.method,
            )
        if self.platform == "windows":
            try:
                placed = self._windows_place(win, (w, h))
            except Exception as exc:
                self.resize_error = f"SetWindowPos failed: {exc}"
                return None
            if abs(placed.client_w - w) > 3 or abs(placed.client_h - h) > 3:
                self.resize_error = f"client is {int(placed.client_w)}x{int(placed.client_h)} after resize"
                return None
            return placed
        outer_h = int(round(h + win.titlebar_h))
        script = (
            'tell application "System Events"\n'
            f'  tell (first process whose unix id is {pid})\n'
            f'    set size of window 1 to {{{w}, {outer_h}}}\n'
            '  end tell\n'
            'end tell'
        )
        try:
            res = subprocess.run(
                ["osascript", "-e", script], capture_output=True, text=True, timeout=3
            )
        except Exception as exc:
            self.resize_error = f"osascript failed: {exc}"
            return None
        if res.returncode != 0:
            detail = (res.stderr or res.stdout or "").strip().replace("\n", " ")[:160]
            self.resize_error = f"System Events refused (exit {res.returncode}): {detail}"
            return None
        time.sleep(0.3)
        new_win = self._macos_find_window(pid, [pid], titlebar=win.titlebar_h)
        if new_win is None:
            self.resize_error = "window disappeared after resize"
            return None
        if abs(new_win.client_w - w) > 4 or abs(new_win.client_h - h) > 4:
            self.resize_error = (
                f"outer resize gave client {int(new_win.client_w)}x{int(new_win.client_h)}, wanted {w}x{h}"
            )
            return None
        new_win.method = win.method
        return new_win

    def _windows_send_unicode(self, text: str) -> None:
        try:
            from ctypes import wintypes

            ULONG_PTR = ctypes.c_size_t

            class KEYBDINPUT(ctypes.Structure):
                _fields_ = [
                    ("wVk", wintypes.WORD),
                    ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD),
                    ("dwExtraInfo", ULONG_PTR),
                ]

            class MOUSEINPUT(ctypes.Structure):
                _fields_ = [
                    ("dx", wintypes.LONG),
                    ("dy", wintypes.LONG),
                    ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD),
                    ("dwExtraInfo", ULONG_PTR),
                ]

            class _INPUTUNION(ctypes.Union):
                _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]

            class INPUT(ctypes.Structure):
                _anonymous_ = ("u",)
                _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

            user32 = ctypes.windll.user32
            user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
            user32.SendInput.restype = wintypes.UINT
            KEYEVENTF_KEYUP = 0x0002
            KEYEVENTF_UNICODE = 0x0004
            inputs = []
            for ch in text:
                for flags in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
                    inp = INPUT()
                    inp.type = 1  # INPUT_KEYBOARD
                    inp.ki = KEYBDINPUT(0, ord(ch), flags, 0, 0)
                    inputs.append(inp)
                time.sleep(0.004)
            if inputs:
                arr = (INPUT * len(inputs))(*inputs)
                user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
        except Exception:
            pass

    def _windows_send_vk(self, vk: int) -> None:
        try:
            from ctypes import wintypes

            ULONG_PTR = ctypes.c_size_t

            class KEYBDINPUT(ctypes.Structure):
                _fields_ = [
                    ("wVk", wintypes.WORD),
                    ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD),
                    ("dwExtraInfo", ULONG_PTR),
                ]

            class MOUSEINPUT(ctypes.Structure):
                _fields_ = [
                    ("dx", wintypes.LONG),
                    ("dy", wintypes.LONG),
                    ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD),
                    ("dwExtraInfo", ULONG_PTR),
                ]

            class _INPUTUNION(ctypes.Union):
                _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]

            class INPUT(ctypes.Structure):
                _anonymous_ = ("u",)
                _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

            user32 = ctypes.windll.user32
            user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
            user32.SendInput.restype = wintypes.UINT
            KEYEVENTF_KEYUP = 0x0002
            inputs = []
            for flags in (0, KEYEVENTF_KEYUP):
                inp = INPUT()
                inp.type = 1
                inp.ki = KEYBDINPUT(vk, 0, flags, 0, 0)
                inputs.append(inp)
            arr = (INPUT * len(inputs))(*inputs)
            user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
        except Exception:
            pass

    def wheel_step(self) -> None:
        if self.platform == "linux":
            if self._xtst is not None and self._x11_dpy is not None:
                self._xtst.XTestFakeButtonEvent(self._x11_dpy, 5, 1, 0)
                self._xtst.XTestFakeButtonEvent(self._x11_dpy, 5, 0, 0)
                self._x11_lib.XFlush(self._x11_dpy)
                return
            subprocess.run(
                ["xdotool", "click", "5"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1,
            )
        elif self.platform == "macos":
            if self.input_backend == "cua-driver":
                if self._cua_target is None:
                    raise MetricError("cua-driver window target is not set")
                pid, wid = self._cua_target
                if self._last_pointer_set:
                    lx, ly = self._cua_local_point(*self._last_pointer)
                else:
                    win = self._cua_window
                    lx = (win.outer_w / 2.0) if win is not None else 400.0
                    ly = (win.outer_h / 2.0) if win is not None else 300.0
                result = self._cua_call(
                    "scroll",
                    {
                        "pid": pid,
                        "window_id": wid,
                        "x": lx,
                        "y": ly,
                        "direction": "down",
                        "by": "line",
                        "amount": 1,
                        "delivery_mode": "background",
                        "post_action_wait": "none",
                    },
                    timeout=3.0,
                    action="scroll",
                    record=False,
                )
                return result.delivered
            if self._cg is not None:
                if hasattr(self._cg, "CGEventCreateScrollWheelEvent2"):
                    ev = self._cg.CGEventCreateScrollWheelEvent2(None, 0, 1, -200, 0, 0)
                else:
                    ev = self._cg.CGEventCreateScrollWheelEvent(None, 0, 1, -200)
                if ev:
                    self._cg.CGEventPost(0, ev)
                    self._cf.CFRelease(ev)
        else:
            try:
                user32 = ctypes.windll.user32
                user32.mouse_event.argtypes = [
                    ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
                    ctypes.c_uint32, ctypes.c_size_t,
                ]
                user32.mouse_event(0x0800, 0, 0, ctypes.c_uint32((-200) & 0xFFFFFFFF), 0)
            except Exception:
                pass

    def press_button(self, x: float, y: float) -> None:
        self.click(x, y)


# ---------------------------------------------------------------------------
# Peak memory sampler


class PeakSampler(threading.Thread):
    def __init__(
        self,
        backend: PlatformBackend,
        pid: int,
        launch_wall: float,
        t0_mono: float,
        bundle_path: Optional[Path],
        interval: float = 0.1,
    ):
        super().__init__(daemon=True)
        self.backend = backend
        self.pid = pid
        self.launch_wall = launch_wall
        self.t0_mono = t0_mono
        self.bundle_path = bundle_path
        self.interval = interval
        self.stop_event = threading.Event()
        self.max_bytes: Optional[int] = None
        self.max_at_ms: Optional[float] = None
        self.max_process_count: Optional[int] = None
        self.samples = 0
        self.sample_times: list[float] = []
        self.errors: list[str] = []

    def run(self) -> None:
        next_t = time.perf_counter()
        while not self.stop_event.is_set():
            try:
                now = time.perf_counter()
                res = self.backend.tree_memory(self.pid, self.launch_wall, self.bundle_path)
                if res is not None:
                    self.samples += 1
                    self.sample_times.append(now)
                    if self.max_bytes is None or res["bytes"] > self.max_bytes:
                        self.max_bytes = res["bytes"]
                        self.max_at_ms = (now - self.t0_mono) * 1000.0
                        self.max_process_count = res["process_count"]
            except Exception as exc:
                if len(self.errors) < 5:
                    self.errors.append(f"{type(exc).__name__}: {exc}")
            next_t += self.interval
            wait = next_t - time.perf_counter()
            if wait > 0:
                self.stop_event.wait(wait)
            else:
                next_t = time.perf_counter()

    def stop(self, timeout: float = 3.0) -> None:
        self.stop_event.set()
        self.join(timeout=timeout)

    def achieved_interval_ms(self) -> Optional[float]:
        if len(self.sample_times) < 2:
            return None
        deltas = [
            (b - a) * 1000.0
            for a, b in zip(self.sample_times, self.sample_times[1:])
        ]
        return statistics.median(deltas)


class LaunchPidWatcher(threading.Thread):
    """Find a just-launched macOS app process while launch_app is in flight.

    cua-driver's launch_app blocks until the window exists, so waiting for its
    reply would miss the start of the launch memory window. This watcher looks
    for a new process whose executable lives inside the bundle and starts the
    peak sampler as soon as the process appears.
    """

    def __init__(
        self,
        backend: PlatformBackend,
        bundle_path: Path,
        launch_wall: float,
        t0_mono: float,
    ):
        super().__init__(daemon=True)
        self.backend = backend
        self.bundle_path = bundle_path
        self.launch_wall = launch_wall
        self.t0_mono = t0_mono
        self.stop_event = threading.Event()
        self.pid: Optional[int] = None
        self.sampler: Optional[PeakSampler] = None

    def run(self) -> None:
        prefixes = {str(self.bundle_path) + os.sep}
        try:
            prefixes.add(os.path.realpath(str(self.bundle_path)) + os.sep)
        except OSError:
            pass
        while not self.stop_event.is_set():
            try:
                for proc in psutil.process_iter(["pid", "create_time"]):
                    try:
                        info = proc.info
                        if (info.get("create_time") or 0.0) < self.launch_wall - 2.0:
                            continue
                        exe = proc.exe()
                        if any(exe.startswith(prefix) for prefix in prefixes):
                            self.pid = int(info["pid"])
                            break
                    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                        continue
            except Exception:
                pass
            if self.pid is not None:
                self.sampler = PeakSampler(
                    self.backend,
                    self.pid,
                    self.launch_wall,
                    self.t0_mono,
                    self.bundle_path,
                    interval=0.1,
                )
                self.sampler.start()
                return
            self.stop_event.wait(0.05)

    def stop(self) -> None:
        self.stop_event.set()
        self.join(timeout=1.0)


# ---------------------------------------------------------------------------
# App definitions, builds and sizes


@dataclass
class AppPaths:
    app: str
    executable: Path
    executable_rel: str
    size_target: Path
    size_target_rel: str
    is_dir_size: bool
    bundle_path: Optional[Path]
    build_command: str
    build_steps: list[tuple[Path, list[str]]]
    flutter_target: Optional[str] = None


def resolve_app_paths(
    app: str, platform: str, apps_dir: Path, repo_root: Path
) -> AppPaths:
    def under(rel: str) -> Path:
        return apps_dir / rel

    if app == "oneg":
        if platform == "linux":
            exe_rel = ".oneg/linux/release/messages/Messages"
            size_rel = ".oneg/linux/release/messages"
        elif platform == "macos":
            exe_rel = ".oneg/macos/release/messages/Messages.app/Contents/MacOS/Messages"
            size_rel = ".oneg/macos/release/messages/Messages.app"
        else:
            exe_rel = ".oneg/windows/release/messages/Messages.exe"
            size_rel = ".oneg/windows/release/messages"
        build_command = f"bash tools/build {platform} release examples/messages"
        build_steps = [
            (
                repo_root,
                ["bash", "tools/build", platform, "release", "examples/messages"],
            )
        ]
        bundle = (
            under(".oneg/macos/release/messages/Messages.app")
            if platform == "macos"
            else None
        )
        return AppPaths(
            app=app,
            executable=under(exe_rel),
            executable_rel=exe_rel,
            size_target=under(size_rel),
            size_target_rel=size_rel,
            is_dir_size=True,
            bundle_path=bundle,
            build_command=build_command,
            build_steps=build_steps,
        )

    if app == "electron":
        if platform == "linux":
            exe_rel = "bench/messages/electron/dist/Messages-linux-x64/Messages"
            size_rel = "bench/messages/electron/dist/Messages-linux-x64"
            bundle = None
        elif platform == "macos":
            arch = "arm64" if _platform.machine().lower() in ("arm64", "aarch64") else "x64"
            chosen = f"Messages-darwin-{arch}"
            for cand in ("Messages-darwin-arm64", "Messages-darwin-x64"):
                if (under("bench/messages/electron/dist") / cand).exists():
                    chosen = cand
                    break
            exe_rel = f"bench/messages/electron/dist/{chosen}/Messages.app/Contents/MacOS/Messages"
            size_rel = f"bench/messages/electron/dist/{chosen}"
            bundle = under(f"bench/messages/electron/dist/{chosen}/Messages.app")
        else:
            exe_rel = "bench/messages/electron/dist/Messages-win32-x64/Messages.exe"
            size_rel = "bench/messages/electron/dist/Messages-win32-x64"
            bundle = None
        electron_dir = repo_root / "bench/messages/electron"
        build_command = "cd bench/messages/electron && npm ci && npm run build"
        build_steps = [
            (electron_dir, ["npm", "ci"]),
            (electron_dir, ["npm", "run", "build"]),
        ]
        return AppPaths(
            app=app,
            executable=under(exe_rel),
            executable_rel=exe_rel,
            size_target=under(size_rel),
            size_target_rel=size_rel,
            is_dir_size=True,
            bundle_path=bundle,
            build_command=build_command,
            build_steps=build_steps,
        )

    if app == "tauri":
        tauri_dir = repo_root / "bench/messages/tauri"
        if platform == "macos":
            exe_rel = (
                "bench/messages/tauri/target/release/bundle/macos/Messages.app"
                "/Contents/MacOS/messages"
            )
            size_rel = "bench/messages/tauri/target/release/bundle/macos/Messages.app"
            bundle = under(size_rel)
            build_command = (
                "cd bench/messages/tauri && npx --yes @tauri-apps/cli@2.13.1 "
                "build --bundles app --ci --no-sign"
            )
            build_steps = [
                (
                    tauri_dir,
                    [
                        "npx", "--yes", "@tauri-apps/cli@2.13.1", "build",
                        "--bundles", "app", "--ci", "--no-sign",
                    ],
                )
            ]
            return AppPaths(
                app=app,
                executable=under(exe_rel),
                executable_rel=exe_rel,
                size_target=under(size_rel),
                size_target_rel=size_rel,
                is_dir_size=True,
                bundle_path=bundle,
                build_command=build_command,
                build_steps=build_steps,
            )
        if platform == "windows":
            exe_rel = "bench/messages/tauri/target/release/messages.exe"
        else:
            exe_rel = "bench/messages/tauri/target/release/messages"
        build_command = "cd bench/messages/tauri && cargo build --release --locked"
        build_steps = [(tauri_dir, ["cargo", "build", "--release", "--locked"])]
        return AppPaths(
            app=app,
            executable=under(exe_rel),
            executable_rel=exe_rel,
            size_target=under(exe_rel),
            size_target_rel=exe_rel,
            is_dir_size=False,
            bundle_path=None,
            build_command=build_command,
            build_steps=build_steps,
        )

    if app == "flutter":
        if platform == "linux":
            exe_rel = "bench/messages/flutter/generated/build/linux/x64/release/bundle/messages"
            size_rel = "bench/messages/flutter/generated/build/linux/x64/release/bundle"
            bundle = None
        elif platform == "macos":
            exe_rel = "bench/messages/flutter/generated/build/macos/Build/Products/Release/messages.app/Contents/MacOS/messages"
            size_rel = "bench/messages/flutter/generated/build/macos/Build/Products/Release/messages.app"
            bundle = under(size_rel)
        else:
            exe_rel = "bench/messages/flutter/generated/build/windows/x64/runner/Release/messages.exe"
            size_rel = "bench/messages/flutter/generated/build/windows/x64/runner/Release"
            bundle = None
        flutter_dir = repo_root / "bench/messages/flutter"
        generated = flutter_dir / "generated"
        py = "python3" if shutil.which("python3") else sys.executable
        flutter_target = platform
        build_command = (
            "cd bench/messages/flutter && python3 prepare.py && cd generated && "
            f"flutter build {flutter_target} --release"
        )
        build_steps = [
            (flutter_dir, [py, "prepare.py"]),
            (generated, ["flutter", "build", flutter_target, "--release"]),
        ]
        return AppPaths(
            app=app,
            executable=under(exe_rel),
            executable_rel=exe_rel,
            size_target=under(size_rel),
            size_target_rel=size_rel,
            is_dir_size=True,
            bundle_path=bundle,
            build_command=build_command,
            build_steps=build_steps,
            flutter_target=flutter_target,
        )

    raise MetricError(f"unknown app {app}")


def run_build(app_paths: AppPaths) -> None:
    print(f"[build] {app_paths.app}: {app_paths.build_command}", flush=True)
    for cwd, argv in app_paths.build_steps:
        cmd = list(argv)
        if os.name == "nt" and cmd and cmd[0] in ("npm", "flutter", "cargo"):
            if cmd[0] == "cargo":
                cargo = shutil.which("cargo")
                if cargo:
                    cmd[0] = cargo
            else:
                cmd = ["cmd", "/c"] + cmd
        if cmd[0] == "bash" and not shutil.which("bash"):
            raise BuildError("bash is required to build oneg")
        if cmd[0] == "python3" and not shutil.which("python3"):
            cmd[0] = sys.executable
        env = os.environ.copy()
        if app_paths.app == "flutter" and app_paths.flutter_target == "macos":
            # Build the same single architecture as ONeg, Electron and Tauri
            # on Apple Silicon (Flutter release builds default to universal).
            env["FLUTTER_MACOS_ARM64_ONLY"] = "true"
        res = subprocess.run(cmd, cwd=str(cwd), env=env)
        if res.returncode != 0:
            raise BuildError(
                f"build step failed ({res.returncode}): {' '.join(argv)} (cwd {cwd})"
            )


def measure_unpacked_bytes(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    total = 0
    for root, dirs, files in os.walk(path, followlinks=False):
        for name in files:
            fp = Path(root) / name
            try:
                st = fp.lstat()
            except OSError:
                continue
            if fp.is_symlink():
                continue
            total += st.st_size
    return total


def measure_compressed_size(path: Path, platform: str) -> tuple[int, str]:
    parent = path.parent
    name = path.name
    with tempfile.TemporaryDirectory(prefix="messages-size-") as td:
        out = Path(td) / (name + (".tar.xz" if platform == "linux" else ".zip"))
        if platform == "linux":
            if shutil.which("tar") and shutil.which("xz"):
                res = subprocess.run(
                    ["tar", "-C", str(parent), "-cJf", str(out), name],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )
                if res.returncode == 0 and out.exists():
                    return out.stat().st_size, "tar.xz preset 6 (tar -cJf)"
            # Python lzma preset 6 fallback.
            import tarfile

            with tarfile.open(out, "w:xz", preset=6) as tf:
                tf.add(str(path), arcname=name)
            return out.stat().st_size, "tar.xz preset 6 (python tarfile)"
        if platform == "macos":
            if shutil.which("ditto"):
                argv = ["ditto", "-c", "-k", "--sequesterRsrc"]
                if path.is_dir():
                    argv.append("--keepParent")
                argv += [str(path), str(out)]
                res = subprocess.run(argv, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                if res.returncode == 0 and out.exists():
                    return out.stat().st_size, "ditto -c -k --sequesterRsrc --keepParent (ZIP)"
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
                if path.is_dir():
                    for root, dirs, files in os.walk(path):
                        for fn in files:
                            fp = Path(root) / fn
                            zf.write(fp, str(Path(name) / fp.relative_to(path)))
                else:
                    zf.write(path, name)
            return out.stat().st_size, "python zipfile deflate fallback"
        # Windows
        if shutil.which("zip"):
            if path.is_dir():
                argv = ["zip", "-r", "-q", str(out), name]
            else:
                argv = ["zip", "-q", str(out), name]
            res = subprocess.run(argv, cwd=str(parent), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            if res.returncode == 0 and out.exists():
                return out.stat().st_size, "zip -r (deflate)"
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
            if path.is_dir():
                for root, dirs, files in os.walk(path):
                    for fn in files:
                        fp = Path(root) / fn
                        zf.write(fp, str(Path(name) / fp.relative_to(path)))
            else:
                zf.write(path, name)
        return out.stat().st_size, "python zipfile deflate fallback"


def measure_app_size(
    app_paths: AppPaths, platform: str
) -> tuple[Optional[int], Optional[int], Optional[str], Optional[str]]:
    """Return (download_bytes, unpacked_bytes, method, error)."""
    target = app_paths.size_target
    if not target.exists():
        return None, None, None, f"size target missing: {target}"
    try:
        unpacked = measure_unpacked_bytes(target)
        compressed, method = measure_compressed_size(target, platform)
        return compressed, unpacked, method, None
    except Exception as exc:
        return None, None, None, f"size measurement failed: {type(exc).__name__}: {exc}"


# ---------------------------------------------------------------------------
# Measurement run


def client_point(win: WindowInfo, x: float, y: float) -> tuple[float, float]:
    return (win.client_x + x, win.client_y + y)


def grab_thread(backend: PlatformBackend, win: WindowInfo) -> Frame:
    x, y, w, h = layout(backend.platform)["thread_rect"]
    return backend.shot.grab(win.client_x + x, win.client_y + y, w, h)


def content_origin(win: WindowInfo, platform: str) -> tuple[float, float]:
    """Screen origin of the app's client content (0,0 as drawn).

    On macOS the Messages apps use a hidden title bar and draw under it, so the
    content origin is the CGWindow frame origin, not frame + titlebar."""
    if platform == "macos" and win.outer_w > 0 and win.outer_h > 0:
        return (win.outer_x, win.outer_y)
    return (win.client_x, win.client_y)


def grab_content_frame(backend: PlatformBackend, win: WindowInfo) -> Frame:
    cx, cy = content_origin(win, backend.platform)
    geo = layout(backend.platform)
    return backend.shot.grab(cx, cy, geo["w"], geo["h"])


def ink_width(
    backend: PlatformBackend,
    frame: Frame,
    rect: tuple[float, float, float, float],
    background: tuple[int, int, int] = RAIL_RGB,
    tol: int = 25,
) -> int:
    crop = backend.shot.logical_crop(frame, *rect)
    ro, go, bo = crop.offsets()
    raw, stride, w, h = crop.raw, crop.stride, crop.width, crop.height
    lo: Optional[int] = None
    hi: Optional[int] = None
    for yy in range(h):
        base = yy * w * stride
        for xx in range(w):
            i = base + xx * stride
            if (
                abs(raw[i + ro] - background[0]) > tol
                or abs(raw[i + go] - background[1]) > tol
                or abs(raw[i + bo] - background[2]) > tol
            ):
                if lo is None or xx < lo:
                    lo = xx
                if hi is None or xx > hi:
                    hi = xx
    return (hi - lo + 1) if lo is not None and hi is not None else 0


def frame_pixel_rgb(
    backend: PlatformBackend, frame: Frame, x: float, y: float
) -> tuple[int, int, int]:
    crop = backend.shot.logical_crop(frame, x, y, 1, 1)
    ro, go, bo = crop.offsets()
    raw = crop.raw
    return (raw[ro], raw[go], raw[bo])


def header_widths(backend: PlatformBackend, frame: Frame) -> tuple[int, int]:
    geo = layout(backend.platform)
    return (
        ink_width(backend, frame, geo["title_crop"]),
        ink_width(backend, frame, geo["subtitle_crop"]),
    )


def color_near(rgb: tuple[int, int, int], target: tuple[int, int, int], tol: int = 12) -> bool:
    return (
        abs(rgb[0] - target[0]) <= tol
        and abs(rgb[1] - target[1]) <= tol
        and abs(rgb[2] - target[2]) <= tol
    )


def open_identity_snapshot(
    backend: PlatformBackend,
    win: WindowInfo,
    before_title: int,
    before_subtitle: int,
) -> dict[str, Any]:
    geo = layout(backend.platform)
    frame = grab_content_frame(backend, win)
    title_w, subtitle_w = header_widths(backend, frame)
    selected_rows: list[int] = []
    row_rgb: dict[str, list[int]] = {}
    for idx in (0, 1, 2):
        rgb = frame_pixel_rgb(backend, frame, 16.0, geo["row_centers"][idx][1])
        row_rgb[str(idx)] = list(rgb)
        # ONeg on Linux paints the hover surface over the selected row while the
        # pointer remains on it after the click; other apps keep the selected fill.
        if color_near(rgb, SELECTED_RGB, 12) or color_near(rgb, SURFACE_RGB, 12):
            selected_rows.append(idx)
    title_ratio = (title_w / before_title) if before_title > 0 else 0.0
    subtitle_ratio = (subtitle_w / before_subtitle) if before_subtitle > 0 else 0.0
    ok = (
        selected_rows == [1]
        and title_ratio >= OPEN_TITLE_WIDTH_RATIO_MIN
        and subtitle_ratio >= OPEN_SUBTITLE_WIDTH_RATIO_MIN
    )
    return {
        "ok": ok,
        "expected_chat": "Engineering",
        "expected_subtitle": "10000 messages",
        "expected_selected_row": 1,
        "selected_rows": selected_rows,
        "row_rgb": row_rgb,
        "title_width_before_px": before_title,
        "title_width_after_px": title_w,
        "title_width_ratio": round(title_ratio, 3),
        "subtitle_width_before_px": before_subtitle,
        "subtitle_width_after_px": subtitle_w,
        "subtitle_width_ratio": round(subtitle_ratio, 3),
    }


def save_debug_png(
    backend: PlatformBackend,
    debug_dir: Optional[Path],
    path: Path,
    frame: Optional[Frame] = None,
    region: Optional[tuple[float, float, float, float]] = None,
) -> Optional[str]:
    if debug_dir is None:
        return None
    try:
        if frame is None:
            if region is None:
                frame = backend.shot.grab_screen()
            else:
                frame = backend.shot.grab(*region)
        write_png(path, frame)
        return str(path)
    except Exception:
        return None


def wait_for_first_frame(
    backend: PlatformBackend,
    proc: subprocess.Popen,
    t0: float,
    baseline_screen: Frame,
    launch_wall: float,
    log_path: Path,
) -> tuple[WindowInfo, float, Frame, dict[str, Optional[float]]]:
    deadline = time.perf_counter() + FIRST_FRAME_TIMEOUT
    baseline_crop_cache: dict[tuple[int, int, int, int], Frame] = {}
    poll = backend._macos_poll_interval if backend.platform == "macos" else 0.005
    t_window: Optional[float] = None
    t_sidebar: Optional[float] = None
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            tail = read_file_tail(log_path)
            raise MetricError(
                f"app exited before first frame (code {proc.returncode}){': ' + tail if tail else ''}"
            )
        pids = backend.descendant_pids(proc.pid)
        win = backend.find_window(proc.pid, pids)
        if win is not None and win.client_w >= 250 and win.client_h >= 180:
            if t_window is None:
                t_window = time.perf_counter()
            key = (
                int(round(win.client_x)),
                int(round(win.client_y)),
                int(round(win.client_w)),
                int(round(win.client_h)),
            )
            base_crop = baseline_crop_cache.get(key)
            if base_crop is None:
                base_crop = backend.shot.crop_screen(
                    baseline_screen, win.client_x, win.client_y, win.client_w, win.client_h
                )
                baseline_crop_cache[key] = base_crop
            frame = backend.shot.grab(
                win.client_x, win.client_y, win.client_w, win.client_h
            )
            diff = mean_abs_diff(base_crop, frame, step=8)
            nonblank = frame_range_rgb(frame, step=8) > 6.0
            geo = layout(backend.platform)
            sidebar = backend.shot.logical_crop(frame, *geo["sidebar_crop"])
            sidebar_nonuniform = frame_range_rgb(sidebar, step=4) > SIDEBAR_RANGE_MIN
            thread = backend.shot.logical_crop(frame, *geo["thread_rect"])
            thread_nonuniform = frame_range_rgb(thread, step=4) > THREAD_RANGE_MIN
            if (
                diff > FIRST_FRAME_BASELINE_DIFF
                and nonblank
                and sidebar_nonuniform
                and t_sidebar is None
            ):
                t_sidebar = time.perf_counter()
            if (
                diff > FIRST_FRAME_BASELINE_DIFF
                and nonblank
                and sidebar_nonuniform
                and thread_nonuniform
            ):
                t_first = time.perf_counter()
                milestones = {
                    "window_ms": ((t_window - t0) * 1000.0) if t_window is not None else None,
                    "sidebar_ms": ((t_sidebar - t0) * 1000.0) if t_sidebar is not None else None,
                    "first_frame_ms": (t_first - t0) * 1000.0,
                }
                return win, t_first, frame, milestones
        time.sleep(poll)
    tail = read_file_tail(log_path)
    raise MetricError(
        f"timed out after {FIRST_FRAME_TIMEOUT:.0f}s waiting for first painted frame"
        + (f": {tail}" if tail else "")
    )


def poll_thread_settled(
    backend: PlatformBackend,
    win: WindowInfo,
    baseline: Frame,
    timeout: float,
    threshold: float = OPEN_DIFF_THRESHOLD,
) -> dict[str, Any]:
    """Wait for the thread pane to change and paint a settled, non-blank frame.

    Same rule for every app: the first frame whose crop differs from `baseline`
    marks the change, then the settled frame is the first non-blank frame that is
    followed by another non-blank frame within SETTLE_DIFF. This skips
    transitional frames (for example a cleared pane before bubbles paint)."""
    deadline = time.perf_counter() + timeout
    last_diff = 0.0
    first_change_t: Optional[float] = None
    first_change_frame: Optional[Frame] = None
    prev_nonblank: Optional[Frame] = None
    settled_t: Optional[float] = None
    settled_frame: Optional[Frame] = None
    settled_diff = 0.0
    while time.perf_counter() < deadline:
        now = time.perf_counter()
        frame = grab_thread(backend, win)
        d = mean_abs_diff(baseline, frame, step=8)
        last_diff = d
        blank = is_blank_frame(frame)
        if first_change_t is None and d > threshold:
            first_change_t = now
            first_change_frame = frame
        if first_change_t is not None:
            if blank:
                prev_nonblank = None
            else:
                if (
                    prev_nonblank is not None
                    and mean_abs_diff(prev_nonblank, frame, step=8) <= SETTLE_DIFF
                ):
                    settled_t = time.perf_counter()
                    settled_frame = frame
                    settled_diff = d
                    break
                prev_nonblank = frame
        time.sleep(0.004)
    return {
        "settled": settled_frame is not None and settled_t is not None,
        "t_settled": settled_t,
        "t_first_change": first_change_t,
        "frame": settled_frame,
        "first_frame": first_change_frame,
        "diff": settled_diff,
        "last_diff": last_diff,
        "timed_out": settled_frame is None,
    }


def settle_thread_frame(
    backend: PlatformBackend, win: WindowInfo, timeout: float = 1.0
) -> tuple[Frame, bool]:
    """Wait until two consecutive thread frames differ by <= SETTLE_DIFF."""
    deadline = time.perf_counter() + timeout
    prev = grab_thread(backend, win)
    while time.perf_counter() < deadline:
        time.sleep(0.012)
        frame = grab_thread(backend, win)
        if mean_abs_diff(prev, frame, step=8) <= SETTLE_DIFF:
            return frame, True
        prev = frame
    return prev, False


def send_wheel_steps(
    backend: PlatformBackend,
    steps: int,
    duration: float,
    notches_per_step: float,
    result: dict[str, Any],
    go: threading.Event,
    stop: Optional[threading.Event] = None,
) -> None:
    go.wait(timeout=2.0)
    start = time.perf_counter()
    times: list[float] = []
    driver_delays: list[float] = []
    errors: list[str] = []
    acc = 0.0
    sent = 0
    completed = False
    fatal_code: Optional[str] = None
    cua_mode = backend.input_backend == "cua-driver"
    for i in range(steps):
        if stop is not None and stop.is_set():
            break
        target = start + (i * duration / steps)
        wait = target - time.perf_counter()
        if wait > 0:
            if stop is None:
                time.sleep(wait)
            else:
                wait_end = time.perf_counter() + wait
                while time.perf_counter() < wait_end and not stop.is_set():
                    time.sleep(min(0.01, max(0.0, wait_end - time.perf_counter())))
            if stop is not None and stop.is_set():
                break
        acc += notches_per_step
        k = int(acc)
        acc -= k
        if k <= 0:
            continue
        t_before = time.perf_counter()
        for _ in range(k):
            if stop is not None and stop.is_set():
                break
            try:
                delivered_at = backend.wheel_step()
                sent += 1
                delay = getattr(backend, "_cua_last_driver_delay_ms", None)
                if cua_mode and delay is not None:
                    driver_delays.append(float(delay))
                times.append(float(delivered_at) if delivered_at is not None else t_before)
            except Exception as exc:
                if len(errors) < 5:
                    errors.append(f"{type(exc).__name__}: {exc}")
                code = getattr(exc, "code", None)
                if cua_mode:
                    fatal_code = str(code or type(exc).__name__)
                    break
        if fatal_code is not None:
            break
        if stop is not None and stop.is_set():
            break
    else:
        completed = True
    result["times"] = times
    result["errors"] = errors
    result["notches_sent"] = sent
    result["driver_delays_ms"] = driver_delays
    result["fatal_code"] = fatal_code
    result["completed"] = completed
    result["end"] = time.perf_counter()


def measure_scroll(
    backend: PlatformBackend,
    win: WindowInfo,
    debug_dir: Optional[Path],
    round_no: int,
    app_name: str,
) -> dict[str, Any]:
    # Return to the top first so wheel-down has 10,000 messages to travel.
    geo = layout(backend.platform)
    before_top = grab_thread(backend, win)
    top_x, top_y = client_point(win, *geo["top_button"])
    backend.click(top_x, top_y)
    top_click_delay = (
        backend._cua_last_driver_delay_ms
        if backend.input_backend == "cua-driver"
        else None
    )
    deadline = time.perf_counter() + 1.0
    moved = False
    while time.perf_counter() < deadline:
        frame = grab_thread(backend, win)
        if mean_abs_diff(before_top, frame, step=8) > SCROLL_DIFF_THRESHOLD:
            moved = True
            break
        time.sleep(0.01)
    time.sleep(0.08)
    frame_top, _ = settle_thread_frame(backend, win, timeout=0.8)

    cx, cy = client_point(win, *geo["thread_center"])
    backend.move_pointer(cx, cy)
    time.sleep(0.05)

    save_debug_png(
        backend,
        debug_dir,
        debug_dir / f"r{round_no}_{app_name}_scroll_start.png" if debug_dir else Path(),
    )

    # Calibrate wheel distance: one wheel step, measure how far the content moved,
    # then send fractional notches per 60 Hz step so every app travels the same
    # SCROLL_TARGET_PX_PER_STEP pixels per step.
    calib: dict[str, Any] = {
        "px_per_notch": None,
        "notches_per_step": 1.0,
        "expected_px_per_step": None,
        "settle_ms": None,
        "ok": False,
    }
    try:
        backend.wheel_step()
        if backend.input_backend == "cua-driver":
            calib["driver_delay_ms"] = backend._cua_last_driver_delay_ms
    except Exception as exc:
        calib["error"] = f"{type(exc).__name__}: {exc}"
        calib["code"] = getattr(exc, "code", None)
        if getattr(exc, "code", None) in ("background_unavailable", "refused", "screenshot_context_missing"):
            calib["background_unavailable"] = True
    cal_deadline = time.perf_counter() + 2.0
    prev_cal = frame_top
    moved_at: Optional[float] = None
    last_change: Optional[float] = None
    frame_cal: Optional[Frame] = None
    while time.perf_counter() < cal_deadline:
        time.sleep(0.004)
        fr = grab_thread(backend, win)
        now = time.perf_counter()
        if moved_at is None:
            if mean_abs_diff(frame_top, fr, step=8) > SCROLL_DIFF_THRESHOLD:
                moved_at = now
                last_change = now
                prev_cal = fr
        else:
            if mean_abs_diff(prev_cal, fr, step=8) > SETTLE_DIFF:
                last_change = now
                prev_cal = fr
            elif last_change is not None and now - last_change >= 0.10:
                frame_cal = fr
                break
    if frame_cal is not None and moved_at is not None and last_change is not None:
        settle_ms = (last_change - moved_at) * 1000.0
        shift, err = estimate_vertical_shift(row_profile(frame_top), row_profile(frame_cal))
        calib["settle_ms"] = settle_ms
        calib["corr_err"] = err
        if shift > 0:
            calib["px_per_notch"] = shift
            nps = SCROLL_TARGET_PX_PER_STEP / float(shift)
            nps = max(0.05, min(25.0, nps))
            calib["notches_per_step"] = nps
            calib["expected_px_per_step"] = shift * nps
            calib["ok"] = True
    notches_per_step = float(calib["notches_per_step"])
    cua_mode = backend.input_backend == "cua-driver"
    if cua_mode and (calib.get("background_unavailable") or not calib.get("ok")):
        if calib.get("background_unavailable"):
            reason = (
                "cua-driver background scroll unavailable: "
                + str(calib.get("error") or calib.get("code") or "refused")
            )
        else:
            reason = (
                "cua-driver background scroll calibration failed: "
                + str(calib.get("error") or "one wheel step did not move the thread")
            )
        return {
            "scroll_fps": None,
            "scroll_blank_pct": None,
            "scroll_blank_max_band_pct": None,
            "scroll_frames": 0,
            "scroll_distinct_frames": 0,
            "scroll_blank_frames": 0,
            "scroll_elapsed_s": 0.0,
            "scroll_capture_hz": 0.0,
            "scroll_send_hz": 0.0,
            "scroll_send_hz_actual": None,
            "scroll_fps_approximate": None,
            "scroll_top_click_moved": moved,
            "scroll_top_click_driver_delay_ms": top_click_delay,
            "scroll_send_errors": [reason],
            "scroll_notches_sent": 0,
            "scroll_px_per_notch": calib.get("px_per_notch"),
            "scroll_notches_per_step": notches_per_step,
            "scroll_expected_px_per_step": calib.get("expected_px_per_step"),
            "scroll_settle_ms": calib.get("settle_ms"),
            "scroll_calibration_ok": False,
            "scroll_calibration_error": calib.get("error") or reason,
            "scroll_calibration_driver_delay_ms": calib.get("driver_delay_ms"),
            "scroll_driver_delay_ms_median": None,
            "scroll_driver_delay_ms_max": None,
            "scroll_send_completed": False,
            "scroll_capture_max_gap_ms": None,
            "scroll_unpublishable_reason": reason,
        }

    steps = 120
    duration = 2.0
    period = 1.0 / SCROLL_CAPTURE_TARGET_HZ
    result: dict[str, Any] = {}
    go = threading.Event()
    stop = threading.Event()
    sender = threading.Thread(
        target=send_wheel_steps,
        args=(backend, steps, duration, notches_per_step, result, go, stop),
        daemon=True,
    )
    sender.start()
    start = time.perf_counter()
    go.set()

    frames = 0
    distinct = 0
    blank = 0
    max_band = 0.0
    prev: Optional[Frame] = None
    first_ts: Optional[float] = None
    last_ts: Optional[float] = None
    prev_capture_t: Optional[float] = None
    max_gap_ms = 0.0
    next_t = start
    end_limit = start + duration
    while True:
        now = time.perf_counter()
        if now >= end_limit:
            break
        if next_t > now:
            time.sleep(min(next_t - now, 0.02))
            continue
        t = time.perf_counter()
        frame = grab_thread(backend, win)
        if first_ts is None:
            first_ts = t
        if prev_capture_t is not None:
            gap_ms = (t - prev_capture_t) * 1000.0
            if gap_ms > max_gap_ms:
                max_gap_ms = gap_ms
        prev_capture_t = t
        last_ts = t
        frames += 1
        band = blank_band_pct(frame)
        if band > max_band:
            max_band = band
        if band >= BLANK_BAND_MIN_PCT:
            blank += 1
        if prev is not None and mean_abs_diff(prev, frame, step=8) > SCROLL_DIFF_THRESHOLD:
            distinct += 1
        prev = frame
        next_t += period
        if next_t < time.perf_counter() - period:
            next_t = time.perf_counter()

    sender.join(timeout=2.0)
    if sender.is_alive():
        stop.set()
        sender.join(timeout=4.0 if cua_mode else 1.0)
    if sender.is_alive():
        raise MetricError(
            "scroll sender did not stop after the capture window; refusing to reuse the "
            "cua-driver client concurrently"
        )
    notches_sent = result.get("notches_sent") or 0
    if not cua_mode and (not result.get("completed") or notches_sent < steps):
        raise MetricError(
            f"scroll input schedule incomplete: {notches_sent}/{steps} notches delivered"
        )
    elapsed = (last_ts - first_ts) if (first_ts is not None and last_ts is not None and last_ts > first_ts) else 0.0
    capture_hz = ((frames - 1) / elapsed) if (frames > 1 and elapsed > 0) else 0.0
    notch_hz = (notches_sent / duration) if duration > 0 else 0.0
    delivery_times = result.get("times") or []
    send_hz_actual: Optional[float] = None
    if cua_mode and len(delivery_times) >= 2:
        span = delivery_times[-1] - delivery_times[0]
        if span > 0:
            send_hz_actual = (len(delivery_times) - 1) / span
    delays = [float(d) for d in (result.get("driver_delays_ms") or [])]
    delay_median = statistics.median(delays) if delays else None
    delay_max = max(delays) if delays else None
    fps = (distinct / elapsed) if (elapsed > 0) else None
    blank_pct = (blank / frames * 100.0) if frames > 0 else None
    approximate = bool(capture_hz < SCROLL_APPROX_HZ or frames < 100)
    unpublishable_reason: Optional[str] = None
    if cua_mode:
        if result.get("fatal_code"):
            unpublishable_reason = (
                "cua-driver background scroll refused: "
                + str(result.get("fatal_code"))
                + (" (" + "; ".join(result.get("errors") or []) + ")" if result.get("errors") else "")
            )
        elif not result.get("completed"):
            unpublishable_reason = (
                "cua-driver background scroll did not complete 120 steps within the 2 s capture window"
            )
        elif send_hz_actual is not None and send_hz_actual < 45.0:
            unpublishable_reason = (
                f"cua-driver background scroll delivered {send_hz_actual:.1f} notches/s "
                "(< 45 Hz; input cadence differs from the native path)"
            )
        elif max_gap_ms > 150.0:
            unpublishable_reason = (
                f"scroll capture gap {max_gap_ms:.0f} ms suggests throttled frames"
            )
    return {
        "scroll_fps": fps,
        "scroll_blank_pct": blank_pct,
        "scroll_blank_max_band_pct": max_band if frames else None,
        "scroll_frames": frames,
        "scroll_distinct_frames": distinct,
        "scroll_blank_frames": blank,
        "scroll_elapsed_s": elapsed,
        "scroll_capture_hz": capture_hz,
        "scroll_send_hz": notch_hz,
        "scroll_send_hz_actual": send_hz_actual,
        "scroll_fps_approximate": approximate,
        "scroll_top_click_moved": moved,
        "scroll_top_click_driver_delay_ms": top_click_delay,
        "scroll_send_errors": result.get("errors") or [],
        "scroll_notches_sent": notches_sent,
        "scroll_px_per_notch": calib.get("px_per_notch"),
        "scroll_notches_per_step": notches_per_step,
        "scroll_expected_px_per_step": calib.get("expected_px_per_step"),
        "scroll_settle_ms": calib.get("settle_ms"),
        "scroll_calibration_ok": calib.get("ok", False),
        "scroll_calibration_error": calib.get("error"),
        "scroll_calibration_driver_delay_ms": calib.get("driver_delay_ms"),
        "scroll_driver_delay_ms_median": delay_median,
        "scroll_driver_delay_ms_max": delay_max,
        "scroll_send_completed": bool(result.get("completed")),
        "scroll_capture_max_gap_ms": max_gap_ms if frames > 1 else None,
        "scroll_unpublishable_reason": unpublishable_reason,
    }


def measure_run(
    backend: PlatformBackend,
    app_paths: AppPaths,
    platform: str,
    round_no: int,
    order_index: int,
    args: argparse.Namespace,
    sizes: dict[str, Optional[float]],
    app_meta: dict[str, Any],
    debug_dir: Optional[Path],
) -> dict[str, Any]:
    app = app_paths.app
    row: dict[str, Any] = {
        "round": round_no,
        "app": app,
        "order_index": order_index,
        "launch_to_first_frame_ms": None,
        "launch_window_ms": None,
        "launch_first_paint_ms": None,
        "launch_memory_mb": None,
        "open_10k_chat_ms": None,
        "peak_memory_mb": None,
        "peak_memory_at_ms": None,
        "process_count_at_peak": None,
        "idle_cpu_pct": None,
        "scroll_fps": None,
        "scroll_blank_pct": None,
        "scroll_fps_uncalibrated": None,
        "scroll_blank_pct_uncalibrated": None,
        "download_size_mb": sizes.get("download_size_mb"),
        "download_bytes": sizes.get("download_bytes"),
        "unpacked_bytes": sizes.get("unpacked_bytes"),
        "unpacked_mb": sizes.get("unpacked_mb"),
        "launch_memory_breakdown": None,
        "launch_memory_method": None,
        "open_10k_verified": None,
        "open_10k_first_change_ms": None,
        "send_verified": None,
        "send_first_change_ms": None,
        "scroll_fps_approximate": None,
        "scroll_blank_max_band_pct": None,
        "scroll_px_per_notch": None,
        "scroll_notches_per_step": None,
        "scroll_notches_sent": None,
        "scroll_expected_px_per_step": None,
        "scroll_settle_ms": None,
        "scroll_calibration_ok": None,
        "peak_memory_method": None,
        "idle_focus": None,
        "idle_focus_verified": None,
        "idle_focus_checked_after_sample": None,
        "input_backend": backend.input_backend,
        "peak_memory_sampling_start": None,
        "idle_focus_baseline_ok": None,
        "launch_driver_delay_ms": None,
        "launch_handshake_ms": None,
        "launch_place_ms": None,
        "open_click_driver_delay_ms": None,
        "type_driver_delay_ms": None,
        "enter_driver_delay_ms": None,
        "idle_click_driver_delay_ms": None,
        "latest_click_driver_delay_ms": None,
        "scroll_driver_delay_ms_median": None,
        "scroll_driver_delay_ms_max": None,
        "scroll_send_hz_actual": None,
        "scroll_capture_max_gap_ms": None,
        "scroll_send_completed": None,
        "latest_click_moved": None,
        "input_events": [],
        "window_state_checks": [],
        "throttled_frames": False,
        "frame_throttle_reasons": [],
        "unpublishable": {},
        "scroll_unpublishable_reason": None,
        "status": "failed",
        "notes": [],
        "errors": [],
        "screenshots": {},
    }
    errors: list[str] = row["errors"]
    notes: list[str] = row["notes"]
    unpublishable: dict[str, str] = row["unpublishable"]
    if backend.input_backend == "cua-driver":
        backend.cua_events.clear()

    def mark_unpublishable(metrics: Iterable[str], reason: str) -> None:
        for metric in metrics:
            unpublishable.setdefault(metric, reason)

    exe = app_paths.executable
    if app_meta.get("build_error"):
        errors.append(f"build failed: {app_meta['build_error']}")
        return row
    if not exe.exists():
        errors.append(
            f"executable missing: {exe} (build: {app_paths.build_command})"
        )
        return row
    if platform != "windows" and not os.access(exe, os.X_OK):
        errors.append(f"executable is not executable: {exe}")
        return row

    proc: Optional[subprocess.Popen] = None
    sampler: Optional[PeakSampler] = None
    log_fd = None
    log_path: Optional[Path] = None
    launch_wall = time.time()
    t0 = time.perf_counter()
    peak_valid = False
    try:
        if debug_dir is not None:
            debug_dir.mkdir(parents=True, exist_ok=True)
            log_path = debug_dir / f"r{round_no}_{app}.log"
        else:
            fd, name = tempfile.mkstemp(prefix=f"messages-{app}-", suffix=".log")
            os.close(fd)
            log_path = Path(name)
        log_fd = open(log_path, "w")

        baseline_screen = backend.shot.grab_screen()
        # Park the pointer outside the app window so macOS titlebar hover
        # menus (or window tooltips) from the previous run cannot open over
        # the sidebar before the next launch.
        park_x = max(0.0, baseline_screen.width - 20.0)
        park_y = baseline_screen.height / 2.0
        try:
            backend.move_pointer(park_x, park_y)
            time.sleep(0.05)
        except Exception:
            pass
        env = backend.launch_env()
        t0 = time.perf_counter()
        launch_wall = time.time()
        placed_before_first = False
        if backend.input_backend == "cua-driver":
            if app_paths.bundle_path is None:
                raise MetricError(f"{app} has no .app bundle to launch through cua-driver")
            existing = backend.find_bundle_pids(app_paths.bundle_path)
            if existing:
                raise MetricError(
                    f"an instance of {app_paths.bundle_path.name} is already running "
                    f"(pid {', '.join(str(p) for p in existing[:4])}); quit it before the benchmark "
                    "so the background launch owns a fresh instance"
                )
            watcher = LaunchPidWatcher(backend, app_paths.bundle_path, launch_wall, t0)
            watcher.start()
            try:
                pid, launch_res = backend.cua_launch_bundle(app_paths.bundle_path)
            except Exception:
                if watcher.sampler is not None:
                    watcher.sampler.stop()
                raise
            finally:
                watcher.stop()
            launch_call_end = time.perf_counter()
            row["launch_driver_delay_ms"] = launch_res.driver_delay_ms
            row["launch_handshake_ms"] = (launch_call_end - t0) * 1000.0
            row["cua_launch_state"] = launch_res.structured.get("launch_state")
            row["cua_launch_self_activation_suppressed"] = launch_res.structured.get(
                "self_activation_suppressed"
            )
            proc = PidProc(pid)
            if watcher.sampler is not None and watcher.sampler.pid == pid:
                sampler = watcher.sampler
                row["peak_memory_sampling_start"] = "process detected during launch_app"
            else:
                if watcher.sampler is not None:
                    watcher.sampler.stop()
                sampler = PeakSampler(
                    backend, pid, launch_wall, t0, app_paths.bundle_path, interval=0.1
                )
                sampler.start()
                row["peak_memory_sampling_start"] = "launch_app response"
            win_deadline = time.perf_counter() + 8.0
            initial_win: Optional[WindowInfo] = None
            while time.perf_counter() < win_deadline:
                if proc.poll() is not None:
                    raise MetricError(f"app exited after launch_app (code {proc.returncode})")
                initial_win = backend.find_window(pid, backend.descendant_pids(pid))
                if initial_win is not None:
                    break
                time.sleep(0.02)
            if initial_win is None:
                raise MetricError("cua-driver launch_app returned pid but no window appeared")
            win = backend.place_window(initial_win, pid)
            place_end = time.perf_counter()
            row["launch_place_ms"] = (place_end - launch_call_end) * 1000.0
            placed_before_first = True
            win, t_first, first_frame, launch_milestones = wait_for_first_frame(
                backend, proc, t0, baseline_screen, launch_wall, log_path
            )
            backend._cua_window = win
        else:
            popen_kwargs: dict[str, Any] = {
                "cwd": str(exe.parent),
                "env": env,
                "stdout": log_fd,
                "stderr": subprocess.STDOUT,
            }
            if platform != "windows":
                popen_kwargs["start_new_session"] = True
            argv = [str(exe)]
            if app == "electron" and platform == "linux":
                # Chromium's SUID sandbox helper is not setuid in a packaged build on CI.
                argv.append("--no-sandbox")
            proc = subprocess.Popen(argv, **popen_kwargs)
            sampler = PeakSampler(
                backend, proc.pid, launch_wall, t0, app_paths.bundle_path, interval=0.1
            )
            sampler.start()

            win, t_first, first_frame, launch_milestones = wait_for_first_frame(
                backend, proc, t0, baseline_screen, launch_wall, log_path
            )
        row["launch_to_first_frame_ms"] = (t_first - t0) * 1000.0
        row["launch_window_ms"] = launch_milestones.get("window_ms")
        row["launch_first_paint_ms"] = launch_milestones.get("sidebar_ms")
        row["screenshots"]["launch"] = save_debug_png(
            backend, debug_dir, debug_dir / f"r{round_no}_{app}_launch.png" if debug_dir else Path()
        )

        if not placed_before_first:
            win = backend.place_window(win, proc.pid)
        if backend.input_backend == "cua-driver":
            backend._cua_read_window()
        geo = layout(platform)
        if abs(win.client_w - geo["w"]) > 2 or abs(win.client_h - geo["h"]) > 2:
            notes.append(
                f"client size after placement is {int(win.client_w)}x{int(win.client_h)} "
                f"(expected {geo['w']}x{geo['h']})"
            )
        if win.client_w < geo["w"] - 16 or win.client_h < geo["h"] - 20:
            raise MetricError(
                f"window client too small after placement: {win.client_w}x{win.client_h}"
            )
        row["screenshots"]["placed"] = save_debug_png(
            backend, debug_dir, debug_dir / f"r{round_no}_{app}_placed.png" if debug_dir else Path()
        )

        if backend.input_backend == "cua-driver":
            state = backend.cua_check_window_state(proc.pid, win)
            row["window_state_checks"].append({"when": "placed", **state})
            if state.get("throttled"):
                row["throttled_frames"] = True
                for reason in state.get("reasons") or []:
                    if reason not in row["frame_throttle_reasons"]:
                        row["frame_throttle_reasons"].append(reason)
                reason = (
                    "background cua-driver window state risks frame throttling: "
                    + "; ".join(state.get("reasons") or [])
                )
                mark_unpublishable(
                    [
                        "launch_to_first_frame_ms",
                        "launch_memory_mb",
                        "open_10k_chat_ms",
                        "peak_memory_mb",
                        "idle_cpu_pct",
                        "scroll_fps",
                        "scroll_blank_pct",
                    ],
                    reason,
                )
                notes.append(reason)

        # 3 s settle after first frame, then launch memory (before opening 10k).
        sleep_until(t_first + 3.0)
        mem = backend.tree_memory(proc.pid, launch_wall, app_paths.bundle_path)
        if mem is None:
            raise MetricError("launch memory unavailable: no live app processes")
        row["launch_memory_mb"] = mem["mb"]
        row["launch_memory_breakdown"] = mem["processes"]
        row["launch_memory_method"] = mem.get("method")

        # Open 10k chat.
        before_thread = grab_thread(backend, win)
        before_content = grab_content_frame(backend, win)
        before_title, before_subtitle = header_widths(backend, before_content)
        if before_title <= 0 or before_subtitle <= 0:
            raise MetricError(
                "open 10k chat: could not read the initial header text "
                f"(title width {before_title}px, subtitle width {before_subtitle}px)"
            )
        rx, ry = client_point(win, *geo["row_centers"][1])
        backend.move_pointer(rx, ry)
        time.sleep(0.04)
        t_click = backend.click_here()
        if backend.input_backend == "cua-driver":
            row["open_click_driver_delay_ms"] = backend._cua_last_driver_delay_ms
        settled = poll_thread_settled(backend, win, before_thread, OPEN_TIMEOUT)
        if not settled["settled"] or settled["frame"] is None:
            raise MetricError(
                f"open 10k chat: no settled painted thread within {OPEN_TIMEOUT:.0f}s "
                f"(first_change={'yes' if settled['t_first_change'] else 'no'}, "
                f"last diff {settled['last_diff']:.2f})"
            )
        changed_frame = settled["frame"]
        open_ms = (settled["t_settled"] - t_click) * 1000.0
        row["open_10k_first_change_ms"] = (
            (settled["t_first_change"] - t_click) * 1000.0
            if settled["t_first_change"] is not None
            else None
        )
        identity_deadline = time.perf_counter() + OPEN_IDENTITY_TIMEOUT
        identity: dict[str, Any] = {}
        while True:
            identity = open_identity_snapshot(backend, win, before_title, before_subtitle)
            if identity["ok"] or time.perf_counter() >= identity_deadline:
                break
            time.sleep(0.02)
        row["open_10k_identity"] = identity
        thread_not_blank = (
            not is_blank_frame(changed_frame)
            and frame_range_rgb(changed_frame, step=8) > 6.0
        )
        row["screenshots"]["10k"] = save_debug_png(
            backend, debug_dir, debug_dir / f"r{round_no}_{app}_10k.png" if debug_dir else Path()
        )
        row["screenshots"]["10k_thread"] = save_debug_png(
            backend, debug_dir, debug_dir / f"r{round_no}_{app}_10k_thread.png" if debug_dir else Path(),
            frame=changed_frame,
        )
        if not identity.get("ok") or not thread_not_blank:
            row["open_10k_verified"] = False
            row["open_10k_chat_ms"] = None
            raise MetricError(
                "open 10k chat verification failed: expected Engineering "
                "(10000 messages, selected row 1); "
                f"selected_rows={identity.get('selected_rows')}, "
                f"title_width_ratio={identity.get('title_width_ratio')}, "
                f"subtitle_width_ratio={identity.get('subtitle_width_ratio')}, "
                f"thread_not_blank={thread_not_blank}"
            )
        row["open_10k_verified"] = True
        row["open_10k_chat_ms"] = open_ms

        # Fast scroll (also part of the peak-memory window).
        scroll_result: dict[str, Any] = {}
        if not args.skip_scroll:
            scroll_result = measure_scroll(backend, win, debug_dir, round_no, app)
            row["scroll_fps_approximate"] = scroll_result.get("scroll_fps_approximate")
            row["scroll_frames"] = scroll_result.get("scroll_frames")
            row["scroll_distinct_frames"] = scroll_result.get("scroll_distinct_frames")
            row["scroll_blank_frames"] = scroll_result.get("scroll_blank_frames")
            row["scroll_elapsed_s"] = scroll_result.get("scroll_elapsed_s")
            row["scroll_capture_hz"] = scroll_result.get("scroll_capture_hz")
            row["scroll_send_hz"] = scroll_result.get("scroll_send_hz")
            row["scroll_top_click_moved"] = scroll_result.get("scroll_top_click_moved")
            row["scroll_blank_max_band_pct"] = scroll_result.get("scroll_blank_max_band_pct")
            row["scroll_px_per_notch"] = scroll_result.get("scroll_px_per_notch")
            row["scroll_notches_per_step"] = scroll_result.get("scroll_notches_per_step")
            row["scroll_notches_sent"] = scroll_result.get("scroll_notches_sent")
            row["scroll_expected_px_per_step"] = scroll_result.get("scroll_expected_px_per_step")
            row["scroll_settle_ms"] = scroll_result.get("scroll_settle_ms")
            row["scroll_calibration_ok"] = scroll_result.get("scroll_calibration_ok")
            row["scroll_driver_delay_ms_median"] = scroll_result.get("scroll_driver_delay_ms_median")
            row["scroll_driver_delay_ms_max"] = scroll_result.get("scroll_driver_delay_ms_max")
            row["scroll_send_hz_actual"] = scroll_result.get("scroll_send_hz_actual")
            row["scroll_send_completed"] = scroll_result.get("scroll_send_completed")
            row["scroll_capture_max_gap_ms"] = scroll_result.get("scroll_capture_max_gap_ms")
            row["scroll_unpublishable_reason"] = scroll_result.get("scroll_unpublishable_reason")
            row["scroll_top_click_driver_delay_ms"] = scroll_result.get(
                "scroll_top_click_driver_delay_ms"
            )
            row["scroll_calibration_driver_delay_ms"] = scroll_result.get(
                "scroll_calibration_driver_delay_ms"
            )
            scroll_unpub = scroll_result.get("scroll_unpublishable_reason")
            if scroll_unpub:
                mark_unpublishable(["scroll_fps", "scroll_blank_pct"], str(scroll_unpub))
                notes.append(f"scroll not publishable: {scroll_unpub}")
                if "throttled frames" in str(scroll_unpub):
                    row["throttled_frames"] = True
                    if str(scroll_unpub) not in row["frame_throttle_reasons"]:
                        row["frame_throttle_reasons"].append(str(scroll_unpub))
                row["scroll_fps"] = scroll_result.get("scroll_fps")
                row["scroll_blank_pct"] = scroll_result.get("scroll_blank_pct")
            elif not scroll_result.get("scroll_calibration_ok"):
                row["scroll_fps_uncalibrated"] = scroll_result.get("scroll_fps")
                row["scroll_blank_pct_uncalibrated"] = scroll_result.get("scroll_blank_pct")
                errors.append(
                    "scroll calibration failed: one wheel step did not move the thread "
                    "measurably; uncalibrated FPS/blank excluded from the summary"
                )
            else:
                row["scroll_fps"] = scroll_result.get("scroll_fps")
                row["scroll_blank_pct"] = scroll_result.get("scroll_blank_pct")
                if scroll_result.get("scroll_settle_ms") and scroll_result["scroll_settle_ms"] > SCROLL_SETTLE_TARGET_MS:
                    notes.append(
                        f"scroll step settled after {scroll_result['scroll_settle_ms']:.0f} ms "
                        f"(target {SCROLL_SETTLE_TARGET_MS:.0f} ms; native scrolling may animate)"
                    )
                if scroll_result.get("scroll_fps") is None:
                    errors.append("scroll measurement produced no frames")
                elif scroll_result.get("scroll_fps_approximate"):
                    notes.append(
                        f"scroll fps approximate: capture {scroll_result.get('scroll_capture_hz', 0):.1f} Hz "
                        f"(target {SCROLL_CAPTURE_TARGET_HZ:.0f} Hz)"
                    )
            if scroll_result.get("scroll_send_errors") and not scroll_unpub:
                notes.append(
                    "wheel send errors: " + "; ".join(scroll_result["scroll_send_errors"])
                )
            if backend.input_backend == "cua-driver":
                state = backend.cua_check_window_state(proc.pid, win)
                row["window_state_checks"].append({"when": "after_scroll", **state})
                if state.get("throttled"):
                    row["throttled_frames"] = True
                    for reason in state.get("reasons") or []:
                        if reason not in row["frame_throttle_reasons"]:
                            row["frame_throttle_reasons"].append(reason)
                    reason = (
                        "background cua-driver window state risks frame throttling: "
                        + "; ".join(state.get("reasons") or [])
                    )
                    mark_unpublishable(
                        [
                            "launch_to_first_frame_ms",
                            "launch_memory_mb",
                            "open_10k_chat_ms",
                            "peak_memory_mb",
                            "idle_cpu_pct",
                            "scroll_fps",
                            "scroll_blank_pct",
                        ],
                        reason,
                    )
                    notes.append(reason)
            # Return to the latest message so the sent message is visible.
            latest_x, latest_y = client_point(win, *geo["latest_button"])
            before_latest = grab_thread(backend, win)
            backend.click(latest_x, latest_y)
            if backend.input_backend == "cua-driver":
                row["latest_click_driver_delay_ms"] = backend._cua_last_driver_delay_ms
            latest_moved = False
            deadline = time.perf_counter() + 0.8
            while time.perf_counter() < deadline:
                fr = grab_thread(backend, win)
                if mean_abs_diff(before_latest, fr, step=8) > SCROLL_DIFF_THRESHOLD:
                    latest_moved = True
                    break
                time.sleep(0.01)
            row["latest_click_moved"] = latest_moved
            time.sleep(0.05)
        else:
            notes.append("scroll measurement skipped (--skip-scroll)")

        # Send a message through the real input path.
        comp_x, comp_y = client_point(win, *geo["composer_input"])
        backend.click(comp_x, comp_y)
        time.sleep(0.12)
        before_send = grab_thread(backend, win)
        row["screenshots"]["before_send"] = save_debug_png(
            backend, debug_dir, debug_dir / f"r{round_no}_{app}_before_send.png" if debug_dir else Path()
        )
        cua_send_error: Optional[str] = None
        t_sent: Optional[float] = None
        if backend.input_backend == "cua-driver":
            try:
                backend.type_text("bench ping")
                row["type_driver_delay_ms"] = backend._cua_last_driver_delay_ms
            except Exception as exc:
                cua_send_error = f"type_text: {type(exc).__name__}: {exc}"
            time.sleep(0.15)
            if cua_send_error is None:
                try:
                    t_sent = backend.press_enter()
                    row["enter_driver_delay_ms"] = backend._cua_last_driver_delay_ms
                except Exception as exc:
                    cua_send_error = f"press_enter: {type(exc).__name__}: {exc}"
        else:
            backend.type_text("bench ping")
            time.sleep(0.15)
            t_sent = backend.press_enter()
        if cua_send_error is not None or t_sent is None:
            send_settled = {
                "settled": False,
                "frame": None,
                "t_first_change": None,
                "last_diff": 0.0,
            }
            if cua_send_error is not None:
                notes.append(f"send input not delivered in background: {cua_send_error}")
        else:
            send_settled = poll_thread_settled(
                backend, win, before_send, SEND_TIMEOUT, threshold=SCROLL_DIFF_THRESHOLD
            )
        after_send_frame = send_settled["frame"]
        send_verified = bool(send_settled["settled"] and after_send_frame is not None)
        row["send_verified"] = send_verified
        if send_settled["t_first_change"] is not None and t_sent is not None:
            row["send_first_change_ms"] = (send_settled["t_first_change"] - t_sent) * 1000.0
        if not send_verified:
            reason = (
                f"send not verified in background: no settled thread within "
                f"{SEND_TIMEOUT:.1f}s (last diff {send_settled['last_diff']:.2f})"
            )
            if backend.input_backend == "cua-driver":
                notes.append(reason)
                mark_unpublishable(["peak_memory_mb"], reason)
            else:
                errors.append(
                    f"send not verified: no settled thread within {SEND_TIMEOUT:.1f}s "
                    f"(last diff {send_settled['last_diff']:.2f})"
                )
        row["screenshots"]["after_send"] = save_debug_png(
            backend, debug_dir, debug_dir / f"r{round_no}_{app}_after_send.png" if debug_dir else Path()
        )
        if after_send_frame is not None:
            row["screenshots"]["after_send_thread"] = save_debug_png(
                backend,
                debug_dir,
                debug_dir / f"r{round_no}_{app}_after_send_thread.png" if debug_dir else Path(),
                frame=after_send_frame,
            )

        # 1 s settle after send, then stop the peak-memory sampler.
        sleep_until((t_sent if t_sent is not None else time.perf_counter()) + 1.0)
        if sampler is not None:
            sampler.stop()
        if sampler is not None:
            if sampler.max_bytes is not None:
                row["peak_memory_mb"] = sampler.max_bytes / MB
                row["peak_memory_at_ms"] = sampler.max_at_ms
                row["process_count_at_peak"] = sampler.max_process_count
                row["peak_memory_samples"] = sampler.samples
                row["peak_memory_interval_ms"] = sampler.achieved_interval_ms()
                row["peak_memory_method"] = (
                    f"sampled every {sampler.interval * 1000:.0f} ms (tree {backend.memory_method})"
                )
                peak_valid = True
                if sampler.achieved_interval_ms() and sampler.achieved_interval_ms() > 150.0:
                    interval_reason = (
                        f"peak memory sampling interval was "
                        f"{sampler.achieved_interval_ms():.0f} ms (target 100 ms)"
                    )
                    notes.append(interval_reason)
                    mark_unpublishable(["peak_memory_mb"], interval_reason)
                if sampler.errors:
                    error_reason = "peak sampler errors: " + "; ".join(sampler.errors)
                    notes.append(error_reason)
                    mark_unpublishable(["peak_memory_mb"], error_reason)
            else:
                errors.append("peak memory unavailable: sampler collected no samples")

        # Idle CPU: click the sidebar header (the "Messages" title) so no text
        # input has focus (a blinking caret would be counted for apps that blink
        # and not for ONeg), 3 s settle, then sum process-tree CPU over
        # --idle-seconds.
        hx, hy = client_point(win, 150.0, 32.0)
        backend.click(hx, hy)
        row["idle_focus"] = "none (clicked sidebar header)"
        if backend.input_backend == "cua-driver":
            row["idle_click_driver_delay_ms"] = backend._cua_last_driver_delay_ms
        if platform == "macos":
            # Move off the titlebar so a hover menu cannot open during the
            # idle window; on Linux/Windows moving the pointer away can make
            # Flutter keep repainting hover state during the idle sample.
            try:
                backend.move_pointer(park_x, park_y)
            except Exception:
                pass
        time.sleep(3.0)
        cpu0, count0 = backend.tree_cpu_seconds(proc.pid, launch_wall, app_paths.bundle_path)
        t_i0 = time.perf_counter()
        time.sleep(args.idle_seconds)
        cpu1, count1 = backend.tree_cpu_seconds(proc.pid, launch_wall, app_paths.bundle_path)
        t_i1 = time.perf_counter()
        wall = t_i1 - t_i0
        if cpu0 is None or cpu1 is None or wall <= 0:
            errors.append("idle CPU unavailable: no live app processes")
        else:
            pct = (cpu1 - cpu0) / wall * 100.0
            row["idle_cpu_pct"] = max(0.0, pct)
            row["idle_cpu_window_s"] = wall
            row["idle_cpu_process_count"] = count1
        if backend.input_backend == "cua-driver":
            # Focus verification reads the accessibility tree, so it runs only
            # after the idle CPU sample; cua may switch Chromium into full
            # accessibility mode and that cost is uneven across apps.
            row["idle_focus_baseline_ok"] = backend.cua_idle_focus_baseline(proc.pid, win)
            focus_ok, focus_detail = backend.cua_idle_focus_check(proc.pid, win)
            row["idle_focus_checked_after_sample"] = True
            row["idle_focus_verified"] = focus_ok
            row["idle_focus_check"] = focus_detail
            if focus_ok is True:
                row["idle_focus"] = "none (clicked sidebar header)"
            else:
                row["idle_focus"] = "unverified"
                notes.append("idle focus not verified after the idle sample: " + focus_detail)

        numeric_metrics = [
            row[k]
            for k in RUN_METRICS
            if safe_float(row.get(k)) is not None
        ]
        if errors and numeric_metrics:
            row["status"] = "partial"
        elif numeric_metrics:
            row["status"] = "ok"
        else:
            row["status"] = "failed"

    except MetricError as exc:
        errors.append(str(exc))
    except Exception as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
    finally:
        if row["status"] not in ("ok", "partial"):
            partial_metrics = [
                row[k] for k in RUN_METRICS if safe_float(row.get(k)) is not None
            ]
            row["status"] = "partial" if partial_metrics else "failed"
        if sampler is not None:
            try:
                sampler.stop()
            except Exception:
                pass
        if proc is not None:
            try:
                backend.terminate_tree(proc, launch_wall, app_paths.bundle_path)
            except Exception as exc:
                notes.append(f"terminate error: {exc}")
        if log_fd is not None:
            try:
                log_fd.close()
            except Exception:
                pass
        if log_path is not None and log_path.exists():
            tail = read_file_tail(log_path)
            if tail and row["status"] != "ok":
                notes.append(f"app log tail: {tail}")
            if debug_dir is None:
                try:
                    log_path.unlink()
                except OSError:
                    pass
        # A run without any runtime metric is failed (app sizes do not count).
        if row["status"] != "failed":
            numeric_metrics = [
                row[k] for k in RUN_METRICS if safe_float(row.get(k)) is not None
            ]
            if not numeric_metrics:
                row["status"] = "failed"
    if backend.input_backend == "cua-driver":
        row["input_events"] = list(backend.cua_events)
        if backend.cua_window_read_error:
            row["cua_window_read_error"] = backend.cua_window_read_error
        cua_reasons = {
            "launch_to_first_frame_ms": (
                "cua-driver background path timings are not publishable pending the "
                "BLOO-33 fairness dry run (driver delay and input route differ by app)"
            ),
            "open_10k_chat_ms": (
                "cua-driver background path timings are not publishable pending the "
                "BLOO-33 fairness dry run (driver delay and input route differ by app)"
            ),
            "launch_memory_mb": (
                "cua-driver background path numbers are not publishable pending the "
                "BLOO-33 fairness dry run"
            ),
            "peak_memory_mb": (
                "cua-driver background peak memory is not publishable pending the "
                "BLOO-33 fairness dry run (measured across a driver-dependent timing window)"
            ),
            "idle_cpu_pct": (
                "cua-driver background idle CPU is not publishable pending the "
                "BLOO-33 fairness dry run"
            ),
            "scroll_fps": (
                "cua-driver background scroll is not publishable pending the "
                "BLOO-33 fairness dry run"
            ),
            "scroll_blank_pct": (
                "cua-driver background scroll is not publishable pending the "
                "BLOO-33 fairness dry run"
            ),
        }
        for metric in RUN_METRICS:
            reason = cua_reasons.get(metric, cua_reasons["launch_memory_mb"])
            unpublishable.setdefault(metric, reason)
    return row


# ---------------------------------------------------------------------------
# Metadata, summary, markdown


def collect_metadata(
    args: argparse.Namespace,
    backend: PlatformBackend,
    repo_root: Path,
    app_paths_map: dict[str, AppPaths],
    app_meta: dict[str, Any],
) -> dict[str, Any]:
    gpu_renderer, gpu_source, software_gpu = detect_gpu(args.platform)
    commit_sha, commit_dirty = git_commit_info(repo_root)
    try:
        ram_bytes = int(psutil.virtual_memory().total)
    except Exception:
        ram_bytes = None
    try:
        import mss  # type: ignore

        mss_version = getattr(mss, "__version__", None)
    except Exception:
        mss_version = None
    cpu_model = detect_cpu_model(args.platform)
    return {
        "runner_version": RUNNER_VERSION,
        "timestamp": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "platform": args.platform,
        "os_release": detect_os_release(args.platform),
        "kernel": _platform.release(),
        "arch": _platform.machine(),
        "cpu_model": cpu_model,
        "ram_bytes": ram_bytes,
        "ram_mb": (ram_bytes / MB) if ram_bytes else None,
        "gpu_renderer": gpu_renderer,
        "gpu_source": gpu_source,
        "software_gpu": software_gpu,
        "virtualized": detect_virtualized(args.platform),
        "python_version": _platform.python_version(),
        "psutil_version": getattr(psutil, "__version__", None),
        "mss_version": mss_version,
        "commit_sha": commit_sha,
        "commit_dirty": commit_dirty,
        "machine": args.machine or socket.gethostname(),
        "hostname": socket.gethostname(),
        "rounds": args.rounds,
        "warmup_rounds": getattr(args, "warmup", 0),
        "retries": getattr(args, "retries", 0),
        "rounds_balanced": (args.rounds % len(args.apps) == 0),
        "seed": args.seed,
        "idle_seconds": args.idle_seconds,
        "skip_scroll": bool(args.skip_scroll),
        "apps_requested": args.apps,
        "apps_dir": str(args.apps_dir) if args.apps_dir else None,
        "build_mode": "build" if args.build else "prebuilt",
        "first_frame_detection": backend.detection_method,
        "window_bounds_method": backend.placement_method,
        "input_backend": backend.input_backend,
        "input_method": backend.input_method,
        "cua_driver": (
            {
                "version": backend.cua_version,
                "binary": backend.cua.bin if backend.cua is not None else backend.cua_driver_bin,
                "socket": backend.cua_driver_socket,
                "transport": "stdio MCP --legacy-mcp (persistent)",
                "session": backend.cua_session,
                "permissions": backend.cua_permissions,
                "agent_display": backend.cua_display,
                "window_read_count": backend._cua_window_read_count,
                "window_read_error": backend.cua_window_read_error,
                "publishable": False,
                "unpublishable_reason": (
                    "cua-driver background path runtime metrics are not publishable "
                    "pending the BLOO-33 fairness dry run"
                ),
                "launch_display": (
                    "main display until set_window_frame moves the window to agent_display; "
                    "cua-driver 0.86.0 launch_app has no display/position option"
                ),
            }
            if backend.input_backend == "cua-driver"
            else None
        ),
        "wheel_method": backend.wheel_method,
        "memory_method": backend.memory_method,
        "size_method": backend.size_method,
        "screenshot_backend": backend.shot.backend,
        "screenshot_scale": backend.shot.scale,
        "mb_definition": "MB = 1,000,000 bytes (decimal)",
        "apps": app_meta,
    }


def min_required_n(rounds: int) -> int:
    """Minimum number of runs a metric needs: ceil(0.75 * rounds), at least 3."""
    return max(3, (rounds * 3 + 3) // 4)


def summarize(
    rows: list[dict[str, Any]], apps: list[str], min_n: int
) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "apps": {},
        "min_n": min_n,
        "ok_runs": 0,
        "partial_runs": 0,
        "failed_runs": 0,
        "retried_runs": 0,
    }
    for app in apps:
        app_rows = [r for r in rows if r["app"] == app]
        ok = [r for r in app_rows if r.get("status") == "ok"]
        partial = [r for r in app_rows if r.get("status") == "partial"]
        failed = [r for r in app_rows if r.get("status") not in ("ok", "partial")]
        metrics: dict[str, Any] = {}
        for metric in SUMMARY_METRICS:
            vals = [
                float(r[metric])
                for r in app_rows
                if safe_float(r.get(metric)) is not None
            ]
            if vals:
                metrics[metric] = {
                    "median": statistics.median(vals),
                    "min": min(vals),
                    "max": max(vals),
                    "n": len(vals),
                    "sufficient": len(vals) >= min_n,
                }
            else:
                metrics[metric] = {
                    "median": None,
                    "min": None,
                    "max": None,
                    "n": 0,
                    "sufficient": False,
                }
        summary["apps"][app] = {
            "runs": len(app_rows),
            "ok_runs": len(ok),
            "partial_runs": len(partial),
            "failed_runs": len(failed),
            "retried_runs": sum(1 for r in app_rows if r.get("retried")),
            "metrics": metrics,
        }
        summary["ok_runs"] += len(ok)
        summary["partial_runs"] += len(partial)
        summary["failed_runs"] += len(failed)
        summary["retried_runs"] += sum(1 for r in app_rows if r.get("retried"))
    return summary


def fmt_metric(value: Optional[float], digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}"


def build_markdown(
    meta: dict[str, Any], summary: dict[str, Any], rows: list[dict[str, Any]], apps: list[str]
) -> str:
    commit = (meta.get("commit_sha") or "unknown")[:7]
    if meta.get("commit_dirty"):
        commit += "-dirty"
    gpu = meta.get("gpu_renderer") or "unknown"
    if meta.get("software_gpu") is True:
        gpu = f"{gpu} (software)"
    virt = meta.get("virtualized") or "unknown"
    scroll_omitted = bool(summary.get("scroll_omitted_reason"))
    linux_soft = meta.get("platform") == "linux" and meta.get("software_gpu") is True
    unpub_by_app: dict[str, dict[str, str]] = meta.get("unpublishable_by_app") or {}
    min_n = summary.get("min_n") or min_required_n(meta.get("rounds") or 1)
    rounds = meta.get("rounds")
    lines = [
        "# Messages benchmark results",
        "",
        f"Machine: {meta.get('machine')} · OS: {meta.get('os_release')} "
        f"({meta.get('kernel')}, {meta.get('arch')}) · CPU: {meta.get('cpu_model') or 'unknown'} · "
        f"RAM: {fmt_metric(meta.get('ram_mb'), 0)} MB · GPU: {gpu} · Virtualised: {virt} · "
        f"Commit: {commit} · Rounds: {rounds} · Seed: {meta.get('seed')} · "
        f"Runner: {meta.get('runner_version')} · Date: {meta.get('timestamp')}",
        "",
        "MB = 1,000,000 bytes (decimal). Values are medians with min–max across every run "
        f"that produced the metric; a metric is reported only when n ≥ {min_n} of {rounds} rounds "
        "(otherwise shown as — (n=X)). Missing values are shown as —.",
        "",
    ]
    if scroll_omitted:
        lines.append(
            f"> Scroll FPS and scroll blank % are omitted: {summary.get('scroll_omitted_reason')}. "
            "Raw values stay in the JSON."
        )
        lines.append("")
    elif meta.get("software_gpu") is True or meta.get("virtualized") not in (None, "none", "0"):
        lines.append("")
    if linux_soft:
        lines.append(
            "> **Not publishable on this host:** Linux launch memory, peak memory and "
            "idle CPU are marked † and must not be published. WebKitGTK's DMABuf "
            "renderer without a GPU distorts Tauri's memory and idle CPU; run on real "
            "hardware before publishing these columns. Raw values stay in the JSON."
        )
        lines.append("")
    if unpub_by_app:
        lines.append(
            "> **Not publishable in background cua-driver mode:** metrics marked ‡ were not "
            "measured fairly through the background input path (see “Not publishable” below). "
            "Raw values stay in the JSON."
        )
        lines.append("")
    mem_mark = "†" if linux_soft else ""
    lines.append(
        f"| App | Launch to first frame (ms) | Launch memory (MB){mem_mark} | Open 10k chat (ms) | "
        f"Peak memory (MB){mem_mark} | Idle CPU (%){mem_mark} | Scroll FPS | Scroll blank (%) | "
        "Download (MB) | Unpacked (MB) | Runs ok/part/fail |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")

    def cell(
        stats: dict[str, Any], digits: int = 1, suffix: str = "", mark: str = ""
    ) -> str:
        med = stats.get("median")
        n = stats.get("n", 0)
        if med is None or stats.get("omitted"):
            return f"— {mark}" if mark else "—"
        if stats.get("sufficient") is False:
            return f"— (n={n})"
        text = f"{med:.{digits}f}{suffix}"
        if n > 1:
            text += f" ({stats['min']:.{digits}f}–{stats['max']:.{digits}f})"
        if rounds and n < rounds:
            text += f" [n={n}]"
        return text

    def app_cell(app: str, metric: str, digits: int = 1, suffix: str = "") -> str:
        mark = "‡" if app in unpub_by_app and metric in unpub_by_app[app] else ""
        return cell(summary["apps"][app]["metrics"][metric], digits, suffix, mark)

    for app in apps:
        s = summary["apps"][app]
        m = s["metrics"]
        unpacked = m["unpacked_bytes"]["median"]
        unpacked_mb = (unpacked / MB) if unpacked is not None else None
        fps_cell = app_cell(app, "scroll_fps", 1)
        if fps_cell not in ("—", "— ‡") and any(
            r.get("app") == app and r.get("scroll_fps_approximate") for r in rows
        ):
            fps_cell += "*"
        lines.append(
            f"| {app} | {app_cell(app, 'launch_to_first_frame_ms', 1)} | "
            f"{app_cell(app, 'launch_memory_mb', 1)} | {app_cell(app, 'open_10k_chat_ms', 1)} | "
            f"{app_cell(app, 'peak_memory_mb', 1)} | {app_cell(app, 'idle_cpu_pct', 2)} | "
            f"{fps_cell} | {app_cell(app, 'scroll_blank_pct', 1)} | "
            f"{cell(m['download_size_mb'], 2)} | {fmt_metric(unpacked_mb, 2)} | "
            f"{s['ok_runs']}/{s['partial_runs']}/{s['failed_runs']} |"
        )
    any_approx = any(r.get("scroll_fps_approximate") for r in rows)
    if any_approx and not scroll_omitted:
        lines.append("")
        lines.append(
            "* Scroll FPS is approximate: the capture loop achieved less than 55 Hz "
            "(or fewer than 100 frames)."
        )

    # Scroll calibration table.
    lines.append("")
    lines.append("## Scroll calibration")
    lines.append("")
    lines.append(
        "Each app is calibrated before the timed scroll: one wheel event is sent and "
        "the thread shift is measured by row-profile cross-correlation, then fractional "
        "wheel events per 60 Hz step are sent so every app travels 200 px per step "
        "(120 steps over 2 s)."
    )
    lines.append("")
    lines.append(
        "| App | px per wheel event | wheel events per step | px per step | step settle (ms) | "
        "capture Hz | max blank band (%) | distinct frames |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")

    def med_of(app: str, key: str) -> Optional[float]:
        vals = [
            float(r[key])
            for r in rows
            if r.get("app") == app and safe_float(r.get(key)) is not None
        ]
        return statistics.median(vals) if vals else None

    for app in apps:
        px_notch = med_of(app, "scroll_px_per_notch")
        nps = med_of(app, "scroll_notches_per_step")
        pxs = med_of(app, "scroll_expected_px_per_step")
        settle = med_of(app, "scroll_settle_ms")
        cap = med_of(app, "scroll_capture_hz")
        band = med_of(app, "scroll_blank_max_band_pct")
        dist = med_of(app, "scroll_distinct_frames")
        lines.append(
            f"| {app} | {fmt_metric(px_notch, 0)} | {fmt_metric(nps, 2)} | "
            f"{fmt_metric(pxs, 0)} | {fmt_metric(settle, 0)} | {fmt_metric(cap, 1)} | "
            f"{fmt_metric(band, 1)} | {fmt_metric(dist, 0)} |"
        )
    if unpub_by_app:
        lines.append("")
        lines.append("## Not publishable")
        lines.append("")
        for app in apps:
            reasons = unpub_by_app.get(app) or {}
            if not reasons:
                continue
            for metric, reason in reasons.items():
                lines.append(f"- **{app}** `{metric}` ‡ — {reason}")
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append(
        f"- Memory: launch and peak sum the whole process tree ({meta.get('memory_method')}). "
        "Peak memory is sampled every 100 ms from launch through opening the 10k chat, "
        "scrolling and sending; per-round achieved intervals are in the JSON "
        "(`peak_memory_interval_ms`)."
    )
    if meta.get("input_backend") == "cua-driver":
        lines.append(
            "- Background peak-memory sampling starts when the new app process is detected "
            "during `launch_app` (or at its reply if it cannot be matched), because the "
            "background launch has no pid until the process exists."
        )
    lines.append(
        "- Size: download is the compressed release payload ("
        f"{meta.get('size_method')}); unpacked is the installed bytes. Tauri uses the "
        "OS-provided WebKit (WKWebView / WebKitGTK) and its download excludes the web engine; "
        "Electron bundles Chromium; Flutter bundles its engine; ONeg links the OS toolkits."
    )
    if meta.get("platform") == "linux":
        lines.append(
            "- Electron is launched with `--no-sandbox` on Linux (the packaged "
            "`chrome-sandbox` helper is not setuid on CI)."
        )
    lines.append(
        "- Idle CPU is measured with no text input focused (the sidebar header is clicked "
        "first) so a blinking caret does not count for some apps and not others."
    )
    if meta.get("input_backend") == "cua-driver":
        lines.append(
            "- Input path: background cua-driver (launch_app, background click, pixel-targeted "
            "type_text, press_key, background scroll) with the user's pointer, keyboard focus, "
            "front window and clipboard untouched. Click, type, enter and scroll timers start "
            "when cua-driver acknowledges delivery, not when the command starts; each action's "
            "driver delay is recorded in the JSON (`*_driver_delay_ms`, `input_events`). "
            "Launch to first frame is timed from the launch_app request through the background "
            "launch handshake and move onto the agent_display virtual display to the first "
            "painted frame."
        )
        lines.append(
            "- Window fairness: each app window is moved onto a session-owned agent_display "
            "virtual display so it stays uncovered. The runner checks cua-driver list_windows "
            "`is_on_screen`/`on_current_space` and scroll capture gaps; metrics affected by "
            "throttled or unverified frames are marked ‡ and excluded."
        )
        lines.append(
            "- Scroll in background cua-driver mode must be accepted by the app and delivered "
            "at the same 120 steps / 2 s cadence; where background scroll is refused (Electron), "
            "does not calibrate, or runs slower than 45 notches/s, scroll FPS/blank are marked ‡ "
            "instead of publishing an unfair value."
        )
        lines.append(
            "- **Not publishable for now:** every cua-driver runtime metric (launch, launch "
            "memory, open 10k chat, peak memory, idle CPU and scroll) is marked ‡ pending the "
            "BLOO-33 fairness dry run, because driver delay and input routes differ by app and "
            "the background path is not yet cleared for public numbers. Raw values stay in JSON."
        )
        lines.append(
            "- Idle CPU is sampled before any accessibility-tree read; focus verification runs "
            "after the idle sample so the AX cost cannot affect idle CPU."
        )
        lines.append(
            "- cua-driver 0.86.0 launch_app has no display/position argument, so each app window "
            "appears on the main display briefly before set_window_frame moves it onto the "
            "agent_display virtual display."
        )
    if linux_soft:
        lines.append(
            "- † Not publishable: Linux memory and idle CPU on a software-GPU host are "
            "distorted by WebKitGTK's DMABuf renderer without a GPU."
        )
    lines.append(
        "- Launch to first frame requires the sidebar and the thread pane to be painted. "
        "Open 10k chat is timed from the click press being delivered to the first settled "
        "non-blank thread frame (two consecutive painted frames within 1.0 diff), same rule "
        "for every app."
    )
    lines.append(
        "- Scroll: a frame counts as blank when a contiguous unpainted background band "
        "covers at least 20% of the message pane; FPS is distinct visual updates per second."
    )
    lines.append(
        f"- Rules: {meta.get('warmup_rounds', 0)} unmeasured warm-up launch per app; a round "
        f"that is not ok is retried once (max {meta.get('retries', 0)}); partial runs keep the "
        "metrics they measured; medians use every run with a value; no outlier trimming; "
        "no minimum-run substitution."
    )
    if meta.get("rounds_balanced") is False:
        lines.append(
            "- Warning: the round count is not a multiple of the app count, so position "
            "balance is incomplete."
        )
    failed_notes = []
    for app in apps:
        app_rows = [r for r in rows if r["app"] == app]
        errs = []
        for r in app_rows:
            for e in r.get("errors") or []:
                errs.append(f"round {r['round']}: {e}")
            if r.get("first_attempt_errors"):
                errs.append(
                    f"round {r['round']} first attempt: "
                    + "; ".join(r["first_attempt_errors"])
                )
            if r.get("retry_errors"):
                errs.append(f"round {r['round']} retry: " + "; ".join(r["retry_errors"]))
        if errs:
            failed_notes.append(f"- **{app}**: " + "; ".join(errs))
    if failed_notes:
        lines.append("")
        lines.append("## Errors")
        lines.append("")
        lines.extend(failed_notes)
    return "\n".join(lines) + "\n"


def print_summary(summary: dict[str, Any], apps: list[str], out_path: Path) -> None:
    print(f"\nResults written to {out_path}")
    for app in apps:
        s = summary["apps"][app]
        print(
            f"{app}: {s['ok_runs']} ok, {s['partial_runs']} partial, {s['failed_runs']} failed "
            f"({s['runs']} runs, {s['retried_runs']} retried)"
        )
        for metric in SUMMARY_METRICS:
            st = s["metrics"][metric]
            if st["median"] is None:
                print(f"  {metric}: —")
            elif st.get("sufficient") is False:
                print(f"  {metric}: insufficient n={st['n']} (min {summary.get('min_n')})")
            else:
                rng = ""
                if st["n"] > 1:
                    rng = f" (min {st['min']:.3f}, max {st['max']:.3f})"
                print(f"  {metric}: median {st['median']:.3f}{rng} [n={st['n']}]")
    print(
        f"Total: {summary['ok_runs']} ok, {summary['partial_runs']} partial, "
        f"{summary['failed_runs']} failed"
    )


# ---------------------------------------------------------------------------
# CLI


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Run the Messages benchmark (ONeg, Electron, Tauri, Flutter)."
    )
    p.add_argument("--platform", required=True, choices=PLATFORMS)
    p.add_argument(
        "--apps",
        default=",".join(ALL_APPS),
        help=f"comma-separated apps from {','.join(ALL_APPS)} (default all four)",
    )
    p.add_argument(
        "--rounds",
        type=int,
        default=8,
        help="measured rounds (default 8 = two full rotations for 4 apps; minimum 4)",
    )
    p.add_argument(
        "--warmup",
        type=int,
        default=1,
        help="unmeasured warm-up launches per app before round 1 (default 1, 0 to disable)",
    )
    p.add_argument(
        "--retries",
        type=int,
        default=1,
        help="retries for a round whose status is not ok (default 1, 0 to disable)",
    )
    p.add_argument("--out", required=True, help="results JSON path")
    p.add_argument("--markdown", help="optional markdown report path")
    p.add_argument("--machine", default=None, help="machine label for reports")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--build", action="store_true", help="run documented build commands first")
    p.add_argument("--prebuilt", action="store_true", help="require existing release binaries")
    p.add_argument("--apps-dir", default=None, help="base dir for app paths (default repo root)")
    p.add_argument("--idle-seconds", type=float, default=5.0)
    p.add_argument("--skip-scroll", action="store_true")
    p.add_argument("--debug-dir", default=None, help="save debug screenshots and logs")
    p.add_argument(
        "--input-backend",
        choices=["native", "cua-driver"],
        default="native",
        help=(
            "input/launch backend on macOS: native Quartz/launch (default for hosted runners) "
            "or cua-driver background path (launch_app/click/type/scroll with no cursor or "
            "focus changes, agent_display virtual display)"
        ),
    )
    p.add_argument(
        "--cua-driver-bin",
        default="cua-driver",
        help="cua-driver executable (default: cua-driver on PATH)",
    )
    p.add_argument(
        "--cua-driver-socket",
        default=None,
        help="optional explicit cua-driver daemon socket passed to mcp --socket",
    )
    args = p.parse_args(argv)

    apps: list[str] = []
    for part in args.apps.split(","):
        name = part.strip()
        if not name:
            continue
        if name not in ALL_APPS:
            p.error(f"unknown app '{name}' (choose from {', '.join(ALL_APPS)})")
        if name not in apps:
            apps.append(name)
    if not apps:
        p.error("--apps must name at least one app")
    args.apps = apps

    if args.rounds < 4:
        p.error("--rounds must be >= 4 (use 8 = two full rotations for four apps)")
    if args.warmup < 0:
        p.error("--warmup must be >= 0")
    if args.retries < 0:
        p.error("--retries must be >= 0")
    if args.idle_seconds <= 0:
        p.error("--idle-seconds must be > 0")
    if args.build and args.prebuilt:
        p.error("--build and --prebuilt are mutually exclusive")
    args.apps_dir = Path(args.apps_dir).expanduser().resolve() if args.apps_dir else None
    args.debug_dir = Path(args.debug_dir).expanduser().resolve() if args.debug_dir else None
    return args


def round_order(apps: list[str], rounds: int, seed: int) -> list[list[str]]:
    # Seeded deterministic base permutation, rotated by round (Latin-square style)
    # so every app occupies each position at most once per cycle.
    base = list(apps)
    if len(base) > 1:
        # Simple deterministic LCG shuffle (stdlib random is fine too, but keep
        # this explicit so the order is easy to reproduce across Python versions).
        rng = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        for i in range(len(base) - 1, 0, -1):
            rng = (rng * 1103515245 + 12345) & 0x7FFFFFFF
            j = rng % (i + 1)
            base[i], base[j] = base[j], base[i]
    orders = []
    for r in range(rounds):
        orders.append([base[(r + i) % len(base)] for i in range(len(base))])
    return orders


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    repo_root = Path(__file__).resolve().parents[2]
    apps_dir = args.apps_dir or repo_root

    app_paths_map: dict[str, AppPaths] = {
        app: resolve_app_paths(app, args.platform, apps_dir, repo_root) for app in args.apps
    }

    # Build or verify prebuilt binaries.
    app_meta: dict[str, Any] = {}
    if args.build:
        for app in args.apps:
            ap = app_paths_map[app]
            app_meta[app] = {
                "build_command": ap.build_command,
                "build_error": None,
            }
            try:
                run_build(ap)
            except Exception as exc:
                app_meta[app]["build_error"] = str(exc)
                sys.stderr.write(f"[build] {app} failed: {exc}\n")
        missing = []
        for app in args.apps:
            ap = app_paths_map[app]
            if not ap.executable.exists():
                msg = f"executable missing after build: {ap.executable} (build: {ap.build_command})"
                app_meta[app].setdefault("build_error", msg)
                if not app_meta[app]["build_error"]:
                    app_meta[app]["build_error"] = msg
    else:
        missing = []
        for app in args.apps:
            ap = app_paths_map[app]
            if not ap.executable.exists():
                missing.append((app, ap))
            elif args.platform != "windows" and not os.access(ap.executable, os.X_OK):
                missing.append((app, ap))
        if missing:
            sys.stderr.write("Error: missing prebuilt release executable(s):\n")
            for app, ap in missing:
                sys.stderr.write(
                    f"  {app}: {ap.executable} (expected relative path: {ap.executable_rel})\n"
                    f"    build with: {ap.build_command}\n"
                )
            sys.stderr.write(
                "Build the apps first (--build) or pass --apps-dir pointing at an "
                "extracted prebuilt artifact.\n"
            )
            return 2

    # Per-app metadata and sizes.
    sizes_by_app: dict[str, dict[str, Optional[float]]] = {}
    for app in args.apps:
        ap = app_paths_map[app]
        info = app_meta.setdefault(app, {})
        info.update(
            {
                "build_command": ap.build_command,
                "build_error": info.get("build_error"),
                "executable": str(ap.executable),
                "executable_rel": ap.executable_rel,
                "exists": ap.executable.exists(),
                "size_target": str(ap.size_target),
                "size_target_rel": ap.size_target_rel,
            }
        )
        sizes: dict[str, Optional[float]] = {
            "download_bytes": None,
            "download_size_mb": None,
            "unpacked_bytes": None,
            "unpacked_mb": None,
            "method": None,
            "error": None,
        }
        if ap.executable.exists() and ap.size_target.exists():
            comp, unpacked, method, err = measure_app_size(ap, args.platform)
            sizes.update(
                {
                    "download_bytes": comp,
                    "download_size_mb": (comp / MB) if comp is not None else None,
                    "unpacked_bytes": unpacked,
                    "unpacked_mb": (unpacked / MB) if unpacked is not None else None,
                    "method": method,
                    "error": err,
                }
            )
        else:
            sizes["error"] = f"missing executable or size target: {ap.size_target}"
        info.update(
            {
                "download_bytes": sizes["download_bytes"],
                "download_size_mb": sizes["download_size_mb"],
                "unpacked_bytes": sizes["unpacked_bytes"],
                "unpacked_mb": sizes["unpacked_mb"],
                "size_method": sizes["method"],
                "size_error": sizes["error"],
            }
        )
        sizes_by_app[app] = sizes
        if sizes["download_size_mb"] is not None:
            print(
                f"[size] {app}: download {sizes['download_size_mb']:.3f} MB, "
                f"unpacked {sizes['unpacked_bytes'] / MB:.3f} MB",
                flush=True,
            )

    if args.platform == "linux" and not os.environ.get("DISPLAY"):
        sys.stderr.write(
            "Error: DISPLAY is not set. On a headless Linux machine run inside Xvfb:\n"
            "  xvfb-run -a -s '-screen 0 1280x800x24' dbus-run-session -- "
            "bash -c 'openbox >/dev/null 2>&1 & sleep 0.6; python3 bench/messages/run.py ...'\n"
        )
        return 2

    try:
        backend = PlatformBackend(
            args.platform,
            repo_root,
            input_backend=args.input_backend,
            cua_driver_bin=args.cua_driver_bin,
            cua_driver_socket=args.cua_driver_socket,
            debug_dir=args.debug_dir,
        )
    except MetricError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 2

    orders = round_order(args.apps, args.rounds, args.seed)
    if args.rounds % len(args.apps) != 0:
        print(
            f"[warn] rounds ({args.rounds}) is not a multiple of app count ({len(args.apps)}); "
            "position balance is incomplete",
            flush=True,
        )

    def run_once(app: str, round_no: int, order_index: int, debug_dir: Optional[Path]) -> dict[str, Any]:
        try:
            return measure_run(
                backend,
                app_paths_map[app],
                args.platform,
                round_no,
                order_index,
                args,
                sizes_by_app.get(app, {}),
                app_meta.get(app, {}),
                debug_dir,
            )
        except Exception as exc:
            return {
                "round": round_no,
                "app": app,
                "order_index": order_index,
                "launch_to_first_frame_ms": None,
                "launch_window_ms": None,
                "launch_first_paint_ms": None,
                "launch_memory_mb": None,
                "open_10k_chat_ms": None,
                "peak_memory_mb": None,
                "peak_memory_at_ms": None,
                "process_count_at_peak": None,
                "idle_cpu_pct": None,
                "scroll_fps": None,
                "scroll_blank_pct": None,
                "download_size_mb": sizes_by_app.get(app, {}).get("download_size_mb"),
                "download_bytes": sizes_by_app.get(app, {}).get("download_bytes"),
                "unpacked_bytes": sizes_by_app.get(app, {}).get("unpacked_bytes"),
                "unpacked_mb": sizes_by_app.get(app, {}).get("unpacked_mb"),
                "status": "failed",
                "notes": [],
                "errors": [f"runner exception: {type(exc).__name__}: {exc}"],
                "screenshots": {},
            }

    if args.warmup > 0:
        for w in range(args.warmup):
            for app in args.apps:
                print(f"[warmup {w + 1}/{args.warmup}] {app}", flush=True)
                warm = run_once(app, 0, 0, None)
                print(f"  -> {warm['status']} (discarded)", flush=True)

    def status_rank(r: dict[str, Any]) -> tuple[int, int]:
        rank = {"ok": 2, "partial": 1}.get(r.get("status"), 0)
        numeric = sum(1 for k in RUN_METRICS if safe_float(r.get(k)) is not None)
        return (rank, numeric)

    rows: list[dict[str, Any]] = []
    for r_idx, order in enumerate(orders, start=1):
        print(f"\n=== Round {r_idx}/{args.rounds}: {' -> '.join(order)} ===", flush=True)
        for order_index, app in enumerate(order):
            print(f"[run] round {r_idx} {app} (order {order_index})", flush=True)
            row = run_once(app, r_idx, order_index, args.debug_dir)
            if row["status"] != "ok" and args.retries > 0:
                for attempt in range(1, args.retries + 1):
                    print(
                        f"  retry {attempt}/{args.retries}: round {r_idx} {app} "
                        f"({row['status']}: {'; '.join(row.get('errors') or [])[:160]})",
                        flush=True,
                    )
                    retry_row = run_once(app, r_idx, order_index, args.debug_dir)
                    if status_rank(retry_row) >= status_rank(row):
                        retry_row["retried"] = True
                        retry_row["attempts"] = attempt + 1
                        retry_row["first_attempt_errors"] = row.get("errors") or []
                        row = retry_row
                    else:
                        row["retried"] = True
                        row["attempts"] = attempt + 1
                        row["retry_errors"] = retry_row.get("errors") or []
                    if row["status"] == "ok":
                        break
            rows.append(row)
            if row["status"] != "failed":
                parts = []
                for label, key, unit in (
                    ("launch", "launch_to_first_frame_ms", "ms"),
                    ("mem", "launch_memory_mb", "MB"),
                    ("open10k", "open_10k_chat_ms", "ms"),
                    ("peak", "peak_memory_mb", "MB"),
                    ("idle", "idle_cpu_pct", "%"),
                    ("fps", "scroll_fps", ""),
                    ("blank", "scroll_blank_pct", "%"),
                ):
                    v = safe_float(row.get(key))
                    if v is not None:
                        parts.append(f"{label} {v:.1f}{unit}")
                print(f"  -> {row['status']}: " + ", ".join(parts), flush=True)
                if row.get("errors"):
                    print("  errors: " + "; ".join(row["errors"]), flush=True)
            else:
                print(
                    "  -> failed: " + "; ".join(row.get("errors") or ["unknown error"]),
                    flush=True,
                )

    meta = collect_metadata(args, backend, repo_root, app_paths_map, app_meta)
    meta["round_orders"] = orders
    summary = summarize(rows, args.apps, min_required_n(args.rounds))
    if backend.input_backend == "cua-driver":
        scroll_missing = any(
            bool(r.get("scroll_unpublishable_reason"))
            and (
                r.get("scroll_calibration_ok") is False
                or r.get("scroll_send_completed") is False
                or (safe_float(r.get("scroll_notches_sent")) or 0.0) < 120.0
            )
            for r in rows
        )
        send_missing = any(
            "send not verified" in str((r.get("unpublishable") or {}).get("peak_memory_mb", ""))
            for r in rows
        )
        if scroll_missing or send_missing:
            reason = (
                "background cua-driver workload differs across apps: "
                + (
                    "scroll was not delivered fairly for at least one app"
                    if scroll_missing
                    else "send was not verified for at least one app"
                )
            )
            for r in rows:
                r.setdefault("unpublishable", {}).setdefault("peak_memory_mb", reason)
        if send_missing:
            for r in rows:
                r.setdefault("unpublishable", {}).setdefault(
                    "idle_cpu_pct",
                    "background cua-driver send was not verified for at least one app; "
                    "idle state differs across apps",
                )
    unpub_by_app: dict[str, dict[str, str]] = {}
    for app in args.apps:
        reasons_by_metric: dict[str, str] = {}
        for r in rows:
            if r.get("app") != app:
                continue
            for metric, reason in (r.get("unpublishable") or {}).items():
                reasons_by_metric.setdefault(metric, str(reason))
        if reasons_by_metric:
            unpub_by_app[app] = reasons_by_metric
            for metric, reason in reasons_by_metric.items():
                st = summary["apps"][app]["metrics"].get(metric)
                if st is not None:
                    st["omitted"] = reason
                    st["unpublishable_reason"] = reason
    meta["unpublishable_by_app"] = unpub_by_app
    if unpub_by_app:
        print(
            "[not publishable] "
            + "; ".join(
                f"{app}: {', '.join(reasons)}"
                for app, reasons in unpub_by_app.items()
            ),
            flush=True,
        )
    if meta.get("platform") == "linux" and meta.get("software_gpu") is True:
        meta["unpublishable_metrics"] = [
            "launch_memory_mb",
            "peak_memory_mb",
            "idle_cpu_pct",
        ]
        meta["unpublishable_reason"] = (
            "Linux software GPU: WebKitGTK's DMABuf renderer without a GPU distorts "
            "Tauri's memory and idle CPU"
        )
    scroll_omitted, reasons = is_vm_or_software(meta)
    meta["scroll_reliable"] = not scroll_omitted
    if scroll_omitted:
        reason = "host is " + " and ".join(reasons)
        summary["scroll_omitted_reason"] = reason
        for app in args.apps:
            for key in ("scroll_fps", "scroll_blank_pct"):
                st = summary["apps"][app]["metrics"][key]
                st["omitted"] = reason
                st["median"] = None
                st["min"] = None
                st["max"] = None
        print(f"[scroll] FPS and blank % omitted: {reason}", flush=True)
    output = {
        "runner_version": RUNNER_VERSION,
        "metadata": meta,
        "rows": rows,
        "summary": summary,
    }

    out_path = Path(args.out).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")
    if args.markdown:
        md_path = Path(args.markdown).expanduser()
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(build_markdown(meta, summary, rows, args.apps))
    print_summary(summary, args.apps, out_path)
    if args.markdown:
        print(f"Markdown report written to {args.markdown}")

    failed_apps = [
        app
        for app in args.apps
        if summary["apps"][app]["ok_runs"] + summary["apps"][app]["partial_runs"] == 0
    ]
    publishable_runtime = any(
        st.get("median") is not None and not st.get("omitted")
        for app in args.apps
        for metric, st in summary["apps"][app]["metrics"].items()
        if metric in RUN_METRICS
    )
    if backend.input_backend == "cua-driver":
        backend.close_cua_driver()
    if failed_apps:
        sys.stderr.write(
            "No usable runs for: " + ", ".join(failed_apps) + "\n"
        )
        return 1
    if not publishable_runtime:
        sys.stderr.write(
            "No publishable runtime metrics: every metric was marked not publishable "
            "in the background cua-driver path; see the report.\n"
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
