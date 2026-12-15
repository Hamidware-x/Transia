"""UI building blocks: theme, cards, labelled rows, colour/hotkey/slider controls. Persian + RTL."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QPalette, QPixmap
from PySide6.QtWidgets import (QSizePolicy, QAbstractScrollArea, QAbstractSpinBox, QApplication, QColorDialog, QComboBox, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSlider, QVBoxLayout, QWidget)

from .. import i18n
from ..i18n import tr
from ..core.hotkeys import parse_hotkey
from . import themes

ICONS = (Path(__file__).resolve().parent.parent / "assets" / "icons").as_posix()
QSS = themes.build_qss(themes.resolve(themes.DEFAULT), i18n.rtl(), ICONS)       # the default theme with the shipped icons


def apply_theme(app: QApplication, settings=None) -> None:
    """Paint the application in the theme chosen in ``settings`` (the default dark theme when there are none)."""
    themes.apply(app, settings)


# the side reading starts from: right in Persian, left in English (the name is historical)
RIGHT = ((Qt.AlignmentFlag.AlignRight if i18n.rtl() else Qt.AlignmentFlag.AlignLeft)
         | Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignAbsolute)


def label(text: str, name: str = "", wrap: bool = False) -> QLabel:
    """Persian UI: text hugs the RIGHT edge whatever its script (Latin text would otherwise sit on the left)."""
    l = QLabel(text)
    l.setAlignment(RIGHT)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    if wrap and i18n.rtl():
        # Qt shifts a full right-to-left line by the width of its trailing space, past the left edge: leave room for it
        l.setContentsMargins(8, 0, 0, 0)
    return l


class Card(QFrame):
    def __init__(self, title: str = "", hint: str = ""):
        super().__init__()
        self.setObjectName("card")
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(18, 14, 18, 16)
        self.v.setSpacing(10)
        if title:
            self.v.addWidget(label(title, "h2"))
        if hint:
            self.v.addWidget(label(hint, "muted", True))

    def add(self, w) -> None:
        self.v.addWidget(w) if isinstance(w, QWidget) else self.v.addLayout(w)

    def row(self, text: str, *widgets, stretch_last: bool = True) -> QHBoxLayout:
        h = QHBoxLayout()
        h.setSpacing(10)
        lab = QLabel(text)
        lab.setAlignment(RIGHT)
        lab.setMinimumWidth(140)
        h.addWidget(lab)
        for i, w in enumerate(widgets):
            if isinstance(w, QLabel):
                w.setAlignment(RIGHT)
            h.addWidget(w, 1 if (stretch_last and i == len(widgets) - 1) else 0)
        self.v.addLayout(h)
        return h


class Page(QWidget):
    """A scrollable-free page with a title; subclasses add Cards to ``self.body``."""

    def __init__(self, title: str, subtitle: str = ""):
        super().__init__()
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 18)
        outer.setSpacing(12)
        outer.addWidget(label(title, "h1"))
        if subtitle:
            outer.addWidget(label(subtitle, "muted", True))
        self.body = QVBoxLayout()
        self.body.setSpacing(12)
        outer.addLayout(self.body)
        outer.addStretch(1)

    def on_show(self) -> None:           # called when the page becomes visible: refresh dynamic content
        pass


class ColorButton(QPushButton):
    changed = Signal(str)

    def __init__(self, color: str = "#ffffff"):
        super().__init__()
        self._c = color
        self.setMinimumWidth(84)
        self.clicked.connect(self._pick)
        self._paint()

    def color(self) -> str:
        return self._c

    def set_color(self, c: str) -> None:
        if QColor(c).isValid():
            self._c = QColor(c).name()
            self._paint()

    def _paint(self) -> None:
        fg = "#000" if QColor(self._c).lightness() > 140 else "#fff"
        self.setText("\u202a" + self._c.upper() + "\u202c")      # LTR embedding: '#FFFFFF' must not be mirrored in RTL
        self.setStyleSheet(f"QPushButton {{ background: {self._c}; color: {fg}; border: 1px solid #555; }}")

    def _pick(self) -> None:
        c = QColorDialog.getColor(QColor(self._c), self, tr("انتخاب رنگ"))
        if c.isValid():
            self.set_color(c.name())
            self.changed.emit(self._c)


class LabeledSlider(QWidget):
    changed = Signal(float)

    def __init__(self, lo: float, hi: float, step: float = 1.0, value: float = 0.0, fmt: str = "{:g}"):
        super().__init__()
        self.lo, self.step, self.fmt = lo, step, fmt
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.s = QSlider(Qt.Orientation.Horizontal)
        self.s.setRange(0, int(round((hi - lo) / step)))
        self.val = QLabel()
        self.val.setMinimumWidth(48)
        h.addWidget(self.s, 1)
        h.addWidget(self.val)
        self.set_value(value)
        self.s.valueChanged.connect(self._moved)

    def value(self) -> float:
        return round(self.lo + self.s.value() * self.step, 6)

    def set_value(self, v: float) -> None:
        self.s.blockSignals(True)
        self.s.setValue(int(round((float(v) - self.lo) / self.step)))
        self.s.blockSignals(False)
        self.val.setText(self.fmt.format(self.value()))

    def _moved(self) -> None:
        self.val.setText(self.fmt.format(self.value()))
        self.changed.emit(self.value())


_KEY_NAMES = {Qt.Key.Key_Space: "Space", Qt.Key.Key_Return: "Enter", Qt.Key.Key_Enter: "Enter", Qt.Key.Key_Tab: "Tab",
              Qt.Key.Key_Insert: "Insert", Qt.Key.Key_Delete: "Delete", Qt.Key.Key_Home: "Home", Qt.Key.Key_End: "End",
              Qt.Key.Key_PageUp: "PageUp", Qt.Key.Key_PageDown: "PageDown", Qt.Key.Key_Left: "Left", Qt.Key.Key_Right: "Right",
              Qt.Key.Key_Up: "Up", Qt.Key.Key_Down: "Down", Qt.Key.Key_Pause: "Pause", Qt.Key.Key_Escape: "Esc",
              Qt.Key.Key_Backspace: "Backspace"}


# Physical key positions (X11 / XWayland keycodes) -> the US letter or digit printed there. Used when the active
# keyboard layout is not Latin (for example Persian), so shortcuts can be recorded without switching layouts.
_SCAN_KEYS = {code: ch for start, row in ((10, "1234567890"), (24, "QWERTYUIOP"), (38, "ASDFGHJKL"), (52, "ZXCVBNM"))
              for code, ch in enumerate(row, start)}


def pretty_hotkey(text: str) -> str:
    """Linux users know the Windows key as Super."""
    return text.replace("Win", "Super") if sys.platform.startswith("linux") else text


def key_event_to_text(e: QKeyEvent) -> str | None:
    """Qt key event -> 'Ctrl+Alt+T' (None while only modifiers are held / unsupported key)."""
    k = e.key()
    if k in (Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta, Qt.Key.Key_unknown):
        return None
    mods = e.modifiers()
    parts = []
    for flag, name in ((Qt.KeyboardModifier.ControlModifier, "Ctrl"), (Qt.KeyboardModifier.AltModifier, "Alt"),
                       (Qt.KeyboardModifier.ShiftModifier, "Shift"), (Qt.KeyboardModifier.MetaModifier, "Win")):
        if mods & flag:
            parts.append(name)
    if Qt.Key.Key_F1 <= k <= Qt.Key.Key_F24:
        key = f"F{k - Qt.Key.Key_F1 + 1}"
    elif Qt.Key.Key_A <= k <= Qt.Key.Key_Z or Qt.Key.Key_0 <= k <= Qt.Key.Key_9:
        key = chr(k)
    elif k in _KEY_NAMES:
        key = _KEY_NAMES[k]
    elif 0x20 < k < 0x7F:
        key = chr(k)
    elif sys.platform.startswith("linux") and e.nativeScanCode() in _SCAN_KEYS:
        key = _SCAN_KEYS[e.nativeScanCode()]
    else:
        return None
    return "+".join(parts + [key])


class HotkeyEdit(QLineEdit):
    """Click, then press the combination. Esc clears the capture; invalid combos are refused with a hint."""
    committed = Signal(str)

    def __init__(self, text: str = ""):
        super().__init__(pretty_hotkey(text))
        self.setReadOnly(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setPlaceholderText(tr("کلیک کنید و کلیدها را بزنید"))
        self.setMinimumWidth(150)

    def keyPressEvent(self, e: QKeyEvent) -> None:
        txt = key_event_to_text(e)
        if txt is None:
            return
        try:
            parse_hotkey(txt)
        except ValueError as exc:
            self.setToolTip(str(exc))
            self.setStyleSheet("border-color: #ff7b7b;")
            return
        self.setStyleSheet("")
        self.setToolTip("")
        self.setText(pretty_hotkey(txt))
        self.committed.emit(txt)


def selected_row(table) -> int:
    """Row the user means: the current cell's row, else the first selected row, else -1."""
    row = table.currentRow()
    if row >= 0:
        return row
    sel = table.selectionModel().selectedRows() if table.selectionModel() else []
    return sel[0].row() if sel else -1


