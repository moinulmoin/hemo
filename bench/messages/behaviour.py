#!/usr/bin/env python3
"""Shared black-box behaviour test for the Messages apps.

One identical script drives ONeg, Electron, Tauri and Flutter through the real
input path (clicks, typing, wheel, window resize) and checks the seven required
features from SPEC.md on screenshots only: palette, selected row, unread badge,
the 10k chat opened at the bottom with its newest bubble flush above the
composer, Top/Latest, wheel scrolling, sending (preview, count, cleared input),
per-chat drafts, search (including the removed #N shortcut and the empty state),
narrow layout with the back button, and resize anchoring/tail pinning.

Usage (Linux, inside Xvfb):
  python3 bench/messages/behaviour.py --platform linux --apps oneg,electron,tauri,flutter \
      --out behaviour-linux.json --shots /tmp/behaviour-shots
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run as R  # noqa: E402

ALL_APPS = ["oneg", "electron", "tauri", "flutter"]

RAIL = (0x17, 0x1A, 0x21)
BG = (0x11, 0x13, 0x18)
SURFACE = (0x1E, 0x22, 0x2B)
SELECTED = (0x23, 0x2A, 0x3B)
OUTGOING = (0x25, 0x63, 0xEB)
INCOMING = (0x23, 0x28, 0x34)
ACCENT = (0x3B, 0x82, 0xF6)
GREEN = (0x10, 0xB9, 0x81)


def near(a: tuple[int, int, int], b: tuple[int, int, int], tol: int) -> bool:
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol and abs(a[2] - b[2]) <= tol


class View:
    """A client-area screenshot with logical-point helpers."""

    def __init__(self, frame: R.Frame, scale: float):
        self.f = frame
        self.s = scale if scale and scale > 0 else 1.0
        self.w = frame.width
        self.h = frame.height
        self.stride = frame.stride
        self.ro, self.go, self.bo = frame.offsets()
        self.raw = frame.raw

    def phys_px(self, x: int, y: int) -> tuple[int, int, int]:
        x = max(0, min(x, self.w - 1))
        y = max(0, min(y, self.h - 1))
        i = (y * self.w + x) * self.stride
        return (self.raw[i + self.ro], self.raw[i + self.go], self.raw[i + self.bo])

    def px(self, x: float, y: float) -> tuple[int, int, int]:
        return self.phys_px(int(round(x * self.s)), int(round(y * self.s)))

    def prect(self, rect: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
        x, y, w, h = rect
        px = int(round(x * self.s))
        py = int(round(y * self.s))
        pw = max(1, int(round(w * self.s)))
        ph = max(1, int(round(h * self.s)))
        px = max(0, min(px, self.w - 1))
        py = max(0, min(py, self.h - 1))
        pw = min(pw, self.w - px)
        ph = min(ph, self.h - py)
        return (px, py, pw, ph)

    def crop(self, rect: tuple[float, float, float, float]) -> R.Frame:
        px, py, pw, ph = self.prect(rect)
        return self.f.crop(px, py, pw, ph)

    def diff(self, other: "View", rect: tuple[float, float, float, float], step: int = 2) -> float:
        return R.mean_abs_diff(self.crop(rect), other.crop(rect), step=step)

    def count_colour(
        self,
        rect: tuple[float, float, float, float],
        target: tuple[int, int, int],
        tol: int = 18,
        step: int = 1,
    ) -> int:
        px, py, pw, ph = self.prect(rect)
        step = max(1, int(round(step * self.s)))
        n = 0
        raw, stride, ro, go, bo, w = self.raw, self.stride, self.ro, self.go, self.bo, self.w
        for yy in range(py, py + ph, step):
            base = yy * w * stride
            for xx in range(px, px + pw, step):
                i = base + xx * stride
                if (
                    abs(raw[i + ro] - target[0]) <= tol
                    and abs(raw[i + go] - target[1]) <= tol
                    and abs(raw[i + bo] - target[2]) <= tol
                ):
                    n += 1
        return n

    def bright_count(
        self,
        rect: tuple[float, float, float, float],
        thresh: int = 200,
        step: int = 1,
    ) -> int:
        """Pixels whose three channels all exceed thresh (typed ink, not muted hint text)."""
        px, py, pw, ph = self.prect(rect)
        step = max(1, int(round(step * self.s)))
        n = 0
        raw, stride, ro, go, bo, w = self.raw, self.stride, self.ro, self.go, self.bo, self.w
        for yy in range(py, py + ph, step):
            base = yy * w * stride
            for xx in range(px, px + pw, step):
                i = base + xx * stride
                if raw[i + ro] > thresh and raw[i + go] > thresh and raw[i + bo] > thresh:
                    n += 1
        return n

    def text_count(
        self,
        rect: tuple[float, float, float, float],
        thresh: int = 80,
        step: int = 1,
    ) -> int:
        """Pixels brighter than the rail background (any visible glyph)."""
        px, py, pw, ph = self.prect(rect)
        step = max(1, int(round(step * self.s)))
        n = 0
        raw, stride, ro, go, bo, w = self.raw, self.stride, self.ro, self.go, self.bo, self.w
        for yy in range(py, py + ph, step):
            base = yy * w * stride
            for xx in range(px, px + pw, step):
                i = base + xx * stride
                if max(raw[i + ro], raw[i + go], raw[i + bo]) > thresh:
                    n += 1
        return n

    def ink_width(
        self,
        rect: tuple[float, float, float, float],
        background: tuple[int, int, int] = RAIL,
        tol: int = 25,
    ) -> float:
        """Logical width of glyph ink inside a header text crop."""
        px, py, pw, ph = self.prect(rect)
        raw, stride, ro, go, bo, w = self.raw, self.stride, self.ro, self.go, self.bo, self.w
        lo: Optional[int] = None
        hi: Optional[int] = None
        for yy in range(py, py + ph):
            base = yy * w * stride
            for xx in range(px, px + pw):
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
        if lo is None or hi is None:
            return 0.0
        return (hi - lo + 1) / self.s

    def last_non_bg_row(
        self,
        rect: tuple[float, float, float, float],
        tol: int = 12,
        sx: int = 2,
    ) -> Optional[float]:
        """Bottom-most logical y in rect holding a pixel that is not thread background."""
        px, py, pw, ph = self.prect(rect)
        step = max(1, int(round(sx * self.s)))
        raw, stride, ro, go, bo, w = self.raw, self.stride, self.ro, self.go, self.bo, self.w
        for yy in range(py + ph - 1, py - 1, -1):
            base = yy * w * stride
            for xx in range(px, px + pw, step):
                i = base + xx * stride
                if (
                    abs(raw[i + ro] - BG[0]) > tol
                    or abs(raw[i + go] - BG[1]) > tol
                    or abs(raw[i + bo] - BG[2]) > tol
                ):
                    return yy / self.s
        return None

    def first_non_bg_row(
        self,
        rect: tuple[float, float, float, float],
        tol: int = 12,
        sx: int = 2,
    ) -> Optional[float]:
        px, py, pw, ph = self.prect(rect)
        step = max(1, int(round(sx * self.s)))
        raw, stride, ro, go, bo, w = self.raw, self.stride, self.ro, self.go, self.bo, self.w
        for yy in range(py, py + ph):
            base = yy * w * stride
            for xx in range(px, px + pw, step):
                i = base + xx * stride
                if (
                    abs(raw[i + ro] - BG[0]) > tol
                    or abs(raw[i + go] - BG[1]) > tol
                    or abs(raw[i + bo] - BG[2]) > tol
                ):
                    return yy / self.s
        return None


class Session:
    """One launched app driven through the platform backend."""

    def __init__(
        self,
        backend: R.PlatformBackend,
        app: str,
        platform: str,
        app_paths: R.AppPaths,
        shots_dir: Path,
        log_dir: Path,
    ):
        self.backend = backend
        self.app = app
        self.platform = platform
        self.app_paths = app_paths
        self.geo = R.layout(platform)
        self.shots_dir = shots_dir
        self.log_dir = log_dir
        self.proc: Optional[subprocess.Popen] = None
        self.launch_time = 0.0
        self.win: Optional[R.WindowInfo] = None
        self.log_fd = None
        self.log_path: Optional[Path] = None
        self.results: list[dict[str, Any]] = []
        self.shots: list[str] = []
        self.shot_no = 0

    # -- lifecycle ---------------------------------------------------------

    def launch(self) -> None:
        exe = self.app_paths.executable
        self.shots_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.log_dir / f"behaviour-{self.app}.log"
        self.log_fd = open(self.log_path, "w")
        baseline = self.backend.shot.grab_screen()
        env = self.backend.launch_env()
        kwargs: dict[str, Any] = {
            "cwd": str(exe.parent),
            "env": env,
            "stdout": self.log_fd,
            "stderr": subprocess.STDOUT,
        }
        if self.platform != "windows":
            kwargs["start_new_session"] = True
        argv = [str(exe)]
        if self.app == "electron" and self.platform == "linux":
            # Chromium's SUID sandbox helper is not setuid in a packaged build on CI.
            argv.append("--no-sandbox")
        t0 = time.perf_counter()
        self.launch_time = time.time()
        self.proc = subprocess.Popen(argv, **kwargs)
        self.win, _, _, _ = R.wait_for_first_frame(
            self.backend, self.proc, t0, baseline, self.launch_time, self.log_path
        )
        self.win = self.backend.place_window(self.win, self.proc.pid)
        time.sleep(0.8)

    def close(self) -> None:
        if self.proc is not None:
            try:
                self.backend.terminate_tree(
                    self.proc, self.launch_time or time.time(), self.app_paths.bundle_path
                )
            except Exception:
                pass
        if self.log_fd is not None:
            try:
                self.log_fd.close()
            except Exception:
                pass

    # -- capture / input ---------------------------------------------------

    def view(self) -> View:
        assert self.win is not None
        frame = self.backend.shot.grab(
            self.win.client_x, self.win.client_y, self.win.client_w, self.win.client_h
        )
        return View(frame, self.backend.shot.scale)

    def shot(self, name: str, v: Optional[View] = None) -> None:
        v = v or self.view()
        self.shot_no += 1
        path = self.shots_dir / f"{self.app}_{self.shot_no:02d}_{name}.png"
        try:
            R.write_png(path, v.f)
            self.shots.append(str(path))
        except Exception:
            pass

    def click(self, x: float, y: float, settle: float = 0.12) -> None:
        assert self.win is not None
        cx, cy = R.client_point(self.win, x, y)
        self.backend.move_pointer(cx, cy)
        time.sleep(0.03)
        self.backend.click_here()
        time.sleep(settle)

    def type_text(self, text: str, settle: float = 0.12) -> None:
        self.backend.type_text(text)
        time.sleep(settle)

    def press_enter(self, settle: float = 0.15) -> None:
        self.backend.press_enter()
        time.sleep(settle)

    def press_key(self, key: str, times: int = 1, settle: float = 0.03) -> None:
        for _ in range(times):
            self.backend.press_key(key)
            time.sleep(settle)

    def wheel(self, steps: int, pause: float = 0.06) -> None:
        assert self.win is not None
        cx, cy = R.client_point(self.win, *self.geo["thread_center"])
        self.backend.move_pointer(cx, cy)
        time.sleep(0.05)
        for _ in range(steps):
            self.backend.wheel_step()
            time.sleep(pause)

    def wait_until(
        self,
        predicate: Callable[[View], bool],
        timeout: float = 3.0,
        interval: float = 0.02,
    ) -> tuple[bool, Optional[View]]:
        deadline = time.perf_counter() + timeout
        last: Optional[View] = None
        while time.perf_counter() < deadline:
            v = self.view()
            last = v
            if predicate(v):
                return True, v
            time.sleep(interval)
        return False, last

    def resize(self, w: int, h: int, settle: float = 0.5) -> tuple[bool, str]:
        assert self.win is not None and self.proc is not None
        new_win = self.backend.resize_client(self.win, self.proc.pid, w, h)
        if new_win is None:
            return False, getattr(self.backend, "resize_error", None) or "resize failed"
        self.win = new_win
        time.sleep(settle)
        return True, ""

    # -- results -----------------------------------------------------------

    def record(self, name: str, ok: bool, detail: str = "", skipped: bool = False) -> None:
        status = "skip" if skipped else ("pass" if ok else "fail")
        self.results.append({"check": name, "status": status, "detail": detail})
        print(f"[{self.app}] {status:4s} {name}: {detail}", flush=True)

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        self.record(name, ok, detail)
        return ok


def text_right(
    view: View, rect: tuple[float, float, float, float], tol: int = 25, margin: float = 6.0
) -> float:
    """Rightmost logical x (client-relative) of glyphs inside a text field, ignoring
    its border, focus ring and the caret's vertical stroke near the left edge."""
    x, y, w, h = rect
    px, py, pw, ph = view.prect((x + margin, y + 8.0, w - 2.0 * margin, h - 16.0))
    origin = view.prect(rect)[0]
    for xx in range(px + pw - 1, px - 1, -1):
        for yy in range(py, py + ph):
            r, g, b = view.phys_px(xx, yy)
            if abs(r - SURFACE[0]) > tol or abs(g - SURFACE[1]) > tol or abs(b - SURFACE[2]) > tol:
                return (xx - origin) / view.s
    return 0.0


