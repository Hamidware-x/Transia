"""The "copy text from the screen" page and the small window that shows what was read."""
from __future__ import annotations

import sys
import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication, QTextOption
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QHBoxLayout, QPlainTextEdit, QPushButton, QVBoxLayout

from .. import i18n
from ..i18n import tr
from ..ocr.copytext import TESS_LANGS, has_all, mostly_arabic_script, tesseract_languages
from .kit import Card, Page, label


def _text_box(height: int) -> QPlainTextEdit:
    box = QPlainTextEdit()
    box.setMinimumHeight(height)
    return box


def _show(box: QPlainTextEdit, text: str) -> None:
    """Persian reads from the right, everything else from the left."""
    rtl = mostly_arabic_script(text)
    option = QTextOption(Qt.AlignmentFlag.AlignAbsolute | (Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft))
    option.setTextDirection(Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight)
    box.document().setDefaultTextOption(option)
    box.setPlainText(text)


class CopyWindow(QDialog):
    """The text that was read: correct it, copy it, translate it."""

    translated = Signal(str)

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.setWindowTitle(tr("متن خوانده‌شده از صفحه"))
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if i18n.rtl() else Qt.LayoutDirection.LeftToRight)
        self.resize(560, 380)
        v = QVBoxLayout(self)
        self.info = label("", "muted", True)
        v.addWidget(self.info)
        self.text = _text_box(120)
        v.addWidget(self.text)
        self.translation = _text_box(80)
        self.translation.setReadOnly(True)
        self.translation.hide()
        v.addWidget(self.translation)
        h = QHBoxLayout()
        self.copy_btn = QPushButton(tr("کپی متن"))
        self.copy_btn.setObjectName("primary")
        self.translate_btn = QPushButton(tr("ترجمه"))
        close = QPushButton(tr("بستن"))
        for b in (self.copy_btn, self.translate_btn, close):
            b.setAutoDefault(False)
            h.addWidget(b)
        h.addStretch(1)
        v.addLayout(h)
        self.copy_btn.clicked.connect(self._copy)
        self.translate_btn.clicked.connect(self._translate)
        close.clicked.connect(self.close)
        self.translated.connect(self._show_translation)

    def open_with(self, text: str, copied: bool) -> None:
        _show(self.text, text)
        self.translation.hide()
        self.info.setText(tr("متن در حافظه کپی شد.") if copied else tr("متن را در صورت نیاز اصلاح کنید و «کپی متن» را بزنید."))
        self.show()
        self.raise_()
        self.activateWindow()

    def _copy(self) -> None:
        picked = self.text.textCursor().selectedText().replace(" ", "\n")
        QGuiApplication.clipboard().setText(picked or self.text.toPlainText())
        self.info.setText(tr("متن در حافظه کپی شد."))

    def _translate(self) -> None:
        source = self.text.toPlainText().strip()
        if not source:
            return
        self.translate_btn.setEnabled(False)

        def work():
            try:
                lines = []
                for line in source.splitlines():
                    if not line.strip():
                        continue
                    result = self.app.service.translate_block(line, detect_separator=False)
                    lines.append(result.translation or result.error or line)
                self.translated.emit("\n".join(lines))
            except Exception as exc:                            # the window must get its button back
                self.translated.emit(str(exc))
        threading.Thread(target=work, name="transia-copy-translate", daemon=True).start()

    def _show_translation(self, text: str) -> None:
        self.translate_btn.setEnabled(True)
        _show(self.translation, text)
        self.translation.show()