def selected_rows(table) -> list[int]:
    rows = {i.row() for i in table.selectedItems()}
    if not rows and table.currentRow() >= 0:
        rows = {table.currentRow()}
    return sorted(rows)


def button_grid(buttons: list, cols: int = 3):
    """Buttons that WRAP onto several rows instead of forcing the window to be wide."""
    from PySide6.QtWidgets import QGridLayout
    g = QGridLayout()
    g.setHorizontalSpacing(8)
    g.setVerticalSpacing(8)
    for i, b in enumerate(buttons):
        g.addWidget(b, i // cols, i % cols)
    for c in range(cols):
        g.setColumnStretch(c, 1)
    return g


def compact_combos(root: QWidget) -> None:
    """Combo boxes must not demand the width of their longest entry."""
    from PySide6.QtWidgets import QComboBox
    for c in root.findChildren(QComboBox):
        c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        c.setMinimumContentsLength(10)
        c.setMinimumWidth(120)                      # editable combos otherwise take the width of their placeholder text


class PreviewLabel(QLabel):
    """Shows a pixmap scaled to the available width (keeps aspect), never forcing the page wider."""

    def __init__(self):
        super().__init__()
        self._pm = None
        self.setMinimumWidth(160)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def set_source(self, pm) -> None:
        self._pm = pm
        self._apply()

    def pixmap_source(self):
        return self._pm

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._apply()

    def _apply(self) -> None:
        if self._pm is not None and self.width() > 20:
            scaled = self._pm.scaledToWidth(min(self.width(), self._pm.width()), Qt.TransformationMode.SmoothTransformation)
            self.setFixedHeight(scaled.height())
            super().setPixmap(scaled)


class WheelGuard(QObject):
    """Mouse-wheel must only SCROLL THE PAGE. Combo boxes, spin boxes and sliders never change value from the wheel
    (they still change with clicks, drags and the keyboard when focused)."""

    def eventFilter(self, obj, ev) -> bool:
        if ev.type() == QEvent.Type.Wheel and isinstance(obj, (QComboBox, QAbstractSpinBox, QSlider)):
            area = obj.parentWidget()
            while area is not None and not isinstance(area, QAbstractScrollArea):
                area = area.parentWidget()
            if area is not None:
                QApplication.sendEvent(area.viewport(), ev)            # hand the wheel to the page
            ev.accept()
            return True
        return False


_guard: WheelGuard | None = None


def install_wheel_guard(app: QApplication) -> WheelGuard:
    global _guard
    if _guard is None:
        _guard = WheelGuard(app)
        app.installEventFilter(_guard)
    return _guard


# ---- confirmation dialogs (module-level so tests can replace them) -------------------------------------------------------
def confirm(parent, title: str, text: str, yes_text: str = tr("بله"), no_text: str = tr("انصراف"), danger: bool = True) -> bool:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning if danger else QMessageBox.Icon.Question)
    box.setWindowTitle(title)
    box.setText(text)
    box.setLayoutDirection(Qt.LayoutDirection.RightToLeft if i18n.rtl() else Qt.LayoutDirection.LeftToRight)
    yes = box.addButton(yes_text, QMessageBox.ButtonRole.DestructiveRole if danger else QMessageBox.ButtonRole.AcceptRole)
    no = box.addButton(no_text, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(no)                                     # Enter never confirms a destructive action
    box.exec()
    return box.clickedButton() is yes


def choose(parent, title: str, text: str, options: list[str], cancel_text: str = tr("انصراف")) -> int | None:
    """Several actions + cancel. Returns the index of the chosen option or None."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(title)
    box.setText(text)
    box.setLayoutDirection(Qt.LayoutDirection.RightToLeft if i18n.rtl() else Qt.LayoutDirection.LeftToRight)
    btns = [box.addButton(o, QMessageBox.ButtonRole.DestructiveRole) for o in options]
    cancel = box.addButton(cancel_text, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.exec()
    clicked = box.clickedButton()
    return btns.index(clicked) if clicked in btns else None


def logo_pixmap(path, size: int) -> QPixmap:
    """The logo at ``size`` logical pixels, rendered with as many real pixels as the screen scaling needs."""
    screen = QApplication.primaryScreen()
    ratio = max(2.0, screen.devicePixelRatio() if screen else 1.0)
    pm = QPixmap(str(path)).scaled(round(size * ratio), round(size * ratio), Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
    pm.setDevicePixelRatio(ratio)
    return pm


def side_button(btn: QPushButton) -> QPushButton:
    """A small action button next to a field: keeps its natural width so the field gets the space."""
    btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    return btn


def wide_field(w: QWidget) -> QWidget:
    w.setSizePolicy(QSizePolicy.Policy.Expanding, w.sizePolicy().verticalPolicy())
    return w
