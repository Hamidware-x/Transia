"""Wayland screen/window capture through the ScreenCast portal + PipeWire.

The desktop's own dialog grants the source. In the automatic mode the user grants *all monitors once*: that is
remembered for this monitor layout (not per game), and every region finds its monitor by itself. A single game window
("window" mode) is remembered per game profile. A window capture never contains our overlay. A monitor capture does, so the overlay must stay off the regions
(``captures_overlay``).
"""
from __future__ import annotations

import json
import logging
import select
import threading
import time
from pathlib import Path
from typing import Callable

import numpy as np

from ..i18n import tr
from ..capture.base import CaptureBackend, CaptureError, Rect
from ..core.regions import Monitor
from . import APP_ID, helper

log = logging.getLogger("transia.capture")
MONITOR, WINDOW = 1, 2
TYPES = {"screen": MONITOR, "window": WINDOW, "auto": MONITOR}
ERRORS = {"cancelled": tr("اشتراک صفحه لغو شد. برای انتخاب دوباره، «انتخاب صفحه/پنجره» را بزنید."),
          "missing": tr("بسته‌ی PipeWire برای GStreamer نصب نیست (فدورا: pipewire-gstreamer، دبیان: gstreamer1.0-pipewire)."),
          "unsupported": tr("سرویس اشتراک صفحه (xdg-desktop-portal) در دسترس نیست."),
          "closed": tr("اشتراک صفحه متوقف شد. دوباره شروع کنید.")}
NOT_SHARED = (tr("این مانیتور به اشتراک گذاشته نشده است. در صفحه‌ی «محدوده‌های ترجمه» دکمه‌ی «انتخاب دوباره‌ی صفحه» را بزنید "
              "و در پنجره‌ی سیستم همه‌ی مانیتورها را انتخاب کنید."))


def layout_signature(monitors: list[Monitor]) -> str:
    return ";".join(sorted(f"{m.width}x{m.height}+{m.left}+{m.top}" for m in monitors))


def workspace_box(monitors: list[Monitor], streams: list[dict]) -> Rect | None:
    """Some desktops can share the whole workspace as ONE picture. Returns the area it covers, else None."""
    if len(monitors) < 2 or len(streams) != 1 or not streams[0].get("size"):
        return None
    x0, y0 = min(m.left for m in monitors), min(m.top for m in monitors)
    w = max(m.left + m.width for m in monitors) - x0
    h = max(m.top + m.height for m in monitors) - y0
    sw, sh = streams[0]["size"]
    return (x0, y0, w, h) if sh and abs(sw / sh - w / h) < 0.01 else None


def match_stream(mon: Monitor, monitors: list[Monitor], streams: list[dict]) -> int | None:
    """Index of the portal stream showing ``mon``. Portal coordinates are logical and Qt/X ones may be scaled,
    so compare the *relative* placement inside the whole desktop."""
    if not streams:
        return None
    if len(monitors) <= 1:
        return 0

    def norm(boxes):
        x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        W = max(b[0] + b[2] for b in boxes) - x0 or 1
        H = max(b[1] + b[3] for b in boxes) - y0 or 1
        return [((b[0] - x0) / W, (b[1] - y0) / H, b[2] / W, b[3] / H) for b in boxes]

    mons = [(m.left, m.top, m.width, m.height) for m in monitors]
    here = monitors.index(mon)
    if all(s.get("pos") and s.get("size") for s in streams):
        boxes = [(*s["pos"], *s["size"]) for s in streams]
        if len(streams) == len(monitors):
            target, cands = norm(mons)[here], norm(boxes)
            return min(range(len(cands)), key=lambda i: sum(abs(a - b) for a, b in zip(target, cands[i])))
        # only some monitors are shared: the one at the same position and of the same shape
        for i, (x, y, w, h) in enumerate(boxes):
            if abs(x - mon.left) <= 2 and abs(y - mon.top) <= 2 and abs(w / h - mon.width / mon.height) < 0.02:
                return i
        return None
    return here if here < len(streams) else None


