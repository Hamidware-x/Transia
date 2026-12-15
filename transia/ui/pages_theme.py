"""The "Look of the program" card in General settings: the theme, and the person's own themes."""
from __future__ import annotations

from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit, QPushButton

from ..i18n import tr
from . import themes
from .kit import Card, ColorButton, button_grid, confirm, label

MAX_NAME = 30


class ThemeCard(Card):
    def __init__(self, app):
        super().__init__(tr("ظاهر برنامه"), tr("رنگ‌بندی پنجره‌های برنامه. زیرنویس روی صفحه از «ظاهر زیرنویس» تنظیم می‌شود."))
        self.app, self.st = app, app.settings

        self.combo = QComboBox()
        self.combo.activated.connect(self._chosen)
        self.row(tr("تم"), self.combo)

        self.add(label(tr("ساخت تم دلخواه"), "h2"))
        self.add(label(tr("چهار رنگ را انتخاب کنید؛ بقیه‌ی رنگ‌ها خودکار ساخته می‌شوند. هر تغییر همان لحظه نشان داده می‌شود و تا «ذخیره» نزنید ماندگار نیست."), "muted", True))
        self.name = QLineEdit()
        self.name.setMaxLength(MAX_NAME)
        self.name.setPlaceholderText(tr("نام تم"))
        self.row(tr("نام تم"), self.name)
        self.pickers: dict[str, ColorButton] = {}
        for key, text in (("bg", tr("پس‌زمینه")), ("card", tr("کارت‌ها")), ("text", tr("متن")), ("accent", tr("رنگ تأکید"))):
            b = ColorButton(themes.current(self.st)[key])
            b.changed.connect(lambda _c: self._preview())
            self.pickers[key] = b
            self.row(text, b, stretch_last=False)
        self.note = label("", "muted", True)
        self.add(self.note)
        b_from, b_save, b_del = QPushButton(tr("شروع از تم فعلی")), QPushButton(tr("ذخیره و اعمال")), QPushButton(tr("حذف تم دلخواه"))
        b_save.setObjectName("primary")
        b_from.clicked.connect(self._from_current)
        b_save.clicked.connect(self._save)
        b_del.clicked.connect(self._delete)
        self.add(button_grid([b_from, b_save, b_del], 3))
        self._fill()

    # ---- helpers ------------------------------------------------------------------------------------------
    def _fill(self) -> None:
        self.combo.clear()
        for key, text in themes.choices(self.st):
            self.combo.addItem(text, key)
        self.combo.setCurrentIndex(max(0, self.combo.findData(str(self.st.get("theme.name", themes.DEFAULT)))))

    def _apply(self) -> None:
        themes.apply(QApplication.instance(), self.st)

    def _chosen(self) -> None:
        self.st.set("theme.name", self.combo.currentData())
        self._apply()
        self._from_current()

    def _colors(self) -> dict[str, str]:
        return {k: b.color() for k, b in self.pickers.items()}

    def _from_current(self) -> None:
        cur = themes.current(self.st)
        for k, b in self.pickers.items():
            b.set_color(cur[k])
        key = str(self.st.get("theme.name", themes.DEFAULT))
        self.name.setText(key[len(themes.CUSTOM_PREFIX):] if key.startswith(themes.CUSTOM_PREFIX) else "")
        self.note.setText("")

    def _preview(self) -> None:
        c = self._colors()
        themes.apply_tokens(QApplication.instance(), themes.derive(c["bg"], c["card"], c["text"], c["accent"]))
        self.note.setText(self._contrast_note(c))

    @staticmethod
    def _contrast_note(c: dict[str, str]) -> str:
        return tr("متن روی این پس‌زمینه سخت خوانده می‌شود؛ رنگ‌ها را از هم دورتر کنید.") if themes.contrast(c["text"], c["bg"]) < 3 else ""

    # ---- save / delete ------------------------------------------------------------------------------------
    def _save(self) -> None:
        name, c = self.name.text().strip(), self._colors()
        if not name:
            self.note.setText(tr("برای تم یک نام بنویسید."))
            return
        if themes.contrast(c["text"], c["bg"]) < 2.5:
            self.note.setText(tr("متن و پس‌زمینه تقریباً هم‌رنگ‌اند و خوانا نیستند؛ ذخیره نشد."))
            return
        custom = dict(self.st.get("theme.custom", {}) or {})
        custom[name] = c
        self.st.set("theme.custom", custom)
        self.st.set("theme.name", themes.CUSTOM_PREFIX + name)
        self._apply()
        self._fill()
        self.note.setText(tr("تم «{0}» ذخیره و اعمال شد.").format(name))

    def _delete(self) -> None:
        key = str(self.combo.currentData())
        if not key.startswith(themes.CUSTOM_PREFIX):
            self.note.setText(tr("فقط تم‌هایی که خودتان ساخته‌اید (با ★) حذف می‌شوند."))
            return
        name = key[len(themes.CUSTOM_PREFIX):]
        if not confirm(self, "Transia", tr("تم «{0}» حذف شود؟").format(name), tr("حذف")):
            return
        custom = {n: v for n, v in (self.st.get("theme.custom", {}) or {}).items() if n != name}
        self.st.set("theme.custom", custom)
        self.st.set("theme.name", themes.DEFAULT)
        self._apply()
        self._fill()
        self._from_current()
