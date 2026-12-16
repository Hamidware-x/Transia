"""Audio translation page: what to listen to, how to recognise the speech, start / stop."""
from __future__ import annotations

import sys
import threading

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QMessageBox, QCheckBox, QComboBox, QLineEdit, QPushButton

from ..i18n import tr
from ..audio.capture import SOURCES
from ..audio.stt import BACKENDS, SttError
from ..audio.whisper import MODELS
from .kit import Card, LabeledSlider, Page, button_grid, confirm, label, wide_field

SENSITIVITY = ((1, tr("فقط صدای بلند و واضح (محیط پرسروصدا)")), (2, tr("معمولی")), (3, tr("صدای آرام هم شنیده شود")))
SPEED_CHOICES = (("fast", tr("سریع — تکه‌های کوتاه، کمترین تأخیر")), ("normal", tr("متعادل (پیشنهادی)")),
                 ("accurate", tr("دقیق — جمله‌های کامل‌تر، تأخیر بیشتر")))
BACKEND_NOTES = {
    "edge": tr("توجه: این روش به خوبی روش Chrome نیست، ولی می‌شود از آن استفاده کرد. تشخیص گفتار Edge گاهی خطای شبکه می‌دهد یا چیزی "
            "برنمی‌گرداند، مخصوصاً روی لینوکس. اگر کار نکرد روش Chrome یا Whisper آفلاین را انتخاب کنید. بدون کلید است، به Microsoft Edge "
            "رسمی و اینترنت نیاز دارد و صدا برای مایکروسافت فرستاده می‌شود."),
    "chrome": tr("بدون کلید. یک پنجره‌ی Google Chrome باز می‌شود و تشخیص گفتار خود مرورگر کار می‌کند (اینترنت لازم است و صدا برای گوگل "
              "فرستاده می‌شود). به Google Chrome رسمی نیاز دارد. بار اول «Allow» میکروفون را بزنید."),
    "local": tr("صدا از رایانه‌ی شما بیرون نمی‌رود و کلید نمی‌خواهد. یک بار باید موتور و مدل دانلود شود. سرعت و دقت به CPU بستگی دارد."),
    "openai": tr("برای Groq آدرس را https://api.groq.com/openai/v1 و مدل را whisper-large-v3-turbo بگذارید. صدا برای همان سرویس فرستاده می‌شود."),
    "gemini": tr("با همان کلید Gemini که برای ترجمه دارید هم کار می‌کند. صدا برای Google فرستاده می‌شود."),
    "google": tr("کلید پروژه‌ی Google Cloud که Speech-to-Text در آن فعال است (سرویس پولی با سهمیه‌ی محدود)."),
    "azure": tr("کلید و منطقه‌ی سرویس Speech در Azure."),
}