class CopyTextPage(Page):
    def __init__(self, app):
        super().__init__(tr("کپی متن از صفحه"), tr("یک ناحیه از صفحه را انتخاب کنید تا متن آن خوانده و قابل کپی شود"))
        self.app, st = app, app.settings
        start = Card(tr("شروع"))
        self.button = QPushButton(tr("انتخاب ناحیه و خواندن متن"))
        self.button.setObjectName("primary")
        self.button.clicked.connect(lambda: app.begin_selection("copy"))
        start.add(self.button)
        self.key_note = label("", "muted", True)
        start.add(self.key_note)
        self.status = label("", "warn", True)
        start.add(self.status)
        self.body.addWidget(start)

        how = Card(tr("روش خواندن متن"))
        self.method = QComboBox()
        for value, text in (("auto", tr("خودکار (آفلاین)")), ("builtin", tr("موتور داخلی — انگلیسی و چینی (آفلاین)")),
                            ("tesseract", tr("Tesseract — فارسی و زبان‌های دیگر (آفلاین)")),
                            ("gemini", tr("هوش مصنوعی Gemini (آنلاین)")), ("openai", tr("هوش مصنوعی OpenAI (آنلاین)"))):
            self.method.addItem(text, value)
        self.method.setCurrentIndex(max(0, self.method.findData(st.get("copy_ocr.method", "auto"))))
        self.method.currentIndexChanged.connect(self._method_changed)
        how.row(tr("روش"), self.method)
        self.note = label("", "muted", True)
        how.add(self.note)
        self.languages = QComboBox()
        self.languages.activated.connect(lambda _: st.set("copy_ocr.languages", self.languages.currentData()))
        self.lang_row = how.row(tr("زبان متن"), self.languages)
        self.body.addWidget(how)

        after = Card(tr("پس از خواندن"))
        self.auto_copy = QCheckBox(tr("متن خودکار کپی شود"))
        self.auto_copy.setChecked(bool(st.get("copy_ocr.auto_copy", True)))
        self.auto_copy.toggled.connect(lambda v: st.set("copy_ocr.auto_copy", bool(v)))
        self.show_window = QCheckBox(tr("پنجره‌ی متن برای ویرایش و ترجمه باز شود"))
        self.show_window.setChecked(bool(st.get("copy_ocr.show_window", True)))
        self.show_window.toggled.connect(lambda v: st.set("copy_ocr.show_window", bool(v)))
        after.add(self.auto_copy)
        after.add(self.show_window)
        self.body.addWidget(after)
        self.window_: CopyWindow | None = None
        app.text_scanned.connect(self._scanned)
        self._method_changed()

    def _method_changed(self) -> None:
        method = self.method.currentData()
        self.app.settings.set("copy_ocr.method", method)
        installed = tesseract_languages() if method in ("auto", "tesseract") else set()
        install = ("sudo dnf install tesseract tesseract-langpack-fas   |   sudo apt install tesseract-ocr tesseract-ocr-fas"
                   if sys.platform != "win32" else "winget install UB-Mannheim.TesseractOCR")
        if method == "auto":
            note = (tr("متن فارسی و انگلیسی خودکار تشخیص داده می‌شود.") if has_all("fas+eng", installed) else
                    tr('فعلاً فقط انگلیسی و چینی خوانده می‌شود. برای فارسی، Tesseract را نصب کنید:') + "\n‎" + install)
        elif method == "tesseract":
            note = (tr("زبان متنی را که می‌خواهید بخوانید انتخاب کنید.") if installed else
                    (tr('Tesseract نصب نیست. دستور نصب (فدورا | دبیان):') if sys.platform != "win32" else
                    tr('Tesseract نصب نیست. در Command Prompt یا PowerShell بزنید (در نصب‌کننده «Persian» را هم تیک بزنید):')) + "\n‎" + install)
        elif method == "builtin":
            note = tr("سریع است و به نصب چیزی نیاز ندارد؛ فارسی را نمی‌خواند.")
        else:
            note = tr("تصویر ناحیه‌ی انتخاب‌شده برای این سرویس فرستاده می‌شود و کلید API همان بخش «موتورهای ترجمه» استفاده می‌شود. "
                      "متن محرمانه را با این روش نخوانید.")
        self.note.setText(note)
        self.note.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.languages.clear()
        for code, name in TESS_LANGS:
            if has_all(code, installed):
                self.languages.addItem(name, code)
        self.languages.setCurrentIndex(max(0, self.languages.findData(self.app.settings.get("copy_ocr.languages", "fas+eng"))))
        for i in range(self.lang_row.count()):
            w = self.lang_row.itemAt(i).widget()
            if w is not None:
                w.setVisible(method == "tesseract" and self.languages.count() > 0)

    def on_show(self) -> None:
        key = self.app.settings.get("hotkeys.copy_text", "")
        self.key_note.setText(tr('میانبر: {0}   (در «تنظیمات عمومی» قابل تغییر است)').format("⁦" + key + "⁩"))
        self._method_changed()

    def _scanned(self, text: str, error: str) -> None:
        self.status.setText(error)
        if error:
            self.app.status.emit(error)
            return
        copied = bool(self.app.settings.get("copy_ocr.auto_copy", True))
        if self.app.settings.get("copy_ocr.show_window", True):
            if self.window_ is None:
                self.window_ = CopyWindow(self.app, None)
            self.window_.open_with(text, copied)
        else:
            self.app.status.emit(tr("متن در حافظه کپی شد.") if copied else tr("متن خوانده شد."))
