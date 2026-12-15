"""Persistent settings: atomic writes, defaults deep-merge, corruption-safe load."""
from __future__ import annotations

import copy
import json
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

SETTINGS_VERSION = 2

_WINDOWS_HOTKEYS = {
    "toggle_live": "Ctrl+Alt+T", "select_region": "Ctrl+Alt+R", "translate_once": "Ctrl+Alt+O",
    "toggle_overlay": "Ctrl+Alt+H", "pause": "Ctrl+Alt+P", "open_settings": "Ctrl+Alt+S",
    "stop_speech": "Ctrl+Alt+X", "toggle_listen": "Ctrl+Alt+A", "copy_text": "Ctrl+Alt+C",
}
# Linux desktops use Ctrl+Alt+... themselves (Ctrl+Alt+T opens a terminal), so the defaults there use the Super key.
_LINUX_HOTKEYS = {
    "toggle_live": "Alt+Win+T", "select_region": "Alt+Win+E", "translate_once": "Alt+Win+O",
    "toggle_overlay": "Alt+Win+H", "pause": "Alt+Win+W", "open_settings": "Alt+Win+G",
    "stop_speech": "Alt+Win+X", "toggle_listen": "Alt+Win+A", "copy_text": "Alt+Win+C",
}

DEFAULTS: dict[str, Any] = {
    "version": SETTINGS_VERSION,
    "general": {"src_lang": "en", "tgt_lang": "fa", "game": "", "offline_only": False,
                "engine": "gemini", "start_translating": False, "minimize_to_tray": True,
                "once_auto_confirm": True, "ui_lang": "fa", "tm_no_save": False},
    "ocr": {"poll_ms": 120, "min_gap_ms": 150, "text_diff": 3, "min_letters": 3,
            "provider": "auto", "provider_cache": {}, "threads": 0},
    "capture": {"mode": "auto", "window_title": "", "window_exe": ""},
    "overlay": {"exclude_from_capture": True, "output": "overlay"},     # "overlay" (on the game) | "window"
    "engines": {
        "google_cloud": {},
        "google_free": {"enabled": False, "max_concurrent": 2, "min_interval_ms": 60},
        "yandex_free": {"enabled": False, "max_concurrent": 2, "min_interval_ms": 60},
        "microsoft_free": {"enabled": False, "max_concurrent": 2, "min_interval_ms": 60},
        "gemini": {"model": "gemini-flash-latest", "send_temperature": False, "temperature": 0.3, "thinking": "auto", "params": {}},
        "openai": {"model": "", "params": {}},
        "local_ai": {"base_url": "http://localhost:11434/v1", "model": "", "json_mode": True, "params": {}},
    },
    "style": {                      # subtitle appearance (live-applied by the overlay)
        "font": "Vazirmatn", "size": 28, "weight": 600, "line_spacing": 1.55, "align": "center",
        "text_color": "#ffffff", "position": "cover", "auto_scale": True,
        "box": "region", "offset_x": 0, "offset_y": 0,
        "background": {"enabled": False, "color": "#000000", "opacity": 0.55},
        "outline": {"enabled": True, "color": "#000000", "width": 3, "opacity": 1.0},
    },
    "speakers": {"enabled": True, "colors": {}, "detect_separator": True},
    "profiles": [], "profile_data": {},
    "hotkeys": dict(_LINUX_HOTKEYS if sys.platform.startswith("linux") else _WINDOWS_HOTKEYS),
    "display": {"hold_ms": 700, "once_seconds": 6, "once_until_click": False},
    "theme": {"name": "dark", "custom": {}, "zoom": 100},        # zoom in percent
    "copy_ocr": {"method": "auto", "languages": "fas+eng", "auto_copy": True, "show_window": True},
    "regions": [],
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k not in ("colors", "params"):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _migrate(raw: dict) -> dict:
    """Settings written before version 2 carry the Windows default shortcuts; on Linux replace the untouched ones."""
    if int(raw.get("version", 1) or 1) >= SETTINGS_VERSION:
        return raw
    raw = dict(raw, version=SETTINGS_VERSION)
    keys = raw.get("hotkeys")
    if sys.platform.startswith("linux") and isinstance(keys, dict):
        raw["hotkeys"] = {a: (DEFAULTS["hotkeys"][a] if _WINDOWS_HOTKEYS.get(a) == k else k) for a, k in keys.items()}
    return raw


class Settings:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self._listeners: list[Callable[[str], None]] = []
        self.data = self._load()

    def _load(self) -> dict:
        if not self.path.is_file():
            return copy.deepcopy(DEFAULTS)
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("root is not an object")
            return _merge(DEFAULTS, _migrate(raw))
        except (OSError, ValueError):
            self.path.replace(self.path.with_suffix(f".corrupt-{int(time.time())}"))
            return copy.deepcopy(DEFAULTS)

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, dotted: str, value: Any, *, save: bool = True) -> None:
        with self._lock:
            parts = dotted.split(".")
            node = self.data
            for part in parts[:-1]:
                node = node.setdefault(part, {})
            node[parts[-1]] = value
            if save:
                self.save()
        for cb in list(self._listeners):                  # live-apply (overlay, hotkeys, ...)
            cb(dotted)

    def on_change(self, callback: Callable[[str], None]) -> None:
        self._listeners.append(callback)

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.path)
