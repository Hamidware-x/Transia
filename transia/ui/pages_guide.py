"""The user guide, one card per chapter. The text is ``guide/<language>.md``, the pictures ``assets/guide/<language>/``."""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QPushButton, QScrollArea

from .. import i18n
from ..i18n import tr
from .kit import Card, Page, PreviewLabel, button_grid, label

ROOT = Path(__file__).resolve().parent.parent


def parse(text: str, platform: str | None = None) -> list[tuple[str, list[tuple[str, str]]]]:
    """[(chapter title, [(kind, text)])] from the small subset of Markdown the guide uses.
    A line starting with ``@linux `` or ``@win `` is kept only on that system (the prefix is removed)."""
    chapters: list = []
    mine = "win" if (platform or sys.platform) == "win32" else "linux"
    for line in text.splitlines():
        line = line.rstrip()
        if line.startswith(("@linux ", "@win ")):
            tag, _, line = line.partition(" ")
            if tag[1:] != mine:
                continue
        if not line:
            continue
        if line.startswith("# "):
            chapters.append((line[2:], []))
        elif line.startswith("## "):
            chapters[-1][1].append(("head", line[3:]))
        elif line.startswith("!["):
            chapters[-1][1].append(("image", line[2:line.index("]")]))
        elif line.startswith("> "):
            chapters[-1][1].append(("tip", line[2:]))
        elif line.startswith("- "):
            chapters[-1][1].append(("text", "•  " + line[2:]))
        else:
            chapters[-1][1].append(("text", line))
    return chapters


def rich(text: str) -> str:
    body = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(text, quote=False))
    return f"<div dir='{'rtl' if i18n.rtl() else 'ltr'}'>{body}</div>"


class GuidePage(Page):
    def __init__(self, app):
        super().__init__(tr("راهنمای استفاده"), tr("همه‌ی بخش‌های برنامه به زبان ساده. برای رفتن به هر بخش روی نام آن بزنید."))
        chapters = parse((ROOT / "guide" / f"{i18n.language()}.md").read_text(encoding="utf-8"))
        toc = Card(tr("فهرست"))
        buttons = [QPushButton(title) for title, _ in chapters]
        toc.add(button_grid(buttons, 2))
        self.body.addWidget(toc)
        self.chapters: list[Card] = []
        for (title, blocks), button in zip(chapters, buttons):
            card = Card(title)
            for kind, text in blocks:
                if kind == "image":
                    pm = QPixmap(str(ROOT / "assets" / "guide" / i18n.language() / f"{text}.png"))
                    if not pm.isNull():
                        picture = PreviewLabel()
                        picture.set_source(pm)
                        card.add(picture)
                else:
                    lab = label(rich(text), "warn" if kind == "tip" else "h2" if kind == "head" else "", True)
                    card.add(lab)
            button.clicked.connect(lambda _=False, c=card: self.go_to(c))
            self.body.addWidget(card)
            self.chapters.append(card)

    def go_to(self, card: Card) -> None:
        area = self.parentWidget()
        while area is not None and not isinstance(area, QScrollArea):
            area = area.parentWidget()
        if area is not None:
            QTimer.singleShot(0, lambda: area.verticalScrollBar().setValue(card.y()))
