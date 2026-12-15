"""Global shortcuts through the GlobalShortcuts portal (GNOME 48+, KDE Plasma). Where the desktop does not offer it
(older RHEL), the user binds ``transia --action NAME`` in the system keyboard settings instead."""
from __future__ import annotations

import queue
import re
import threading
from typing import Callable

from ..i18n import tr
from ..core.hotkeys import MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, Hotkey, find_conflicts, parse_hotkey
from . import APP_ID, helper

DESCRIPTIONS = {"toggle_live": "Transia: start/stop live translation", "select_region": "Transia: select a region",
                "translate_once": "Transia: translate once", "toggle_overlay": "Transia: show/hide translation",
                "pause": "Transia: pause/resume", "open_settings": "Transia: open window",
                "stop_speech": "Transia: stop speaking", "toggle_listen": "Transia: start/stop live movie subtitles",
                "copy_text": "Transia: copy text from the screen"}
# Combinations the desktop or nearly every program already uses. Warned about, not refused.
_SYSTEM_KEYS = {
    "Ctrl+Alt+T": tr("باز کردن ترمینال"), "Ctrl+Alt+Delete": tr("خروج از سیستم"), "Ctrl+Alt+L": tr("قفل صفحه (KDE)"),
    "Alt+F4": tr("بستن پنجره"), "Alt+Tab": tr("جابه‌جایی بین پنجره‌ها"), "Alt+F2": tr("اجرای فرمان"), "Alt+Space": tr("منوی پنجره / KRunner"),
    "Win+L": tr("قفل صفحه"), "Win+D": tr("نمایش دسکتاپ"), "Win+A": tr("فهرست برنامه‌ها (GNOME)"), "Win+V": tr("اعلان‌ها / کلیپ‌بورد"),
    "Win+E": tr("مدیر فایل"), "Win+S": tr("پنل تنظیمات سریع (GNOME)"), "Win+H": tr("کوچک‌کردن پنجره (GNOME)"), "Win+Tab": tr("نمای کلی"),
    "Alt+Win+S": tr("صفحه‌خوان (GNOME)"), "Alt+Win+K": tr("تغییر چیدمان کیبورد (KDE)"), "Alt+Win+L": tr("چیدمان قبلی کیبورد (KDE)"),
    "Alt+Win+P": tr("تمرکز روی پنل (KDE)"), "Alt+Win+R": tr("ضبط صفحه (KDE)"),
    "Ctrl+C": tr("کپی"), "Ctrl+V": tr("چسباندن"), "Ctrl+X": tr("برش"), "Ctrl+Z": tr("واگرد"), "Ctrl+A": tr("انتخاب همه"), "Ctrl+S": tr("ذخیره"),
    "Ctrl+W": tr("بستن زبانه"), "Ctrl+Q": tr("خروج از برنامه"), "Ctrl+F": tr("جستجو"), "Ctrl+T": tr("زبانه‌ی جدید"),
}


def system_conflict(text: str) -> str:
    """What this combination already does on a usual Linux desktop ('' = nothing known)."""
    try:
        hk = parse_hotkey(text)
    except ValueError:
        return ""
    if hk.mods == MOD_SHIFT and not hk.text.rsplit("+", 1)[-1].startswith("F"):
        return tr("تایپ معمولی (Shift به‌تنهایی)")
    return _SYSTEM_KEYS.get(hk.text, "")
_KEYSYMS = {"Space": "space", "Enter": "Return", "Esc": "Escape", "Tab": "Tab", "Backspace": "BackSpace", "Insert": "Insert",
            "Delete": "Delete", "Home": "Home", "End": "End", "PageUp": "Page_Up", "PageDown": "Page_Down", "Left": "Left",
            "Up": "Up", "Right": "Right", "Down": "Down", "Pause": "Pause", "PrintScreen": "Print", "ScrollLock": "Scroll_Lock",
            "`": "grave", "-": "minus", "=": "equal", "[": "bracketleft", "]": "bracketright", "\\": "backslash",
            ";": "semicolon", "'": "apostrophe", ",": "comma", ".": "period", "/": "slash"}


def xdg_trigger(hk: Hotkey) -> str:
    """'Ctrl+Alt+T' -> 'CTRL+ALT+t' (the XDG shortcuts format)."""
    mods = [n for m, n in ((MOD_CONTROL, "CTRL"), (MOD_ALT, "ALT"), (MOD_SHIFT, "SHIFT"), (MOD_WIN, "LOGO")) if hk.mods & m]
    key = hk.text.rsplit("+", 1)[-1]
    if len(key) == 1 and key.isalnum():
        key = key.lower()
    elif key.startswith("Num") and key[3:].isdigit():
        key = "KP_" + key[3:]
    else:
        key = _KEYSYMS.get(key, key)
    return "+".join(mods + [key])


class PortalHotkeys:
    def __init__(self, dispatch: Callable[[str], None], command: list[str] | None = None, wait: float = 2.0):
        self._dispatch, self._command, self._wait = dispatch, command, wait
        self._proc = None
        self._applied: dict | None = None
        self.last_status: dict[str, str] = {}

    def stop(self) -> None:
        proc, self._proc, self._applied = self._proc, None, None
        helper.stop(proc)

    def set_bindings(self, bindings: dict[str, str]) -> dict[str, str]:
        status, valid = {}, {}
        for action, text in bindings.items():
            try:
                valid[action] = parse_hotkey(text)
            except ValueError as exc:
                status[action] = f"invalid: {exc}"
        clashes = find_conflicts({a: h.text for a, h in valid.items()})
        for a in clashes:
            status[a] = "conflict: " + ", ".join(clashes[a])
            valid.pop(a, None)
        self.stop()
        # The desktop remembers the keys it gave to an id and ignores a new suggestion for it; an id that contains
        # the keys makes a change in our settings actually take effect.
        ids = {a: f"{a}.{re.sub(r'[^A-Za-z0-9]', '_', xdg_trigger(h))}" for a, h in valid.items()}
        wanted = [[ids[a], DESCRIPTIONS.get(a, a), xdg_trigger(h)] for a, h in valid.items()]
        first: queue.Queue = queue.Queue()
        try:
            self._proc = helper.spawn("shortcuts", {"shortcuts": wanted, "app_id": APP_ID}, self._command)
            threading.Thread(target=self._read, args=(self._proc, first), name="transia-shortcuts", daemon=True).start()
            msg = first.get(timeout=self._wait)
        except queue.Empty:
            msg = {"type": "pending"}
        except OSError as exc:
            msg = {"type": "error", "error": str(exc)}
        for a in valid:
            if msg.get("type") == "bound":
                status[a] = "ok" if ids[a] in msg.get("ids", []) else tr("ثبت نشد؛ در تنظیمات سیستم آن را فعال کنید.")
            elif msg.get("type") == "pending":
                status[a] = tr("اگر سیستم پنجره‌ای باز کرد، تأییدش کنید.")
            else:
                status[a] = tr('دستی: در تنظیمات کیبورد سیستم فرمان «transia --action {0}» را تعریف کنید.').format(a)
        self.last_status = status
        return status

    def _read(self, proc, first: queue.Queue) -> None:
        while True:
            msg = helper.read_message(proc)
            if msg is None:
                first.put({"type": "error", "error": "closed"})
                return
            if msg.get("type") == "activated":
                if proc is self._proc:
                    self._dispatch(str(msg.get("id", "")).split(".", 1)[0])
            else:
                first.put(msg)
