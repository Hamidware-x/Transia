"""Subtitles in an ordinary window instead of on top of the game.

An overlay cannot be hidden from screen recording on Linux; a separate window can: put it on another monitor, or
record only the game window in OBS. It can also be captured on purpose as its own OBS source.
"""
from __future__ import annotations

from PySide6.QtCore import QByteArray, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from .render import render_subtitle

TITLE = "Transia Subtitles"
MAX_LINES = 4


class SubtitleWindow(QWidget):
    clicked = Signal()

    def __init__(self, settings):
        super().__init__(None)
        self.settings = settings
        self.setWindowTitle(TITLE)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setMinimumSize(320, 90)
        self.resize(900, 220)
        saved = str(settings.get("overlay.window_geometry", "") or "")
        if saved:
            self.restoreGeometry(QByteArray.fromBase64(saved.encode()))
        self.lines: list[tuple] = []                          # (segments, style), oldest first

    def set_lines(self, lines: list[tuple]) -> None:
        self.lines = lines[-MAX_LINES:]
        self.update()

    def images(self) -> list[QImage]:
        dpr = self.devicePixelRatioF() or 1.0
        return [render_subtitle(segments, style, int(self.width() * dpr), 1.0, dpr) for segments, style in self.lines]

    def mousePressEvent(self, e) -> None:
        self.clicked.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0b0d12"))
        y = self.height() - 8
        for img in reversed(self.images()):                    # newest at the bottom
            size = img.deviceIndependentSize()
            y -= size.height()
            p.drawImage(int((self.width() - size.width()) / 2), int(y), img)
            y -= 4
            if y < 0:
                break

    def _remember(self) -> None:
        self.settings.set("overlay.window_geometry", bytes(self.saveGeometry().toBase64()).decode())

    def closeEvent(self, e) -> None:
        self._remember()
        super().closeEvent(e)

    def hideEvent(self, e) -> None:
        self._remember()
        super().hideEvent(e)