def thread_rect(g: dict[str, Any]) -> tuple[float, float, float, float]:
    return g["thread_rect"]


def timeline_rect(g: dict[str, Any]) -> tuple[float, float, float, float]:
    w = g["w"]
    return (301.0, float(g["header_top"]), w - 301.0 - 16.0, float(g["view_h"]))


def bottom_band(g: dict[str, Any], height: float = 40.0) -> tuple[float, float, float, float]:
    """Right-hand band just above the composer where the newest outgoing bubble sits."""
    w = g["w"]
    bottom = float(g["timeline_bottom"])
    return (w - 16.0 - 460.0, bottom - height, 460.0, height)


def top_band(g: dict[str, Any], height: float = 44.0) -> tuple[float, float, float, float]:
    w = g["w"]
    top = float(g["header_top"])
    return (301.0 + 16.0, top, w - 301.0 - 32.0, height)


def row_rect(g: dict[str, Any], idx: int) -> tuple[float, float, float, float]:
    y = g["row_tops"][idx]
    h = 56.0 if idx in (1, 2, 4) else 55.0
    return (12.0, y, 276.0, h)


def preview_rect(g: dict[str, Any], idx: int) -> tuple[float, float, float, float]:
    y = g["row_tops"][idx]
    return (62.0, y + 30.0, 170.0, 20.0)


