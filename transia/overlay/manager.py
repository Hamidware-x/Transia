"""Overlay windows: one click-through subtitle window per region (plus one-shot ones).

Thread model: ``show`` / ``clear`` may be called from ANY thread (runner/worker threads);
they only emit Qt signals, and all widget work happens on the GUI thread.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Callable

from PySide6.QtCore import QObject, QPoint, QRect, QTimer, Qt, Signal
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtWidgets import QWidget

from ..core.regions import Monitor
from ..core.speaker import SpeakerColors
from . import native
from .placement import avoid_regions, compute_placement, max_text_width, to_logical
from .render import render_subtitle
from .selector import screen_for
from .style import SubtitleStyle
from .subwindow import SubtitleWindow


def build_segments(speaker: str | None, translation: str, colors: SpeakerColors) -> list[tuple[str, str | None]]:
    if speaker:
        return [(f"{speaker}: ", colors.color_for(speaker)), (translation, None)]
    return [(translation, None)]


class OverlayWindow(QWidget):
    clicked = Signal()                                       # only windows made with clickable=True receive the mouse

    def __init__(self, exclude_capture: bool, clickable: bool = False):
        super().__init__(None)
        self.clickable = clickable
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
                            | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, True)
        if QGuiApplication.platformName() == "xcb":          # XWayland: override-redirect = exact position, above fullscreen
            self.setWindowFlag(Qt.WindowType.X11BypassWindowManagerHint, True)
        for attr in (Qt.WidgetAttribute.WA_TranslucentBackground, Qt.WidgetAttribute.WA_ShowWithoutActivating,
                     Qt.WidgetAttribute.WA_NoSystemBackground):
            self.setAttribute(attr, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not clickable)
        self._img: QImage | None = None
        self._exclude = exclude_capture
        self._native_ready = False

    def set_image(self, img: QImage) -> None:
        self._img = img
        self.update()

    def mousePressEvent(self, e) -> None:
        self.clicked.emit()

    def paintEvent(self, _):
        if self._img is not None:
            p = QPainter(self)
            p.drawImage(0, 0, self._img)

    def logical_geometry(self, x: int, y: int, w: int, h: int, mon: Monitor | None) -> tuple[int, int, int, int]:
        screen = screen_for(mon, QGuiApplication.screens()) if mon is not None else None
        if screen is None:
            dpr = self.devicePixelRatioF() or 1.0
            return round(x / dpr), round(y / dpr), max(1, round(w / dpr)), max(1, round(h / dpr))
        if self.screen() is not screen:
            self.setScreen(screen)                           # so the picture is drawn with that monitor's scale
        g = screen.geometry()
        return to_logical((x, y, w, h), (mon.left, mon.top, mon.width, mon.height), (g.x(), g.y(), g.width(), g.height()))

    def place(self, x: int, y: int, w: int, h: int, mon: Monitor | None = None) -> None:
        """x, y, w, h in PHYSICAL pixels; ``mon`` is the monitor they are on."""
        geometry = self.logical_geometry(x, y, w, h, mon)
        if not self.isVisible():
            self.setGeometry(*geometry)
            self.show()
        hwnd = int(self.winId())
        if native.ON_WINDOWS:
            if not self._native_ready:
                native.make_overlay_window(hwnd, click_through=not self.clickable)
                native.exclude_from_capture(hwnd, self._exclude)
                self._native_ready = True
            native.move_topmost(hwnd, x, y, w, h)
        else:
            self.setGeometry(*geometry)

    def set_exclude_capture(self, on: bool) -> None:
        self._exclude = on
        if self._native_ready:
            native.exclude_from_capture(int(self.winId()), on)

    def reassert_topmost(self) -> None:
        if not native.ON_WINDOWS:
            if self.isVisible():
                self.raise_()
            return
        if native.ON_WINDOWS and self.isVisible() and self._native_ready:
            g = self.geometry()
            dpr = self.devicePixelRatioF() or 1.0
            native.move_topmost(int(self.winId()), round(g.x() * dpr), round(g.y() * dpr),
                                round(g.width() * dpr), round(g.height() * dpr))


class OverlayManager(QObject):
    _show_sig = Signal(str, object, tuple, str)
    _clear_sig = Signal(str)
    _clear_all_sig = Signal()

    def __init__(self, settings, colors: SpeakerColors, monitors: Callable[[], list[Monitor]], parent=None):
        super().__init__(parent)
        self.settings, self.colors, self._monitors = settings, colors, monitors
        self.style = SubtitleStyle.from_settings(settings.get)
        self.windows: dict[str, OverlayWindow] = {}
        self._last: dict[str, tuple] = {}                  # rid -> (speaker, translation, rect)
        self._once_timers: dict[str, QTimer] = {}
        self.visible = True
        self.window: SubtitleWindow | None = None           # used instead of the overlay when overlay.output == "window"
        # set by the app when the capture can see our windows: rectangles that must stay uncovered
        self.blocked: Callable[[], list[tuple]] = lambda: []
        self.position_unknown: Callable[[], bool] = lambda: False
        self._show_sig.connect(self._on_show, Qt.ConnectionType.QueuedConnection)
        self._clear_sig.connect(self._on_clear, Qt.ConnectionType.QueuedConnection)
        self._clear_all_sig.connect(self._on_clear_all, Qt.ConnectionType.QueuedConnection)
        self._raise_timer = QTimer(self)
        self._raise_timer.setInterval(1500)               # borderless games can re-take the top; reclaim it
        self._raise_timer.timeout.connect(lambda: [w.reassert_topmost() for w in self.windows.values()])
        self._raise_timer.start()
        settings.on_change(self._settings_changed)

    # ---- thread-safe API ----------------------------------------------------------
    def show(self, region_id: str, result, rect: tuple, source: str = "") -> None:
        self._show_sig.emit(region_id, result, tuple(rect), source)

    def clear(self, region_id: str) -> None:
        self._clear_sig.emit(region_id)

    def clear_all(self) -> None:
        self._clear_all_sig.emit()

    # ---- GUI-thread slots ---------------------------------------------------------------
    def _on_show(self, rid: str, result, rect: tuple, _source: str) -> None:
        if not getattr(result, "translation", ""):
            return
        self._last.pop(rid, None)                          # newest last (the subtitle window lists them in order)
        self._last[rid] = (result.speaker, result.translation, rect)
        self._render_and_place(rid)
        if rid.startswith("once") and not self.until_click:    # one-shot: not persistent, disappears by itself
            t = self._once_timers.get(rid)
            if t is None:
                t = QTimer(self)
                t.setSingleShot(True)
                t.timeout.connect(lambda r=rid: self._on_clear(r))
                self._once_timers[rid] = t
            t.start(int(float(self.settings.get("display.once_seconds", 6)) * 1000))   # restart = new text, new countdown

    @property
    def until_click(self) -> bool:
        return bool(self.settings.get("display.once_until_click", False))

    def _clear_once(self) -> None:
        for rid in [r for r in self._last if r.startswith("once")]:
            self._on_clear(rid)

    def _on_clear(self, rid: str) -> None:
        self._last.pop(rid, None)
        w = self.windows.pop(rid, None)
        if w is not None:
            w.hide()
            w.deleteLater()
        t = self._once_timers.pop(rid, None)
        if t is not None:
            t.stop()
            t.deleteLater()
        if self.window is not None:
            self._update_window()

    def _on_clear_all(self) -> None:
        for rid in list(self._last) + list(self.windows):
            self._on_clear(rid)
        if self.window is not None:
            self.window.set_lines([])

    # ---- rendering / placement ------------------------------------------------------------
    def _bounds_for(self, rect: tuple) -> Monitor:
        mons = self._monitors()
        l, t, w, h = rect
        cx, cy = l + w // 2, t + h // 2
        for m in mons:
            if m.left <= cx < m.left + m.width and m.top <= cy < m.top + m.height:
                return m
        return mons[0] if mons else Monitor(0, 0, 0, 1920, 1080)

    @property
    def window_mode(self) -> bool:
        return self.settings.get("overlay.output", "overlay") == "window"

    def _update_window(self) -> None:
        if self.window is None:
            self.window = SubtitleWindow(self.settings)
            self.window.clicked.connect(lambda: self._clear_once() if self.until_click else None)
        self.window.set_lines([(build_segments(sp, text, self.colors), self.style) for sp, text, _ in self._last.values()])
        if self.visible:
            if self._last and not self.window.isVisible():
                self.window.show()
        else:
            self.window.hide()

    def open_window(self) -> None:
        """Show the (empty) subtitle window so the user can drag it where they want it."""
        self.visible = True
        self._update_window()
        self.window.show()
        self.window.raise_()

    def _render_and_place(self, rid: str) -> None:
        if rid not in self._last:
            return
        if self.window_mode:
            self._update_window()
            return
        speaker, text, rect = self._last[rid]
        mon = self._bounds_for(rect)
        bounds = (mon.left, mon.top, mon.width, mon.height)
        win = self.windows.get(rid)
        if win is None:
            clickable = rid.startswith("once") and self.until_click
            win = self.windows[rid] = OverlayWindow(bool(self.settings.get("overlay.exclude_from_capture", True)), clickable)
            if clickable:
                win.clicked.connect(lambda r=rid: self._on_clear(r))
        st = self.style
        if self.position_unknown():                          # window capture of a non-fullscreen window
            st = replace(st, position="fixed_bottom")
        blocked = self.blocked()
        hidden = False
        scale = mon.height / 1080.0
        mw = max_text_width(st.position, rect, bounds, st.max_width_frac)
        for _ in range(2):                                   # 2nd pass only if the window landed on a monitor with another DPI
            dpr = win.devicePixelRatioF() or 1.0
            img = render_subtitle(build_segments(speaker, text, self.colors), st, mw, scale, dpr)
            pw, ph = img.width(), img.height()               # physical pixels
            x, y = compute_placement(st.position, rect, (pw, ph), bounds, horizontal=st.box, offset=(st.offset_x, st.offset_y))
            if blocked:
                spot = avoid_regions(x, y, (pw, ph), rect, blocked, bounds)
                hidden = spot is None
                if not hidden:
                    x, y = spot
            win.set_image(img)
            win.place(x, y, pw, ph, mon)
            if abs((win.devicePixelRatioF() or 1.0) - dpr) < 0.01:
                break
        if not self.visible or hidden:
            win.hide()

    # ---- live settings / visibility -----------------------------------------------------------------
    def _settings_changed(self, key: str) -> None:
        if key.startswith(("style", "speakers", "display")):
            self.refresh_style()
        if key == "overlay.output":
            for w in self.windows.values():
                w.hide()
                w.deleteLater()
            self.windows.clear()
            if not self.window_mode and self.window is not None:
                self.window.hide()
            for rid in list(self._last):
                self._render_and_place(rid)
        if key.startswith("overlay.exclude"):
            for w in self.windows.values():
                w.set_exclude_capture(bool(self.settings.get("overlay.exclude_from_capture", True)))

    def refresh_style(self) -> None:
        """Re-read appearance settings and re-render everything on screen (live preview)."""
        self.style = SubtitleStyle.from_settings(self.settings.get)
        self.colors.enabled = bool(self.settings.get("speakers.enabled", True))
        self.colors.mapping = {k.casefold(): v for k, v in (self.settings.get("speakers.colors", {}) or {}).items()}
        for rid in list(self._last):
            self._render_and_place(rid)

    def set_visible(self, on: bool) -> None:
        self.visible = on
        if self.window_mode and (self.window is not None or self._last):
            self._update_window()
            if on:
                self.window.show()
        for rid, w in self.windows.items():
            if on:
                self._render_and_place(rid)
            else:
                w.hide()

    def toggle(self) -> bool:
        self.set_visible(not self.visible)
        return self.visible
