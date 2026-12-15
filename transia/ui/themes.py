"""Colour themes: built-in dark / light / coloured ones, and themes the user makes.

A theme is a dictionary of colour *tokens* (page, card, text, accent, ...). A user theme only stores four colours
(page, card, text, accent); the rest is derived from them, so a custom theme always looks consistent.
"""
from __future__ import annotations

import re
import tempfile
from pathlib import Path

from ..i18n import tr

BASE_KEYS = ("bg", "card", "text", "accent")
DEFAULT = "dark"
CUSTOM_PREFIX = "custom:"

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


# ---------------------------------------------------------------------------------------------------- colour maths
def _rgb(c: str) -> tuple[int, int, int]:
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def _hex(r: float, g: float, b: float) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v))) for v in (r, g, b))


def mix(a: str, b: str, t: float) -> str:
    """``t`` = 0 gives ``a``, 1 gives ``b``."""
    (r1, g1, b1), (r2, g2, b2) = _rgb(a), _rgb(b)
    return _hex(r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t)


def luminance(c: str) -> float:
    def lin(v: int) -> float:
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in _rgb(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def is_dark(c: str) -> bool:
    return luminance(c) < 0.4


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio, 1 (identical) to 21 (black on white)."""
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def valid_color(c) -> bool:
    return isinstance(c, str) and bool(_HEX.match(c))


# ---------------------------------------------------------------------------------------------------- tokens
def derive(bg: str, card: str, text: str, accent: str) -> dict[str, str]:
    """All colours the interface needs, made from the four a person chooses."""
    dark = is_dark(bg)
    black, white = ("#000000", "#ffffff")
    return {
        "dark": dark,
        "bg": bg, "card": card, "text": text, "accent": accent,
        "side": mix(bg, black if dark else text, 0.25 if dark else 0.05),
        "card_border": mix(card, text, 0.12),
        "input": mix(bg, black, 0.18) if dark else mix(card, white, 0.6),
        "input_border": mix(bg, text, 0.2 if dark else 0.28),
        "button": mix(card, text, 0.1),
        "button_border": mix(card, text, 0.18),
        "button_hover": mix(card, text, 0.2),
        "select": mix(bg, accent, 0.4 if dark else 0.3),
        "hover": mix(mix(bg, black if dark else text, 0.25 if dark else 0.05), accent, 0.16 if dark else 0.2),   # an item under the mouse
        "muted": mix(text, bg, 0.42),
        "disabled": mix(text, bg, 0.65),
        "accent_hover": mix(accent, white if dark else black, 0.25),
        "on_accent": max(("#06121a", "#ffffff"), key=lambda c: contrast(c, accent)),
        "scroll": mix(bg, text, 0.3),
        "ok": "#7ee8a6" if dark else "#177a45",
        "warn": "#ffc266" if dark else "#a35a00",
        "bad": "#ff8a8a" if dark else "#c0322b",
        "danger_bg": mix(card, "#ff4d4d", 0.22), "danger_border": mix(card, "#ff4d4d", 0.4),
    }


# the original look, kept exactly (the default must not change)
_DARK = derive("#11141b", "#181d28", "#e8ecf3", "#4fd1ff")
_DARK.update({"hover": "#161c28", "side": "#0c0f15", "card_border": "#232b3b", "input": "#0f131b", "input_border": "#2a3347", "button": "#222b3d",
              "button_border": "#2c374d", "button_hover": "#2a3550", "select": "#25456a", "muted": "#8892a6", "disabled": "#5d667a",
              "accent_hover": "#7ddfff", "on_accent": "#04202b", "scroll": "#4a5775", "danger_bg": "#3a1e26", "danger_border": "#5a2a36"})

# key -> (Persian name, English name, colours). Names go through tr() in ``label``.
_BUILTIN: dict[str, tuple[str, dict]] = {
    "dark": (tr("تیره (پیش‌فرض)"), _DARK),
    "light": (tr("روشن"), derive("#f3f5f9", "#ffffff", "#1c2230", "#1a6fd0")),
    "midnight": (tr("نیمه‌شب (سیاه خالص)"), derive("#000000", "#0b0b10", "#e8e8ee", "#4fd1ff")),
    "ocean": (tr("اقیانوس (تیره)"), derive("#0d1b24", "#12262f", "#e3f1f5", "#2dd4bf")),
    "forest": (tr("جنگل (تیره)"), derive("#101a14", "#16241b", "#e6f0e8", "#6fcf7f")),
    "purple": (tr("بنفش (تیره)"), derive("#16121f", "#1e1830", "#ece8f6", "#b48cff")),
    "rose": (tr("گل‌سرخ (تیره)"), derive("#1d1318", "#281a21", "#f6e9ee", "#ff7aa8")),
    "amber": (tr("کهربایی (تیره)"), derive("#1c1710", "#271f14", "#f5ecdc", "#ffb347")),
    "sky": (tr("آبی آسمانی (روشن)"), derive("#eaf2fb", "#ffffff", "#14283d", "#1976d2")),
    "mint": (tr("نعنایی (روشن)"), derive("#eaf6f0", "#ffffff", "#15302a", "#11936b")),
    "paper": (tr("کاغذی (روشن)"), derive("#f7f1e6", "#fffaf0", "#3a2f22", "#a85a14")),
    "blush": (tr("صورتی (روشن)"), derive("#fbeff3", "#ffffff", "#3a1f2b", "#d6336c")),
}


def builtin_keys() -> list[str]:
    return list(_BUILTIN)


def custom_themes(settings) -> dict[str, dict]:
    raw = settings.get("theme.custom", {}) or {}
    return {n: c for n, c in raw.items() if isinstance(c, dict) and all(valid_color(c.get(k)) for k in BASE_KEYS)}


def choices(settings) -> list[tuple[str, str]]:
    """(key, label) for the drop-down: built-in themes first, then the person's own."""
    out = [(k, v[0]) for k, v in _BUILTIN.items()]
    out += [(CUSTOM_PREFIX + n, "★ " + n) for n in custom_themes(settings)]
    return out


def resolve(key: str, settings=None) -> dict:
    """Tokens for a theme key; an unknown or broken one falls back to the default theme."""
    if key in _BUILTIN:
        return _BUILTIN[key][1]
    if key.startswith(CUSTOM_PREFIX) and settings is not None:
        c = custom_themes(settings).get(key[len(CUSTOM_PREFIX):])
        if c:
            return derive(*(c[k] for k in BASE_KEYS))
    return _BUILTIN[DEFAULT][1]


def current(settings) -> dict:
    return resolve(str(settings.get("theme.name", DEFAULT)), settings)


# the colours the rest of the interface asks for by name (status text and similar), kept current by ``apply``
_active: dict = _DARK
ZOOM_MIN, ZOOM_MAX, ZOOM_STEP = 70, 200, 10
_zoom = 1.0                      # the program's size factor, like a browser's zoom: 1.0 = 100%


def zoom_percent(settings) -> int:
    try:
        v = int(settings.get("theme.zoom", 100))
    except (TypeError, ValueError):
        v = 100
    return max(ZOOM_MIN, min(ZOOM_MAX, v))


def px(n: int) -> int:
    """A size in pixels at the current zoom (for widgets whose size is set in code)."""
    return max(1, round(n * _zoom))


def color(token: str) -> str:
    return _active[token]


# ---------------------------------------------------------------------------------------------------- Qt side
def _tinted_icons(t: dict) -> str:
    """The small plus / minus / arrow pictures, drawn in the theme's text colour (the shipped ones are for dark themes)."""
    from PySide6.QtGui import QColor, QImage, QPainter

    src = Path(__file__).resolve().parent.parent / "assets" / "icons"
    out = Path(tempfile.gettempdir()) / f"transia-icons-{t['text'][1:]}-{t['accent'][1:]}"
    out.mkdir(parents=True, exist_ok=True)
    for png in src.glob("*.png"):
        target = out / png.name
        if target.exists():
            continue
        img = QImage(str(png)).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        p = QPainter(img)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        p.fillRect(img.rect(), QColor(t["accent"] if png.stem.endswith("hover") else t["text"]))
        p.end()
        img.save(str(target))
    return out.as_posix()


def build_qss(t: dict, rtl: bool, icons: str, zoom: float = 1.0) -> str:
    sheet = f"""
* {{ font-family: 'Vazirmatn'; font-size: 13px; color: {t['text']}; }}
QMainWindow, QDialog {{ background: {t['bg']}; }}
QWidget#page {{ background: {t['bg']}; }}
QScrollArea {{ background: {t['bg']}; border: none; }}
QScrollArea > QWidget > QWidget {{ background: {t['bg']}; }}
QWidget#side {{ background: {t['side']}; }}
QListWidget#nav {{ background: {t['side']}; border: none; padding: 8px; outline: 0; min-width: 168px; max-width: 168px; }}
QListWidget#nav::item {{ padding: 8px 12px; border-radius: 9px; margin: 1px 0; color: {t['muted']}; }}
QListWidget#nav::item:selected {{ background: {t['card']}; color: {t['accent']}; }}
QListWidget#nav::item:hover {{ background: {t['hover']}; }}
QListWidget#nav::item:selected:hover {{ background: {t['card']}; }}
QFrame#card {{ background: {t['card']}; border: 1px solid {t['card_border']}; border-radius: 12px; }}
QLabel#h1 {{ font-size: 20px; font-weight: 700; }}
QLabel#h2 {{ font-size: 14px; font-weight: 700; color: {t['accent']}; }}
QLabel#muted {{ color: {t['muted']}; }}
QLabel#warn {{ color: {t['warn']}; }}
QStatusBar {{ background: {t['side']}; }}
QStatusBar QLabel {{ color: {t['muted']}; }}
QPushButton {{ background: {t['button']}; border: 1px solid {t['button_border']}; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ background: {t['button_hover']}; }}
QPushButton:disabled {{ color: {t['disabled']}; background: {t['card']}; }}
QPushButton#primary {{ background: {t['accent']}; color: {t['on_accent']}; border: none; font-weight: 700; padding: 10px 22px; }}
QPushButton#primary:hover {{ background: {t['accent_hover']}; }}
QPushButton#danger {{ background: {t['danger_bg']}; border-color: {t['danger_border']}; }}
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTableWidget, QListWidget#plain {{
    background: {t['input']}; border: 1px solid {t['input_border']}; border-radius: 8px; padding: 6px 8px; selection-background-color: {t['select']}; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border-color: {t['accent']}; }}
QComboBox QAbstractItemView {{ background: {t['input']}; border: 1px solid {t['input_border']}; selection-background-color: {t['select']}; outline: 0; }}
QComboBox QAbstractItemView::item:hover, QListWidget#plain::item:hover {{ background: {t['hover']}; }}
QComboBoxPrivateContainer {{ background: {t['input']}; border: none; padding: 0; margin: 0; }}
QMenu {{ background: {t['input']}; border: 1px solid {t['input_border']}; padding: 4px; }}
QMenu::item {{ padding: 6px 22px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t['select']}; }}
QTableWidget::item:hover {{ background: {t['hover']}; }}
QMenu::separator {{ height: 1px; background: {t['input_border']}; margin: 4px 6px; }}
QToolTip {{ background: {t['input']}; color: {t['text']}; border: 1px solid {t['input_border']}; padding: 4px; }}
QHeaderView::section {{ background: {t['card']}; border: none; padding: 6px; color: {t['muted']}; }}
QTableWidget {{ gridline-color: {t['card_border']}; }}
QSpinBox, QDoubleSpinBox {{ padding-left: 34px; padding-right: 34px; min-height: 22px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: center right; width: 30px; height: 28px;
    background: {t['button']}; border: 1px solid {t['button_border']}; border-radius: 6px; margin: 2px; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: center left; width: 30px; height: 28px;
    background: {t['button']}; border: 1px solid {t['button_border']}; border-radius: 6px; margin: 2px; }}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{ background: {t['button_hover']}; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({icons}/plus.png); width: 14px; height: 14px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({icons}/minus.png); width: 14px; height: 14px; }}
QSpinBox::up-arrow:hover, QDoubleSpinBox::up-arrow:hover {{ image: url({icons}/plus-hover.png); }}
QSpinBox::down-arrow:hover, QDoubleSpinBox::down-arrow:hover {{ image: url({icons}/minus-hover.png); }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center {"left" if rtl else "right"}; width: 30px; border: none; }}
QComboBox::down-arrow {{ image: url({icons}/chevron-down.png); width: 14px; height: 14px; }}
QSlider::groove:horizontal {{ height: 5px; background: {t['input_border']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {t['accent']}; width: 16px; margin: -6px 0; border-radius: 8px; }}
QSlider::sub-page:horizontal {{ background: {t['accent']}; border-radius: 2px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {t['muted']}; background: {t['input']}; }}
QCheckBox::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; }}
QScrollBar:vertical {{ background: {t['side']}; width: 13px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {t['scroll']}; border-radius: 5px; min-height: 36px; margin: 2px; }}
QScrollBar::handle:vertical:disabled {{ background: transparent; }}
QScrollBar::handle:vertical:hover {{ background: {t['accent']}; }}
QScrollBar:horizontal {{ background: {t['side']}; height: 13px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {t['scroll']}; border-radius: 5px; min-width: 36px; margin: 2px; }}
QScrollBar::handle:horizontal:hover {{ background: {t['accent']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""
    if zoom == 1.0:
        return sheet
    return re.sub(r"(\d+)px", lambda m: f"{max(1, round(int(m.group(1)) * zoom))}px", sheet)      # every size grows or shrinks together


def build_palette(t: dict):
    """Popups, menus and native dialogs take these colours; without them they keep the system defaults."""
    from PySide6.QtGui import QColor, QPalette

    pal = QPalette()
    dark = t["dark"]
    for role, colour in (("Window", t["bg"]), ("Base", t["input"]), ("AlternateBase", t["card"]), ("Button", t["button"]),
                         ("Text", t["text"]), ("WindowText", t["text"]), ("ButtonText", t["text"]), ("ToolTipBase", t["input"]),
                         ("ToolTipText", t["text"]), ("Highlight", t["select"]), ("HighlightedText", t["text"]),
                         ("Light", t["input_border"]), ("Midlight", t["button"]), ("Mid", t["card"]), ("Dark", t["side"]),
                         ("Shadow", "#05070a" if dark else "#9aa3b5"), ("PlaceholderText", t["muted"]), ("Link", t["accent"])):
        pal.setColor(getattr(QPalette.ColorRole, role), QColor(colour))
    for role in ("Text", "WindowText", "ButtonText"):
        pal.setColor(QPalette.ColorGroup.Disabled, getattr(QPalette.ColorRole, role), QColor(t["disabled"]))
    return pal


def apply(app, settings=None) -> dict:
    """Paint the whole application in the chosen theme (also used live, when the choice changes)."""
    global _zoom
    _zoom = zoom_percent(settings) / 100 if settings is not None else 1.0
    return apply_tokens(app, current(settings) if settings is not None else _DARK)


def apply_tokens(app, t: dict) -> dict:
    """Paint with explicit colours (a theme being designed is shown this way before it is saved)."""
    global _active
    from .. import i18n

    _active = t
    app.setStyle("Fusion")                   # same look on every desktop; the system style would ignore parts of the sheet
    app.setPalette(build_palette(t))
    app.setStyleSheet(build_qss(t, i18n.rtl(), _tinted_icons(t), _zoom))
    font = app.font()
    font.setPointSizeF(10 * _zoom)
    app.setFont(font)
    return t