class PortalCapture(CaptureBackend):
    name = "portal"

    def __init__(self, token_path: str | Path, monitors: Callable[[], list[Monitor]], key: Callable[[], str] = lambda: "",
                 mode: str = "auto", command: list[str] | None = None, clock: Callable[[], float] = time.monotonic):
        self.token_path, self._mons, self._key, self.mode = Path(token_path), monitors, key, mode
        self._command, self._clock = command, clock
        self._lock = threading.RLock()
        self._proc = None
        self.state, self.error = "idle", ""
        self.streams: list[dict] = []
        self._frame_size: tuple[int, int] = (0, 0)
        self._session_key = ""
        self._last_raise = -1e9
        self._asked_again: set[str] = set()                 # layouts for which the dialog was already re-opened

    # ---- session ---------------------------------------------------------------------
    def _token_key(self) -> str:
        if self.mode == "window":
            return f"{self._key()}|window"
        return f"monitors|{layout_signature(self._mons())}"

    def _tokens(self) -> dict:
        try:
            d = json.loads(self.token_path.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_token(self, key: str, token: str) -> None:
        d = self._tokens()
        if token:
            d[key] = token
        else:
            d.pop(key, None)
        self.token_path.write_text(json.dumps(d), encoding="utf-8")
        self.token_path.chmod(0o600)

    def ensure_started(self) -> str:
        """Non-blocking. Returns the state: starting (dialog open) | ready | error."""
        with self._lock:
            if self.state == "idle":
                self.state, self._session_key = "starting", self._token_key()
                cfg = {"types": TYPES.get(self.mode, MONITOR), "app_id": APP_ID,
                       "restore_token": self._tokens().get(self._session_key, "")}
                try:
                    self._proc = helper.spawn("capture", cfg, self._command)
                except OSError as exc:
                    self.state, self.error = "error", tr('اجرای بخش ضبط تصویر ممکن نشد: {0}').format(exc)
                    return self.state
                threading.Thread(target=self._await_ready, args=(self._proc,), name="transia-portal", daemon=True).start()
            return self.state

    def _await_ready(self, proc) -> None:
        msg = helper.read_message(proc)                     # may take as long as the user looks at the dialog
        with self._lock:
            if proc is not self._proc:
                return
            if msg and msg.get("type") == "ready":
                self.streams = msg["streams"]
                self._save_token(self._session_key, msg.get("restore_token", ""))
                self.state = "ready"
            else:
                msg = msg or {"error": tr("برنامه‌ی کمکی بسته شد (python3-gobject نصب است؟)")}
                self.state = "error"
                self.error = ERRORS.get(msg.get("code", ""), tr('ضبط تصویر ممکن نشد: {0}').format(msg.get('error', '')))
                log.warning("portal capture: %s", msg)
                helper.stop(proc)
                self._proc = None

    def close(self) -> None:
        with self._lock:
            proc, self._proc = self._proc, None
            self.state, self.error, self.streams, self._frame_size = "idle", "", [], (0, 0)
        helper.stop(proc)

    def reset_error(self) -> None:
        if self.state == "error":
            self.close()

    def reselect(self) -> None:
        """Forget the remembered choice and show the system dialog again."""
        self.close()
        self._asked_again.clear()
        self._save_token(self._token_key(), "")
        self.ensure_started()

    def configure(self, mode: str, window_title: str = "", window_exe: str = "") -> None:
        self.mode = mode
        if self.state != "idle" and self._session_key != self._token_key():
            self.close()                                    # other mode or other game profile

    # ---- frames ----------------------------------------------------------------------
    def _read_exact(self, n: int, deadline: float) -> bytes:
        out = bytearray()
        while len(out) < n:
            if not select.select([self._proc.stdout], [], [], max(0.0, deadline - time.monotonic()))[0]:
                raise OSError("timeout")
            chunk = self._proc.stdout.read(n - len(out))
            if not chunk:
                raise OSError("helper closed")
            out += chunk
        return bytes(out)

    def _request(self, stream: int, fx: float, fy: float, fw: float, fh: float) -> np.ndarray | None:
        with self._lock:
            if self.state != "ready":
                return None
            try:
                self._proc.stdin.write(f"grab {stream} {fx:.6f} {fy:.6f} {fw:.6f} {fh:.6f}\n".encode())
                deadline = time.monotonic() + 5
                line = bytearray()
                while not line.endswith(b"\n"):
                    line += self._read_exact(1, deadline)
                head = json.loads(line)
                if not head.get("ok"):
                    raise OSError(head.get("error", "capture failed"))
                if not head.get("size"):
                    return None
                data = self._read_exact(head["size"], deadline)
            except (OSError, ValueError) as exc:
                closed = str(exc) in ("closed", "helper closed")
                self.close()
                self.state = "error"
                self.error = ERRORS["closed"] if closed else tr('ضبط تصویر قطع شد: {0}').format(exc)
                return None
            self._frame_size = (head["fw"], head["fh"])
        return np.ascontiguousarray(np.frombuffer(data, np.uint8).reshape(head["h"], head["w"], 4)[:, :, :3])

    @property
    def window_source(self) -> bool:
        return self.state == "ready" and bool(self.streams) and self.streams[0].get("source_type") == WINDOW

    @property
    def captures_overlay(self) -> bool:
        return not self.window_source

    def _window_geometry(self) -> tuple[Rect, bool] | None:
        """Where the captured window is on screen. The portal does not say; a fullscreen game covers a monitor,
        anything else gets a stand-in rectangle (second value False: its real position is unknown)."""
        if self._frame_size == (0, 0):
            self._request(0, 0, 0, 0.001, 0.001)
        fw, fh = self._frame_size
        mons = self._mons()
        if not fw or not mons:
            return None
        for m in mons:
            if abs(fw / fh - m.width / m.height) < 0.01 and fw >= m.width * 0.98:
                return (m.left, m.top, m.width, m.height), True
        m = mons[0]
        k = min(1.0, m.width / fw, m.height / fh)
        w, h = int(fw * k), int(fh * k)
        return (m.left + (m.width - w) // 2, m.top + (m.height - h) // 2, w, h), False

    @property
    def position_unknown(self) -> bool:
        if not self.window_source:
            return False
        g = self._window_geometry()
        return g is not None and not g[1]

    def client_rect(self) -> Rect | None:
        if not self.window_source:
            return None
        g = self._window_geometry()
        return g[0] if g else None

    def _monitor_source(self, mon: Monitor, monitors: list[Monitor]) -> tuple[int, Rect] | None:
        """(stream index, screen area that stream shows) for one monitor, or None when it was not shared."""
        box = workspace_box(monitors, self.streams)
        if box is not None:
            return 0, box
        idx = match_stream(mon, monitors, self.streams)
        return None if idx is None else (idx, (mon.left, mon.top, mon.width, mon.height))

    def _ask_again(self, monitors: list[Monitor]) -> bool:
        """A region is on a monitor we were not given: show the dialog once more instead of just failing."""
        sig = layout_signature(monitors)
        if sig in self._asked_again:
            return False
        self._asked_again.add(sig)
        self.close()
        self._save_token(self._token_key(), "")
        self.ensure_started()
        return True

    def _follow_layout(self) -> None:
        """A monitor was plugged in, removed or moved: start a session that matches the new layout."""
        with self._lock:
            stale = self.state != "idle" and self._session_key != self._token_key()
        if stale:
            self.close()

    def missing_monitors(self) -> list[int]:
        """Numbers (1-based) of the monitors the current session cannot see."""
        if self.state != "ready" or self.window_source:
            return []
        mons = self._mons()
        return [m.index + 1 for m in mons if self._monitor_source(m, mons) is None]

    def grab(self, rect: Rect) -> np.ndarray | None:
        self._follow_layout()
        state = self.ensure_started()
        if state == "error":
            if self._clock() - self._last_raise < 5:        # one message, not one per tick
                return None
            self._last_raise = self._clock()
            raise CaptureError(self.error)
        if state != "ready":
            return None
        left, top, w, h = rect
        if self.window_source:
            g = self._window_geometry()
            if g is None:
                return None
            (bx, by, bw, bh), idx = g[0], 0
        else:
            mons = self._mons()
            cx, cy = left + w // 2, top + h // 2
            mon = next((m for m in mons if m.left <= cx < m.left + m.width and m.top <= cy < m.top + m.height),
                       mons[0] if mons else None)
            if mon is None:
                return None
            source = self._monitor_source(mon, mons)
            if source is None:
                if self._ask_again(mons):
                    return None
                raise CaptureError(NOT_SHARED)
            idx, (bx, by, bw, bh) = source
        x0, y0 = max(left, bx), max(top, by)
        x1, y1 = min(left + w, bx + bw), min(top + h, by + bh)
        if x1 <= x0 or y1 <= y0:
            return None
        return self._request(idx, (x0 - bx) / bw, (y0 - by) / bh, (x1 - x0) / bw, (y1 - y0) / bh)

    def screenshots(self, monitors: list[Monitor]) -> dict[int, np.ndarray | None]:
        """One picture per monitor for the region selector."""
        out = {}
        for m in monitors:
            if self.window_source:
                g = self._window_geometry()
                frame = self._request(0, 0, 0, 1, 1) if g else None
                canvas = np.zeros((m.height, m.width, 3), np.uint8)
                if frame is not None:
                    (x, y, w, h), _ = g
                    if m.left <= x < m.left + m.width and m.top <= y < m.top + m.height:
                        import cv2
                        canvas[y - m.top:y - m.top + h, x - m.left:x - m.left + w] = cv2.resize(frame, (w, h))
                out[m.index] = canvas
            else:
                source = self._monitor_source(m, monitors)
                if source is None:
                    out[m.index] = None
                    continue
                idx, (bx, by, bw, bh) = source
                out[m.index] = self._request(idx, (m.left - bx) / bw, (m.top - by) / bh, m.width / bw, m.height / bh)
        return out
