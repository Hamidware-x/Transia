"""The interface language: Persian (the source texts, right to left) or English (``locale/en.json``).

Every text shown to the user is written in Persian and wrapped in ``tr()``. The language is chosen once, before the
interface modules are imported (many texts are module constants), so changing it restarts the application.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

LANGUAGES = {"fa": "فارسی", "en": "English"}
_EN: dict[str, str] = json.loads((Path(__file__).with_name("locale") / "en.json").read_text(encoding="utf-8"))
_lang = "fa"
restart_requested = False
# the first thing in a line that decides its direction: a letter, or a value that will be filled in
_FIRST = re.compile(r"[A-Za-z{]|[؀-ۿ]")
_RLM = "‏"


def set_language(code: str) -> None:
    global _lang
    _lang = code if code in LANGUAGES else "fa"


def load(data_dir: str | Path) -> str:
    """Read the saved choice directly (the settings object is created much later)."""
    try:
        saved = json.loads((Path(data_dir) / "settings.json").read_text(encoding="utf-8"))["general"]["ui_lang"]
    except (OSError, ValueError, KeyError, TypeError):
        saved = "fa"
    set_language(str(saved))
    return _lang


def language() -> str:
    return _lang


def rtl() -> bool:
    return _lang == "fa"


def _keep_rtl(line: str) -> str:
    """Qt guesses a line's direction from its first letter; a Persian sentence starting with "Google" would be
    laid out left to right. A right-to-left mark in front prevents that."""
    first = _FIRST.search(line)
    if first and not "؀" <= first.group() <= "ۿ" and re.search(r"[؀-ۿ]", line):
        return _RLM + line
    return line


def tr(text: str) -> str:
    if _lang == "en":
        return _EN.get(text, text)
    return "\n".join(map(_keep_rtl, text.split("\n")))