def header_rect(g: dict[str, Any]) -> tuple[float, float, float, float]:
    return (301.0, 0.0, g["w"] - 301.0, 64.0)


def title_rect(g: dict[str, Any]) -> tuple[float, float, float, float]:
    return g["title_crop"]


def subtitle_rect(g: dict[str, Any]) -> tuple[float, float, float, float]:
    return g["subtitle_crop"]


def run_app(
    backend: R.PlatformBackend,
    app: str,
    platform: str,
    repo_root: Path,
    apps_dir: Path,
    shots_dir: Path,
    log_dir: Path,
) -> dict[str, Any]:
    ap = R.resolve_app_paths(app, platform, apps_dir, repo_root)
    g = R.layout(platform)
    w, h = g["w"], g["h"]
    session = Session(backend, app, platform, ap, shots_dir, log_dir)
    out: dict[str, Any] = {"app": app, "checks": session.results, "shots": session.shots}
    if not ap.executable.exists():
        session.record("executable", False, f"missing {ap.executable} (build: {ap.build_command})")
        return out

    try:
        session.launch()
    except Exception as exc:
        session.record("launch", False, f"{type(exc).__name__}: {exc}")
        session.close()
        return out

    try:
        tr = thread_rect(g)
        # 1. Launch: window found at the default client size and the app's own UI painted
        # (a webview can show its white default background before the page paints).
        cw, ch = session.win.client_w, session.win.client_h
        size_ok = abs(cw - w) <= 2 and abs(ch - h) <= 2

        def launch_ready(cur: View) -> bool:
            return (
                near(cur.px(4, 400), RAIL, 14)
                and near(cur.px(306, 20), RAIL, 14)
                and cur.count_colour(tr, OUTGOING, tol=16, step=4) > 20
                and R.frame_range_rgb(cur.f, step=8) > 6.0
            )

        painted, v = session.wait_until(launch_ready, timeout=12.0)
        if v is None:
            v = session.view()
        session.shot("launch", v)
        session.check(
            "launch",
            size_ok and painted,
            f"client {int(cw)}x{int(ch)} expected {w}x{h}, painted={painted} "
            f"rail={v.px(4, 400)} header={v.px(306, 20)}",
        )

        # 2. Palette and selected row.
        rail_px = v.px(4, 400)
        sel_px = v.px(16, g["row_centers"][0][1])
        other_px = v.px(16, g["row_centers"][1][1])
        comp_px = v.px(g["composer_rect"][0] + 6, g["composer_rect"][1] + 20)
        send_px = v.px(g["send_button"][0], g["send_button"][1] - 14)
        header_px = v.px(306, 20)
        badge_px = v.count_colour(row_rect(g, 1), ACCENT, tol=16)
        session.check(
            "palette",
            near(rail_px, RAIL, 10)
            and near(sel_px, SELECTED, 12)
            and near(other_px, RAIL, 10)
            and near(comp_px, SURFACE, 12)
            and near(send_px, ACCENT, 14)
            and near(header_px, RAIL, 10),
            f"rail={rail_px} selected={sel_px} row1={other_px} input={comp_px} send={send_px} header={header_px}",
        )
        session.check(
            "unread_badge",
            badge_px >= 12,
            f"{badge_px} accent pixels in Engineering row",
        )

        # 3. Thread bubbles on the default chat (Alex).
        out_n = v.count_colour(tr, OUTGOING, tol=16, step=2)
        in_n = v.count_colour(tr, INCOMING, tol=10, step=2)
        bg_px = v.px(310, float(g["header_top"]) + 5)
        session.check(
            "thread_bubbles",
            out_n > 200 and in_n > 200 and near(bg_px, BG, 8),
            f"outgoing={out_n} incoming={in_n} bg={bg_px}",
        )

        # 4. Open the 10k chat (Engineering, row 1) and verify which chat opened.
        before_open = v
        before_title_w = v.ink_width(title_rect(g))
        before_subtitle_w = v.ink_width(subtitle_rect(g))
        session.click(*g["row_centers"][1], settle=0.0)
        changed, opened = session.wait_until(
            lambda cur: cur.diff(before_open, tr, step=4) > 2.0, timeout=5.0
        )
        time.sleep(0.7)  # let measured heights settle
        v10 = session.view()
        session.shot("10k", v10)
        sub_diff = v10.diff(before_open, subtitle_rect(g), step=1)
        header_changed = v10.diff(before_open, header_rect(g), step=4) > 0.3
        title_ratio = (v10.ink_width(title_rect(g)) / before_title_w) if before_title_w > 0 else 0.0
        subtitle_ratio = (
            v10.ink_width(subtitle_rect(g)) / before_subtitle_w
        ) if before_subtitle_w > 0 else 0.0
        row0_px = v10.px(16, g["row_centers"][0][1])
        row1_px = v10.px(16, g["row_centers"][1][1])
        row2_px = v10.px(16, g["row_centers"][2][1])
        row1_highlight = near(row1_px, SELECTED, 12) or near(row1_px, SURFACE, 12)
        identity_ok = (
            row1_highlight
            and near(row0_px, RAIL, 12)
            and near(row2_px, RAIL, 12)
            and title_ratio >= R.OPEN_TITLE_WIDTH_RATIO_MIN
            and subtitle_ratio >= R.OPEN_SUBTITLE_WIDTH_RATIO_MIN
        )
        open_ok = (
            changed
            and header_changed
            and identity_ok
            and R.frame_range_rgb(v10.crop(tr), step=8) > 6.0
        )
        session.check(
            "open_10k_chat",
            open_ok,
            f"thread_changed={changed} header_changed={header_changed} "
            f"subtitle_diff={sub_diff:.2f} row0={row0_px} row1={row1_px} row2={row2_px} "
            f"title_ratio={title_ratio:.3f} subtitle_ratio={subtitle_ratio:.3f}",
        )

        # Newest bubble flush above the composer (no blank band above the composer).
        band = bottom_band(g, height=200.0)
        last_row = v10.last_non_bg_row(band, tol=12, sx=2)
        bottom = float(g["timeline_bottom"])
        gap = (bottom - 1.0 - last_row) if last_row is not None else 999.0
        blue_near = (
            v10.count_colour(
                (band[0], bottom - 50.0, band[2], 48.0), OUTGOING, tol=16, step=2
            )
            if last_row is not None
            else 0
        )
        session.check(
            "newest_bubble_above_composer",
            last_row is not None and 0.0 <= gap <= 10.0 and blue_near > 100,
            f"last non-bg row y={last_row} composer top={bottom} gap={gap:.1f}px outgoing_px={blue_near}",
        )

        # 5. Top button.
        before_top = v10
        session.click(*g["top_button"], settle=0.0)
        moved, _ = session.wait_until(
            lambda cur: cur.diff(before_top, tr, step=4) > 1.0, timeout=2.5
        )
        time.sleep(0.35)
        vtop = session.view()
        session.shot("top", vtop)
        top_blue = vtop.count_colour(top_band(g, 44.0), OUTGOING, tol=16, step=2)
        session.check(
            "top_button",
            moved and top_blue > 60,
            f"moved={moved} outgoing pixels in top band={top_blue}",
        )

        # 6. Wheel scroll.
        session.wheel(4)
        time.sleep(0.35)
        vwheel = session.view()
        session.shot("wheel", vwheel)
        wheel_diff = vwheel.diff(vtop, tr, step=4)
        session.check("wheel_scroll", wheel_diff > 1.0, f"thread diff after 4 wheel notches={wheel_diff:.2f}")

        # 7. Latest button returns to the bottom view.
        session.click(*g["latest_button"], settle=0.0)
        back, _ = session.wait_until(
            lambda cur: cur.diff(vwheel, tr, step=4) > 1.0, timeout=2.5
        )
        time.sleep(0.4)
        vlatest = session.view()
        session.shot("latest", vlatest)
        latest_diff = vlatest.diff(v10, tr, step=4)
        session.check(
            "latest_button",
            back and latest_diff < 2.0,
            f"moved_back={back} diff vs 10k bottom view={latest_diff:.2f}",
        )

        # 8. Send a message.
        comp = g["composer_rect"]
        comp_rect = (float(comp[0]), float(comp[1]), float(comp[2]), float(comp[3]))
        eng_empty = vlatest
        before_preview = vlatest.crop(preview_rect(g, 1))
        before_sub = vlatest.crop(subtitle_rect(g))
        eng_placeholder_right = text_right(eng_empty, comp_rect)
        session.click(*g["composer_input"], settle=0.2)
        session.type_text("behaviour ping")
        typed_view = session.view()
        typed_right = text_right(typed_view, comp_rect)
        typed_diff = abs(eng_placeholder_right - typed_right)
        session.press_enter(settle=0.0)
        sent, _ = session.wait_until(
            lambda cur: cur.diff(vlatest, tr, step=4) > 1.0, timeout=2.0
        )
        time.sleep(0.45)
        vsent = session.view()
        session.shot("after_send", vsent)
        preview_diff = R.mean_abs_diff(before_preview, vsent.crop(preview_rect(g, 1)), step=1)
        sub_sent = R.mean_abs_diff(before_sub, vsent.crop(subtitle_rect(g)), step=1)
        cleared_right = text_right(vsent, comp_rect)
        cleared_diff = abs(cleared_right - eng_placeholder_right)
        cleared = cleared_diff < 12.0 and typed_diff > 15.0
        sent_blue = vsent.count_colour(
            (band[0], bottom - 50.0, band[2], 48.0), OUTGOING, tol=16, step=2
        )
        session.check(
            "send_message",
            typed_diff > 0.5 and sent and preview_diff > 0.8 and sub_sent > 0.3 and cleared and sent_blue > 100,
            f"text_right placeholder={eng_placeholder_right:.0f} typed={typed_right:.0f} "
            f"sent={sent} preview_diff={preview_diff:.2f} count_header_diff={sub_sent:.2f} "
            f"composer_cleared={cleared} (right={cleared_right:.0f}) outgoing_px={sent_blue}",
        )

        # 9. Per-chat drafts.
        session.click(*g["row_centers"][0], settle=0.0)
        _, _ = session.wait_until(
            lambda cur: cur.diff(vsent, tr, step=4) > 2.0, timeout=3.0
        )
        time.sleep(0.45)
        alex_view = session.view()
        alex_empty_right = text_right(alex_view, comp_rect)
        session.click(*g["composer_input"], settle=0.2)
        session.type_text("draft one, kept for Alex")
        time.sleep(0.2)
        alex_draft_view = session.view()
        alex_draft_right = text_right(alex_draft_view, comp_rect)
        draft_typed = abs(alex_draft_right - alex_empty_right)
        session.click(*g["row_centers"][1], settle=0.0)
        _, _ = session.wait_until(
            lambda cur: cur.diff(alex_draft_view, tr, step=4) > 2.0, timeout=3.0
        )
        time.sleep(0.45)
        eng_again = session.view()
        eng_again_right = text_right(eng_again, comp_rect)
        kept_own = abs(eng_again_right - eng_placeholder_right) < 12.0
        session.click(*g["composer_input"], settle=0.2)
        session.type_text("draft two")
        time.sleep(0.2)
        eng_draft = session.view()
        session.click(*g["row_centers"][0], settle=0.0)
        _, _ = session.wait_until(
            lambda cur: cur.diff(eng_draft, tr, step=4) > 2.0, timeout=3.0
        )
        time.sleep(0.45)
        alex_back = session.view()
        session.shot("draft_restored", alex_back)
        alex_back_right = text_right(alex_back, comp_rect)
        restored = abs(alex_back_right - alex_draft_right) < 8.0
        restored_vs_empty = abs(alex_back_right - alex_empty_right) > 15.0
        session.check(
            "drafts_per_chat",
            draft_typed > 15.0 and kept_own and restored and restored_vs_empty,
            f"text_right: alex_empty={alex_empty_right:.0f} alex_typed={alex_draft_right:.0f} "
            f"engineering_own={eng_again_right:.0f} (placeholder {eng_placeholder_right:.0f}) "
            f"alex_restored={alex_back_right:.0f}",
        )

        # Clear Alex's draft so later checks start clean.
        session.click(*g["composer_input"], settle=0.12)
        session.press_key("backspace", times=25, settle=0.02)
        time.sleep(0.2)

        # 10. Search: title match, removed #N shortcut, empty state, clear.
        session.click(*g["search"], settle=0.15)
        session.type_text("engineering")
        time.sleep(0.35)
        vsearch = session.view()
        session.shot("search_match", vsearch)
        row0_after = g["row_tops"][0] + 56.0 + 4.0 + 28.0  # where row 1 would sit if unfiltered
        second_slot = vsearch.px(150, row0_after)
        first_avatar = vsearch.count_colour(row_rect(g, 0), GREEN, tol=16, step=2)
        search_ok = near(second_slot, RAIL, 12) and first_avatar > 100
        session.check(
            "search_title",
            search_ok,
            f"second_slot={second_slot} engineering_avatar_px={first_avatar}",
        )
        session.press_key("backspace", times=11, settle=0.02)
        session.type_text("#5")
        time.sleep(0.35)
        vhash = session.view()
        session.shot("search_hash", vhash)
        list_region = (12.0, g["row_tops"][0], 276.0, 220.0)
        hash_green = vhash.count_colour(list_region, GREEN, tol=16, step=2)
        hash_text = vhash.text_count(list_region, thresh=90, step=2)
        session.press_key("backspace", times=2, settle=0.02)
        session.type_text("zzzz")
        time.sleep(0.35)
        vempty = session.view()
        session.shot("search_empty", vempty)
        hash_vs_empty = R.mean_abs_diff(
            vhash.crop(list_region), vempty.crop(list_region), step=2
        )
        hash_ok = hash_green == 0 and hash_text > 20 and hash_vs_empty < 3.0
        session.check(
            "search_no_hash_shortcut",
            hash_ok,
            f"green_px={hash_green} text_px={hash_text} diff_vs_empty={hash_vs_empty:.2f} "
            "(empty state shown)",
        )
        empty_region = (12.0, g["row_tops"][0], 276.0, 250.0)
        empty_green = vempty.count_colour(empty_region, GREEN, tol=16, step=2)
        empty_accent = vempty.count_colour(empty_region, ACCENT, tol=16, step=2)
        empty_text = vempty.text_count(empty_region, thresh=90, step=2)
        empty_ok = empty_green == 0 and empty_accent == 0 and empty_text > 20
        session.check(
            "search_empty_state",
            empty_ok,
            f"green_px={empty_green} accent_px={empty_accent} text_px={empty_text}",
        )
        session.press_key("backspace", times=4, settle=0.02)
        time.sleep(0.35)
        vclear = session.view()
        session.shot("search_cleared", vclear)
        restored_rows = vclear.count_colour(row_rect(g, 1), GREEN, tol=16, step=2)
        session.check(
            "search_clear_restores",
            restored_rows > 100,
            f"engineering avatar pixels after clear={restored_rows}",
        )

        # 11. Narrow layout and back button (resize the client to 420x760).
        narrow_w, narrow_h = 420, 620
        resized, why = session.resize(narrow_w, narrow_h)
        if not resized:
            reason = f"window resize unavailable on this host: {why}"
            session.record("narrow_layout", False, reason, skipped=True)
            session.record("resize_anchor", False, reason, skipped=True)
            session.record("resize_tail_pin", False, reason, skipped=True)
        else:
            time.sleep(0.5)
            vn = session.view()
            session.shot("narrow_thread", vn)
            # Thread pane only: left edge shows the thread background, not the rail.
            left_bg = vn.px(6, 400)
            back_accent = vn.count_colour((10.0, 30.0, 90.0, 40.0), ACCENT, tol=16, step=1)
            narrow_thread_ok = near(left_bg, BG, 10) and back_accent > 12
            # Tap the back button -> chat list fills the window.
            session.click(48.0, 50.0, settle=0.4)
            vl = session.view()
            session.shot("narrow_list", vl)
            side_top = 30 if platform == "macos" else 14
            n_row0_y = side_top + 34 + 10 + 38 + 10 + 27.5
            list_rail = vl.px(4, 400)
            n_avatar = vl.count_colour((10.0, n_row0_y - 20.0, 60.0, 40.0), ACCENT, tol=16, step=1)
            narrow_list_ok = near(list_rail, RAIL, 10) and n_avatar > 60
            # Tap Alex (row 0) -> thread again.
            session.click(150.0, n_row0_y, settle=0.5)
            vt = session.view()
            session.shot("narrow_thread_again", vt)
            thread_again = near(vt.px(6, 400), BG, 10)
            session.check(
                "narrow_layout",
                narrow_thread_ok and narrow_list_ok and thread_again,
                f"thread_left={left_bg} back_accent_px={back_accent} list_rail={list_rail} "
                f"avatar_px={n_avatar} thread_again={thread_again}",
            )

            # Back to the default wide size for the resize checks.
            back_wide, why_back = session.resize(w, h)
            if not back_wide:
                reason = f"could not restore wide window: {why_back}"
                session.record("resize_anchor", False, reason, skipped=True)
                session.record("resize_tail_pin", False, reason, skipped=True)
            else:
                time.sleep(0.5)
                # 12. Resize anchoring: open the 10k chat, scroll to Top, wheel a few
                # notches, then change the height; the row at the top must stay put.
                session.click(*g["row_centers"][1], settle=0.0)
                _, _ = session.wait_until(
                    lambda cur: cur.diff(vt, tr, step=4) > 2.0, timeout=3.0
                )
                time.sleep(0.6)
                session.click(*g["top_button"], settle=0.4)
                session.wheel(3)
                time.sleep(0.5)
                v_anchor = session.view()
                session.shot("anchor_before", v_anchor)
                top_rect = top_band(g, 44.0)
                shorter, why_short = session.resize(w, h - 40)
                if not shorter:
                    session.record("resize_anchor", False, f"height resize failed: {why_short}", skipped=True)
                else:
                    time.sleep(0.5)
                    v_anchor2 = session.view()
                    session.shot("anchor_after", v_anchor2)
                    anchor_diff = v_anchor2.diff(v_anchor, top_rect, step=1)
                    session.check(
                        "resize_anchor",
                        anchor_diff < 2.0 and R.frame_range_rgb(v_anchor2.crop(tr), step=8) > 6.0,
                        f"top-band diff before/after height change={anchor_diff:.2f}",
                    )
                # 13. Tail pin: at the latest message, resize the height back; the newest
                # bubble must stay flush above the composer.
                session.click(*g["latest_button"], settle=0.5)
                v_tail = session.view()
                session.shot("tail_before", v_tail)
                restored_h, why_restore = session.resize(w, h)
                if not restored_h:
                    session.record("resize_tail_pin", False, f"height resize failed: {why_restore}", skipped=True)
                else:
                    time.sleep(0.6)
                    v_tail2 = session.view()
                    session.shot("tail_after", v_tail2)
                    last_row = v_tail2.last_non_bg_row(bottom_band(g, 200.0), tol=12, sx=2)
                    bottom = float(g["timeline_bottom"])
                    gap = (bottom - 1.0 - last_row) if last_row is not None else 999.0
                    short_bottom = bottom - 40.0
                    short_band = (bottom_band(g)[0], short_bottom - 50.0, bottom_band(g)[2], 46.0)
                    long_band = (bottom_band(g)[0], bottom - 50.0, bottom_band(g)[2], 46.0)
                    tail_diff = R.mean_abs_diff(
                        v_tail.crop(short_band), v_tail2.crop(long_band), step=2
                    )
                    session.check(
                        "resize_tail_pin",
                        0.0 <= gap <= 10.0 and tail_diff < 3.0,
                        f"gap={gap:.1f}px bottom-band diff={tail_diff:.2f}",
                    )

    except Exception as exc:
        session.record("harness", False, f"{type(exc).__name__}: {exc}")
    finally:
        session.close()
    return out


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--platform", required=True, choices=R.PLATFORMS)
    parser.add_argument("--apps", default=",".join(ALL_APPS))
    parser.add_argument("--apps-dir", type=Path, default=None)
    parser.add_argument("--build", action="store_true", help="build each app before testing it")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--markdown", type=Path, default=None)
    parser.add_argument("--shots", type=Path, default=None)
    parser.add_argument("--machine", default=None)
    args = parser.parse_args(argv)
    apps = [a.strip() for a in args.apps.split(",") if a.strip()]
    if not apps:
        parser.error("--apps must name at least one app")
    for app in apps:
        if app not in ALL_APPS:
            parser.error(f"unknown app {app}; choose from {', '.join(ALL_APPS)}")
    args.apps = apps
    return args


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    repo_root = HERE.parents[1]
    apps_dir = (args.apps_dir or repo_root).expanduser().resolve()
    if args.platform == "linux" and not os.environ.get("DISPLAY"):
        sys.stderr.write("Error: DISPLAY is not set; run under Xvfb (see README).\n")
        return 2
    tmp_root = None
    if args.shots is None:
        tmp_root = Path(tempfile.mkdtemp(prefix="messages-behaviour-"))
        shots_dir = tmp_root / "shots"
    else:
        shots_dir = args.shots
    log_dir = shots_dir.parent / "logs" if args.shots else shots_dir / "logs"
    shots_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    try:
        backend = R.PlatformBackend(args.platform, repo_root)
    except R.MetricError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 2

    build_failures: dict[str, str] = {}
    if args.build:
        for app in args.apps:
            ap = R.resolve_app_paths(app, args.platform, apps_dir, repo_root)
            try:
                R.run_build(ap)
            except Exception as exc:
                build_failures[app] = f"{type(exc).__name__}: {exc}"
                sys.stderr.write(f"[build] {app} failed: {exc}\n")

    apps_out = []
    for app in args.apps:
        print(f"\n=== behaviour: {app} ({args.platform}) ===", flush=True)
        if app in build_failures:
            apps_out.append(
                {
                    "app": app,
                    "checks": [
                        {
                            "check": "build",
                            "status": "fail",
                            "detail": build_failures[app],
                        }
                    ],
                    "shots": [],
                }
            )
            continue
        try:
            apps_out.append(
                run_app(backend, app, args.platform, repo_root, apps_dir, shots_dir, log_dir)
            )
        except Exception as exc:
            apps_out.append(
                {
                    "app": app,
                    "checks": [{"check": "harness", "status": "fail", "detail": f"{type(exc).__name__}: {exc}"}],
                    "shots": [],
                }
            )

    report = {
        "platform": args.platform,
        "machine": args.machine or socket.gethostname(),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "apps": apps_out,
    }
    args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")

    lines = ["| App | Checks | Passed | Failed | Skipped |", "|---|---|---|---|---|"]
    all_ok = True
    for entry in apps_out:
        checks = entry["checks"]
        passed = sum(1 for c in checks if c["status"] == "pass")
        failed = sum(1 for c in checks if c["status"] == "fail")
        skipped = sum(1 for c in checks if c["status"] == "skip")
        if failed:
            all_ok = False
        lines.append(
            f"| {entry['app']} | {len(checks)} | {passed} | {failed} | {skipped} |"
        )
        for c in checks:
            if c["status"] != "pass":
                lines.append(f"| {entry['app']} | {c['check']} {c['status']}: {c['detail']} | | | |")
    summary = "\n".join(lines)
    print("\n" + summary, flush=True)
    if args.markdown:
        args.markdown.write_text(summary + "\n", encoding="utf-8")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