class AudioPage(Page):
    installed = Signal(str)                   # error message, "" = success
    progress = Signal(str)

    def __init__(self, app):
        super().__init__(tr("زیرنویس زنده‌ی فیلم و صدا"),
                         tr("گفتارِ فیلم، سریال، بازی، ویدیو یا هر صدای دیگر را (حتی بدون زیرنویس) می‌شنود، ترجمه می‌کند و زیرنویس می‌سازد"))
        self.app, self.listener = app, app.listener
        st = app.settings
        get = self.listener.get

        run = Card(tr("کنترل"))
        self.toggle = QPushButton()
        self.toggle.setObjectName("primary")
        self.toggle.clicked.connect(lambda: app.toggle_listen())
        run.add(button_grid([self.toggle], 1))
        self.msg = label("", "warn", True)
        self.heard = label("", "muted", True)
        self.result = label("", "", True)
        for w in (self.msg, self.heard, self.result):
            w.hide()                                          # no empty gaps before there is something to say
            run.add(w)
        run.add(label(tr("زبان گفتار = «زبان مبدأ» و زبان زیرنویس = «زبان مقصد» برنامه؛ ترجمه با همان موتور ترجمه‌ی فعلی انجام می‌شود. "
                      "فیلم را نگه ندارید: گفتار تکه‌تکه و همزمان با پخش ترجمه می‌شود و زیرنویس چند ثانیه عقب‌تر از صدا می‌آید. برای نتیجه‌ی بهتر، «خواندن ترجمه با صدا» را خاموش بگذارید. وقتی خود برنامه در حال خواندن است، صدا شنیده نمی‌شود."),
                      "muted", True))
        self.body.addWidget(run)

        src = Card(tr("ورودی صدا"))
        self.source = self._combo(SOURCES.items(), "source")
        src.row(tr("از کجا بشنود"), self.source)
        self.speed = self._combo(SPEED_CHOICES, "speed")
        src.row(tr("سرعت زیرنویس"), self.speed)
        self.sensitivity = self._combo(SENSITIVITY, "sensitivity")
        self.sens_row = src.row(tr("حساسیت"), self.sensitivity)
        self.silence = LabeledSlider(200, 1500, 100, int(get("silence_ms")), "{:.0f} ms")
        self.silence.changed.connect(lambda v: st.set("audio.silence_ms", int(v)))
        self.silence_row = src.row(tr("مکث پایان جمله"), self.silence)
        self.body.addWidget(src)

        rec = Card(tr("تشخیص گفتار"))
        self.backend = self._combo(BACKENDS.items(), "backend")
        rec.row(tr("روش"), wide_field(self.backend))
        self.note = label("", "muted", True)
        rec.add(self.note)
        self.model = self._combo(MODELS.items(), "whisper_model")
        self.model_row = rec.row(tr("مدل آفلاین"), wide_field(self.model))
        self.b_install, self.b_remove = QPushButton(tr("نصب / دانلود مدل")), QPushButton(tr("حذف موتور و مدل‌ها"))
        self.install_row = rec.row(tr("موتور آفلاین"), self.b_install, self.b_remove, stretch_last=False)
        self.install_info = label("", "muted", True)
        rec.add(self.install_info)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.editingFinished.connect(self._save_key)
        self.key_row = rec.row(tr("کلید API"), self.key)
        self.url = QLineEdit(str(get("openai_url")))
        self.url.editingFinished.connect(lambda: st.set("audio.openai_url", self.url.text().strip()))
        self.url_row = rec.row(tr("آدرس سرویس"), self.url)
        self.api_model = QLineEdit(str(get("openai_model")))
        self.api_model.editingFinished.connect(lambda: st.set("audio.openai_model", self.api_model.text().strip()))
        self.api_model_row = rec.row(tr("نام مدل"), self.api_model)
        self.hide_window = QCheckBox(tr("پنجره‌ی مرورگر پس از شروع شنیدن پنهان شود"))
        self.hide_window.setChecked(bool(get("hide_window")))
        self.hide_window.toggled.connect(lambda v: st.set("audio.hide_window", bool(v)))
        rec.add(self.hide_window)
        self.region = QLineEdit(str(get("azure_region")))
        self.region.setPlaceholderText(tr("مثلاً westeurope"))
        self.region.editingFinished.connect(lambda: st.set("audio.azure_region", self.region.text().strip().lower()))
        self.region_row = rec.row(tr("منطقه‌ی Azure"), self.region)
        self.body.addWidget(rec)

        limit = Card(tr("محدودیت نرخ (خطای ۴۲۹)"))
        self.guard = QCheckBox(tr("محافظت در برابر خطای ۴۲۹ برای موتورهای ترجمه‌ی بدون کلید"))
        self.guard.setChecked(bool(get("rate_guard")))
        self.guard.toggled.connect(self._guard)
        limit.add(self.guard)
        limit.add(label(tr("پیش‌فرض خاموش است. در حالت روشن، میان دو درخواست ترجمه دست‌کم چند ثانیه فاصله می‌افتد و تکه‌ها با هم ترجمه می‌شوند."), "muted", True))
        self.body.addWidget(limit)

        out = Card(tr("نمایش"))
        self.original = QCheckBox(tr("متن اصلی هم زیر ترجمه نمایش داده شود"))
        self.original.setChecked(bool(get("show_original")))
        self.original.toggled.connect(lambda v: st.set("audio.show_original", bool(v)))
        out.add(self.original)
        self.monitor = QComboBox()
        out.row(tr("زیرنویس روی مانیتور"), self.monitor)
        self.monitor.activated.connect(lambda _: st.set("audio.monitor", int(self.monitor.currentData() or 0)))
        out.add(label(tr("برای نمایش در پنجره‌ی جدا، در صفحه‌ی «ظاهر زیرنویس» «محل نمایش» را عوض کنید."), "muted", True))
        self.body.addWidget(out)

        self.backend.currentIndexChanged.connect(self._backend_changed)
        self.model.currentIndexChanged.connect(self._install_status)
        self.b_install.clicked.connect(self._install)
        self.b_remove.clicked.connect(self._remove)
        self.progress.connect(self.install_info.setText)
        self.installed.connect(self._install_done)
        self.listener.running_changed.connect(self._running)
        self.listener.heard.connect(self._heard)              # bound methods: delivered on the GUI thread
        self.listener.translated.connect(self._translated)
        self.listener.failed.connect(self._failed)
        self._running(self.listener.running)
        self._backend_changed()
        self._monitors()

    def _guard(self, on: bool) -> None:
        self.app.settings.set("audio.rate_guard", bool(on))
        if on:
            QMessageBox.information(self, tr("محافظت در برابر خطای ۴۲۹"),
                                    tr("روشن شدن این گزینه ممکن است سرعت ترجمه را کم کند: زیرنویس کمی دیرتر و در تکه‌های بلندتر نشان داده می‌شود."))

    def _combo(self, items, key: str) -> QComboBox:
        box = QComboBox()
        for value, text in items:
            box.addItem(text, value)
        box.setCurrentIndex(max(0, box.findData(self.listener.get(key))))
        box.currentIndexChanged.connect(lambda: self.app.settings.set(f"audio.{key}", box.currentData()))
        return box

    @staticmethod
    def _say(lab, text: str) -> None:
        lab.setText(text)
        lab.setVisible(bool(text))

    def _heard(self, text: str) -> None:
        self._say(self.msg, "")
        self._say(self.heard, tr("شنیده شد: ") + text[:300])

    def _translated(self, result) -> None:
        self._say(self.result, tr("ترجمه: ") + (result.translation or result.error or "")[:300])

    def _failed(self, message: str) -> None:
        self._say(self.msg, message)

    def on_show(self) -> None:
        self._monitors()
        self._install_status()

    def _monitors(self) -> None:
        self.monitor.clear()
        for m in self.app._monitors():
            self.monitor.addItem(tr('مانیتور {0}  \u202a({1}×{2})\u202c').format(m.index + 1, m.width, m.height), m.index)
        self.monitor.setCurrentIndex(max(0, self.monitor.findData(int(self.app.settings.get("audio.monitor", 0) or 0))))

    def _running(self, on: bool) -> None:
        self.toggle.setText(tr("توقف زیرنویس زنده") if on else tr("شروع زیرنویس زنده"))
        if on:
            self._say(self.msg, "")
        for w in (self.source, self.speed, self.sensitivity, self.backend, self.model, self.hide_window):
            w.setEnabled(not on)

    def _backend_changed(self) -> None:
        b = self.backend.currentData()
        note = BACKEND_NOTES.get(b, "")
        if sys.platform == "win32" and b in ("chrome", "edge"):
            note += "\n" + tr("ویندوز: مرورگر فقط میکروفون پیش‌فرض را می‌شنود. برای ترجمه‌ی صدای سیستم، «Stereo Mix» یا یک کابل مجازی "
                              "(مثل VB-Cable) را ورودی پیش‌فرض کنید، یا روش «Whisper آفلاین» / API را انتخاب کنید.")
        self.note.setText(note)
        for row, show in ((self.model_row, b == "local"), (self.install_row, b == "local"), (self.key_row, b not in ("local", "chrome", "edge")),
                          (self.sens_row, b not in ("chrome", "edge")), (self.silence_row, b not in ("chrome", "edge")),
                          (self.url_row, b == "openai"), (self.api_model_row, b == "openai"), (self.region_row, b == "azure")):
            for i in range(row.count()):
                w = row.itemAt(i).widget()
                if w is not None:
                    w.setVisible(show)
        self.install_info.setVisible(b == "local")
        self.hide_window.setVisible(b in ("chrome", "edge"))
        saved = bool(self.app.secrets.get(f"stt_{b}"))
        self.key.setPlaceholderText(tr("ذخیره شده — برای تغییر، کلید جدید را وارد کنید") if saved else
                                    tr("اختیاری؛ اگر خالی بماند، کلیدی که قبلاً برای این سرویس وارد کرده‌اید استفاده می‌شود"))
        self.key.clear()
        self._install_status()

    def _save_key(self) -> None:
        v = self.key.text().strip()
        if v:
            self.app.secrets.set(f"stt_{self.backend.currentData()}", v)
            self.key.clear()
            self.key.setPlaceholderText(tr("ذخیره شد ✓"))

    def _install_status(self) -> None:
        if self.listener.whisper.installing:
            return
        ready = self.listener.whisper.is_installed()
        self.install_info.setText(tr("آماده ✓") if ready else tr("هنوز نصب نشده است."))

    def _install(self) -> None:
        if not confirm(self, tr("نصب تشخیص گفتار آفلاین"),
                       tr("بسته‌ی faster-whisper از PyPI و مدل انتخاب‌شده از Hugging Face دانلود و در پوشه‌ی داده‌های Transia ذخیره "
                       "می‌شود (چند صد مگابایت یا بیشتر). ادامه می‌دهید؟"), tr("دانلود و نصب"), danger=False):
            return
        self.b_install.setEnabled(False)
        self.b_remove.setEnabled(False)

        def work():
            try:
                self.listener.whisper.install(self.progress.emit)
                self.installed.emit("")
            except SttError as exc:
                self.installed.emit(str(exc))
        threading.Thread(target=work, name="transia-whisper-install", daemon=True).start()

    def _install_done(self, error: str) -> None:
        self.b_install.setEnabled(True)
        self.b_remove.setEnabled(True)
        self.install_info.setText(error or tr("آماده ✓"))

    def _remove(self) -> None:
        if confirm(self, tr("حذف"), tr("موتور تشخیص گفتار و مدل‌های دانلودشده حذف شوند؟"), tr("حذف")):
            self.listener.stop()
            self.listener.whisper.remove()
            self._install_status()
