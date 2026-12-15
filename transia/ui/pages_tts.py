"""Speech studio page (text-to-speech): engine, voice, queue behaviour, offline models. Settings are stored per game profile."""
from __future__ import annotations

import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLineEdit, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout)

from ..i18n import tr
from ..tts.base import secret_name
from ..tts.config import QUEUE_MODES, READ_MODES
from ..tts.engines.online import default_voice
from ..tts import piper_lock
from ..tts.models import ModelError
from ..tts.piper_runtime import RuntimeError_
from ..linux import IS_LINUX
from ..tts.studio import sample_for
from .kit import Card, LabeledSlider, Page, button_grid, confirm, label, side_button, wide_field

GENDERS = ((tr("همه‌ی صداها"), ""), (tr("مردانه"), "male"), (tr("زنانه"), "female"))
STATE_TEXT = {"idle": tr("آماده‌به‌کار"), "synthesizing": tr("در حال تولید صدا…"), "playing": tr("در حال پخش")}


def show_text(parent, title: str, text: str) -> None:           # module level: tests replace it
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    dlg.resize(640, 480)
    v = QVBoxLayout(dlg)
    box = QPlainTextEdit(text)
    box.setReadOnly(True)
    v.addWidget(box)
    b = QPushButton(tr("بستن"))
    b.clicked.connect(dlg.accept)
    v.addWidget(b)
    dlg.exec()


def fmt_size(n: int) -> str:
    return f"{n / 1048576:.0f} MB" if n >= 1048576 else f"{n / 1024:.0f} KB"


class SpeechPage(Page):
    model_progress = Signal(object)
    catalog_ready = Signal(object, str)
    card_ready = Signal(str, str)
    models_ready = Signal(str, object)
    rt_progress = Signal(object)
    rt_checked = Signal(bool, str)

    def __init__(self, app):
        super().__init__(tr("استودیوی گفتار"), tr("خواندن ترجمه با صدا — کاملاً مستقل از موتور ترجمه و پیش‌فرض خاموش"))
        self.app, self.studio = app, app.speech
        self.cfg = self.studio.config
        self._loading = False
        self._catalog: list = []
        self.piper = self.studio.engines["piper"].models if "piper" in self.studio.engines else None

        c = Card(tr("وضعیت"), tr("تنظیمات این صفحه برای هر پروفایل جداگانه ذخیره می‌شود."))
        self.profile_lab = label("", "h2")
        c.add(self.profile_lab)
        self.enabled = QCheckBox(tr("استودیوی گفتار فعال باشد"))
        self.auto = QCheckBox(tr("ترجمه‌های جدید خودکار خوانده شوند"))
        self.read_only = QCheckBox(tr("فقط خواندن ترجمه (بدون نمایش زیرنویس)"))
        for w in (self.enabled, self.auto, self.read_only):
            c.add(w)
        self.warn = label("", "warn", True)
        c.add(self.warn)
        c.add(label(tr("هر سه گزینه مستقل‌اند و پیش‌فرض خاموش. «فقط خواندن» روی OCR، ترجمه و بانک ترجمه اثری ندارد؛ فقط نمایش زیرنویس روی صفحه را برمی‌دارد."), "muted", True))
        self.state = label("", "muted")
        c.add(self.state)
        self.body.addWidget(c)

        e = Card(tr("موتور صوتی"))
        self.engine = QComboBox()
        for eid, eng in self.studio.engines.items():
            if IS_LINUX and eid == "sapi":               # Windows voices do not exist here; eSpeak NG / Piper replace them
                continue
            self.engine.addItem(f"{eng.label} — {tr('آنلاین') if eng.online else tr('آفلاین')}", eid)
        e.row(tr("موتور"), self.engine)
        self.engine_info = label("", "muted", True)
        e.add(self.engine_info)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_row = e.row(tr("کلید API"), self.key)
        self.region = QLineEdit()
        self.region.setPlaceholderText(tr("مثلاً westeurope"))
        self.region_row = e.row(tr("منطقه‌ی Azure"), self.region)
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model_row = e.row(tr("مدل"), wide_field(self.model))
        self.b_models = QPushButton(tr("به‌روزرسانی فهرست مدل‌ها"))
        self.models_btn_row = e.row(tr("فهرست مدل‌ها"), self.b_models)
        self.models_info = label("", "muted", True)
        self.models_info.setTextFormat(Qt.TextFormat.PlainText)        # texts from servers are shown as plain text only
        e.add(self.models_info)
        self.cache_on = QCheckBox(tr("ذخیره‌ی صداهای تولیدشده (کش) برای سرعت بیشتر و مصرف کمتر"))
        e.add(self.cache_on)
        clear = QPushButton(tr("پاک‌کردن کش صدا"))
        clear.clicked.connect(self._clear_cache)
        self.cache_info = label("", "muted")
        e.add(button_grid([clear], 3))
        e.add(self.cache_info)
        self.body.addWidget(e)

        v = Card(tr("صدا و گفتار"))
        self.read_what = QComboBox()
        for k, lab in READ_MODES.items():
            self.read_what.addItem(lab, k)
        v.row(tr("چه چیزی خوانده شود"), self.read_what)
        self.gender = QComboBox()
        for lab, val in GENDERS:
            self.gender.addItem(lab, val)
        self.voice = QComboBox()
        self.refresh = QPushButton(tr("⟳ فهرست صداها"))
        v.row(tr("جنسیت صدای مقصد"), self.gender)
        v.row(tr("صدای زبان مقصد"), wide_field(self.voice), side_button(self.refresh), stretch_last=False)
        self.voice_note = label("", "muted", True)
        v.add(self.voice_note)
        self.source_gender = QComboBox()
        for lab, val in GENDERS:
            self.source_gender.addItem(lab, val)
        self.source_gender_row = v.row(tr("جنسیت صدای مبدأ"), self.source_gender)
        self.source_voice = QComboBox()
        self.source_refresh = QPushButton(tr("⟳ صداهای مبدأ"))
        self.source_row = v.row(tr("صدای زبان مبدأ"), wide_field(self.source_voice), side_button(self.source_refresh), stretch_last=False)
        self.source_note = label("", "muted", True)
        v.add(self.source_note)
        self.rate = LabeledSlider(-50, 100, 5, 0, "{:+.0f}%")
        self.volume = LabeledSlider(0, 100, 5, 100, "{:.0f}%")
        self.style = QLineEdit()
        self.style.setPlaceholderText(tr("مثلاً: Say calmly  /  آرام و شمرده"))
        v.row(tr("سرعت خواندن"), self.rate)
        v.row(tr("بلندی صدا"), self.volume)
        self.style_row = v.row(tr("سبک بیان"), self.style)
        self.style_hint = label("", "muted", True)
        v.add(self.style_hint)
        self.body.addWidget(v)

        t = Card(tr("آزمایش و کنترل"))
        b_test, b_stop = QPushButton(tr("آزمایش صدای زبان مقصد")), QPushButton(tr("توقف پخش"))
        b_source = QPushButton(tr("آزمایش صدای زبان مبدأ"))
        b_again = QPushButton(tr("خواندن مجدد آخرین ترجمه"))
        b_source.clicked.connect(self._test_source)
        b_test.setObjectName("primary")
        b_test.clicked.connect(self._test_target)
        b_stop.clicked.connect(self.studio.stop)
        b_again.clicked.connect(self.studio.replay_last)
        t.add(button_grid([b_test, b_stop, b_again, b_source], 2))
        self.last_lab = label("", "muted", True)
        self.msg = label("", "warn", True)
        t.add(self.last_lab)
        t.add(self.msg)
        self.body.addWidget(t)

        q = Card(tr("صف صوتی و مکث"))
        self.queue = QComboBox()
        for k, lab in QUEUE_MODES.items():
            self.queue.addItem(lab, k)
        self.pause = QSpinBox()
        self.pause.setRange(0, 5000)
        self.pause.setSuffix(" ms")
        self.dedupe = QCheckBox(tr("ترجمه‌ی تکراری دوباره خوانده نشود"))
        self.dedupe_s = QSpinBox()
        self.dedupe_s.setRange(1, 120)
        self.dedupe_s.setSuffix(tr(" ثانیه"))
        self.speaker = QCheckBox(tr("نام گوینده هم خوانده شود"))
        q.row(tr("رفتار صف"), self.queue)
        q.row(tr("مکث بین دیالوگ‌ها"), self.pause)
        q.add(self.dedupe)
        q.row(tr("بازه‌ی تکراری‌بودن"), self.dedupe_s)
        q.add(self.speaker)
        self.body.addWidget(q)

        m = Card(tr("مدل‌های آفلاین (Piper)"), tr("هیچ مدلی خودکار دانلود نمی‌شود و مدل‌ها همراه برنامه نیستند. فقط مدل‌های موجود در فهرست رسمی Piper نمایش داده می‌شوند و ذخیره‌شان در پوشه‌ی داده‌های Transia است."))
        self.rt = self.studio.engines["piper"].rt if "piper" in self.studio.engines else None
        self.rt_info = label("", "muted", True)
        self.b_rt_install, self.b_rt_check = QPushButton(tr("نصب موتور Piper")), QPushButton(tr("بررسی نصب"))
        self.b_rt_cancel, self.b_rt_rm = QPushButton(tr("لغو نصب")), QPushButton(tr("حذف موتور Piper"))
        m.add(self.rt_info)
        m.add(button_grid([self.b_rt_install, self.b_rt_check, self.b_rt_cancel, self.b_rt_rm], 4))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr("مدل"), tr("کیفیت"), tr("حجم"), tr("وضعیت")])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setMinimumHeight(150)
        self.table.setMaximumHeight(230)
        m.add(self.table)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(True)
        self.bar.hide()
        m.add(self.bar)
        self.b_list, self.b_dl = QPushButton(tr("دریافت فهرست رسمی")), QPushButton(tr("دانلود / ادامه"))
        self.b_pause, self.b_del, self.b_card = QPushButton(tr("توقف دانلود")), QPushButton(tr("حذف مدل")), QPushButton(tr("مجوز و کارت مدل"))
        m.add(button_grid([self.b_list, self.b_dl, self.b_pause, self.b_del, self.b_card], 3))
        self.model_info = label("", "muted", True)
        m.add(self.model_info)
        self.body.addWidget(m)

        self._connect()
        self.load()

    # ---- wiring -------------------------------------------------------------------------------------------------------
    def _connect(self) -> None:
        st = self.studio
        self.enabled.toggled.connect(lambda v: self._opt("enabled", bool(v)))
        self.auto.toggled.connect(lambda v: self._opt("auto_read", bool(v)))
        self.read_only.toggled.connect(lambda v: self._opt("read_only", bool(v)))
        self.engine.currentIndexChanged.connect(self._engine_changed)
        self.gender.currentIndexChanged.connect(self._fill_voices)
        self.voice.activated.connect(lambda _: self._eng_opt("voice", self.voice.currentData() or ""))
        self.refresh.clicked.connect(self._refresh_voices)
        self.rate.changed.connect(lambda v: self._eng_opt("rate", int(v)))
        self.volume.changed.connect(lambda v: self._opt("volume", int(v)))
        self.style.editingFinished.connect(lambda: self._eng_opt("style", self.style.text().strip()))
        self.queue.currentIndexChanged.connect(lambda: self._opt("queue_mode", self.queue.currentData()))
        self.pause.valueChanged.connect(lambda v: self._opt("pause_ms", int(v)))
        self.dedupe.toggled.connect(lambda v: self._opt("skip_duplicates", bool(v)))
        self.dedupe_s.valueChanged.connect(lambda v: self._opt("dedupe_s", int(v)))
        self.speaker.toggled.connect(lambda v: self._opt("include_speaker", bool(v)))
        self.key.editingFinished.connect(self._save_key)
        self.region.editingFinished.connect(lambda: self.cfg.set_g("azure_region", self.region.text().strip().lower()) if not self._loading else None)
        self.model.lineEdit().editingFinished.connect(self._save_model)
        self.model.activated.connect(lambda _: self._save_model())
        self.model.currentTextChanged.connect(lambda _: self._models_info())
        self.b_models.clicked.connect(self._refresh_models)
        self.models_ready.connect(self._models_done)
        self.cache_on.toggled.connect(lambda v: self.cfg.set_g("cache_enabled", bool(v)) if not self._loading else None)
        st.state_changed.connect(lambda s: self.state.setText(tr("وضعیت: ") + STATE_TEXT.get(s, s)))
        st.error.connect(lambda m: self.msg.setText(m))
        st.last_changed.connect(lambda t: self.last_lab.setText(tr("آخرین ترجمه: ") + (t[:120] + "…" if len(t) > 120 else t)))
        st.voices_ready.connect(self._voices_ready)
        st.source_voices_ready.connect(self._source_voices_ready)
        self.read_what.currentIndexChanged.connect(self._read_what_changed)
        self.source_voice.activated.connect(lambda _: self._eng_opt("source_voice", self.source_voice.currentData() or ""))
        self.source_refresh.clicked.connect(self._refresh_source_voices)
        self.source_gender.currentIndexChanged.connect(self._fill_source_voices)
        self.app.profile_changed.connect(self.load)
        self.app.profiles_changed.connect(self.load)
        self.b_list.clicked.connect(self._fetch_catalog)
        self.b_dl.clicked.connect(self._download)
        self.b_pause.clicked.connect(self._pause_dl)
        self.b_del.clicked.connect(self._delete_model)
        self.b_card.clicked.connect(self._show_card)
        self.catalog_ready.connect(self._catalog_done)
        self.card_ready.connect(self._card_done)
        self.model_progress.connect(self._on_progress)
        if self.rt is not None:
            self.b_rt_install.clicked.connect(self._rt_install)
            self.b_rt_check.clicked.connect(self._rt_check)
            self.b_rt_cancel.clicked.connect(lambda: self.rt.cancel())
            self.b_rt_rm.clicked.connect(self._rt_remove)
            self.rt_progress.connect(self._rt_on_progress)
            self.rt_checked.connect(lambda ok, msg: self.rt_info.setText(("✓ " if ok else "✗ ") + msg))
            self.rt.on_progress = lambda p: self.rt_progress.emit(p)
        if self.piper is not None:
            self.piper.on_progress = lambda p: self.model_progress.emit(p)

    def on_show(self) -> None:
        self.load()
        self._auto_voices()

    def _auto_voices(self) -> None:
        """Fetch the voice lists the visible page needs, without the user having to press the refresh buttons."""
        eid = self.eid()
        eng = self.studio.engines.get(eid)
        if eng is None or not self.isVisible() or not eng.status().ready:
            return
        wanted = [("target", self.studio.voice_cache, self.studio.lang(), self._refresh_voices)]
        if self._reads_source():
            wanted.append(("source", self.studio.source_voice_cache, self.studio.source_lang(), self._refresh_source_voices))
        for role, cache, lang, fetch in wanted:
            if eid not in cache or self.studio.voice_langs.get((role, eid), lang) != lang:
                fetch()

    # ---- load / save --------------------------------------------------------------------------------------------------
    def eid(self) -> str:
        return self.engine.currentData() or ""

    def _opt(self, key, value) -> None:
        if self._loading:
            return
        self.studio.set_option(key, value)
        self._warn()

    def _eng_opt(self, key, value) -> None:
        if not self._loading and self.eid():
            self.cfg.set_engine(self.eid(), key, value)

    def load(self) -> None:
        self._loading = True
        try:
            c = self.cfg.get()
            self.profile_lab.setText(tr("پروفایل: ") + self.app.profiles.label(self.app.profiles.active()))
            for w, k in ((self.enabled, "enabled"), (self.auto, "auto_read"), (self.read_only, "read_only"), (self.dedupe, "skip_duplicates"),
                         (self.speaker, "include_speaker")):
                w.setChecked(bool(c[k]))
            self.engine.setCurrentIndex(self.engine.findData(c["engine"]) if self.engine.findData(c["engine"]) >= 0 else -1)
            self.volume.set_value(c["volume"])
            self.read_what.setCurrentIndex(max(0, self.read_what.findData(c["read_what"])))
            self.queue.setCurrentIndex(max(0, self.queue.findData(c["queue_mode"])))
            self.pause.setValue(c["pause_ms"])
            self.dedupe_s.setValue(c["dedupe_s"])
            self.region.setText(str(self.cfg.g("azure_region")))
            self.cache_on.setChecked(bool(self.cfg.g("cache_enabled")))
            self.cache_info.setText(tr('حجم کش: {0}').format(fmt_size(self.studio.cache.size())))
            self._engine_changed()                     # display only: loading must never write settings
        finally:
            self._loading = False
        self._warn()
        self._table()
        self._rt_refresh()

    def _warn(self) -> None:
        c = self.cfg.get()
        w = []
        if c["read_only"] and c["enabled"] and not c["auto_read"]:
            w.append(tr("زیرنویس نمایش داده نمی‌شود و صدایی هم خوانده نمی‌شود (ترجمه همچنان انجام و ذخیره می‌شود). برای شنیدن، «خواندن خودکار» را روشن کنید."))
        if c["read_only"] and not c["enabled"]:
            w.append(tr("«فقط خواندن» تا وقتی استودیوی گفتار خاموش است اثری ندارد و زیرنویس مثل همیشه نمایش داده می‌شود."))
        if c["enabled"] and not c["engine"]:
            w.append(tr("هنوز موتور صوتی انتخاب نشده است."))
        self.warn.setText("\n".join(w))

    # ---- source-language voice ---------------------------------------------------------------------------------------
    def _reads_source(self) -> bool:
        return "source" in str(self.read_what.currentData() or "")

    def _read_what_changed(self) -> None:
        self._opt("read_what", self.read_what.currentData())
        self._show_source()
        if not self._loading:
            self._auto_voices()

    def _show_source(self) -> None:
        show = self._reads_source() and self.eid() in self.studio.engines
        self._show_row(self.source_row, show)
        self._show_row(self.source_gender_row, show)
        self.source_note.setVisible(show)
        if not show:
            return
        eid = self.eid()
        if eid in self.studio.source_voice_cache:
            self._fill_source_voices()
            return
        self.source_voice.clear()
        self.source_voice.addItem(tr("خودکار (متناسب با زبان)"), "")
        self.source_note.setText(tr('زبان مبدأ: {0} — فهرست صداها دریافت می\u200cشود؛ اگر نیامد «صداهای مبدأ» را بزنید.').format(self.studio.source_lang()))

    def _refresh_source_voices(self) -> None:
        if self.eid():
            self.source_note.setText(tr("در حال دریافت فهرست صداها…"))
            self.studio.refresh_voices(self.eid(), "source")

    def _source_voices_ready(self, eid: str, vl, err: str) -> None:
        if eid != self.eid():
            return
        if err:
            self.source_note.setText(err)
            return
        self._fill_source_voices()

    def _fill_source_voices(self) -> None:
        vl = self.studio.source_voice_cache.get(self.eid())
        if vl is None:
            return
        self.source_voice.clear()
        self.source_voice.addItem(tr("خودکار (متناسب با زبان)"), "")
        g = self.source_gender.currentData()
        for v in vl.voices:
            if g and v.gender != g:
                continue
            tag = {"male": " ♂", "female": " ♀"}.get(v.gender, "")
            self.source_voice.addItem(f"{v.name}{tag}" + (f"  [{v.locale}]" if v.locale else ""), v.id)
        chosen = self.cfg.engine(self.eid())["source_voice"]
        self.source_voice.setCurrentIndex(max(0, self.source_voice.findData(chosen)))
        self.source_note.setText(vl.note or tr('{0} صدا برای زبان «{1}»').format(self.source_voice.count() - 1, self.studio.source_lang()))

    def _engine_changed(self) -> None:
        eid = self.eid()
        eng = self.studio.engines.get(eid)
        if not self._loading:
            self.studio.set_option("engine", eid)
        for row in (self.key_row, self.region_row, self.model_row, self.models_btn_row, self.style_row):
            self._show_row(row, False)
        self.style_hint.setVisible(False)
        self._show_source()
        if eng is None:
            self.engine_info.setText(tr("موتوری انتخاب نشده است. بعد از انتخاب موتور، صدای آن قابل تنظیم می‌شود."))
            self.voice.clear()
            return
        st = eng.status()
        kind = tr("آنلاین (نیازمند اینترنت)") if eng.online else tr("آفلاین (بدون اینترنت)")
        need = tr("نیازمند کلید API") if eng.needs_key else tr("بدون نیاز به کلید API")
        self.engine_info.setText(tr('{0} — {1}\nوضعیت: {2}{3}\n{4}').format(kind, need, '✓ ' if st.ready else '✗ ', st.message, eng.persian_note))
        self.models_info.setVisible(False)
        self._show_row(self.key_row, eng.needs_key)
        self.key.setPlaceholderText(tr("ذخیره شده — برای تغییر، کلید جدید را وارد کنید") if self.app.secrets.get(secret_name(eid)) else tr("کلید API"))
        self._show_row(self.region_row, eid == "azure")
        if eid in ("gemini", "openai"):
            self._show_row(self.model_row, True)
            self._show_row(self.models_btn_row, True)
            self.models_info.setVisible(True)
            self._fill_models()
        self._show_row(self.style_row, eng.supports_style)
        self.style_hint.setVisible(eng.supports_style)
        self._style_note()
        ec = self.cfg.engine(eid)
        self._loading, prev = True, self._loading
        self.rate.set_value(ec["rate"])
        self.rate.setEnabled(eng.supports_rate)
        self.style.setText(ec["style"])
        self._loading = prev
        cached = self.studio.voice_cache.get(eid)
        if cached is not None:
            self._fill_voices()
        else:
            self.voice.clear()
            self.voice_note.setText(tr("برای دیدن صداها «فهرست صداها» را بزنید.") if eng.online and eid != "gemini" else "")
            if not eng.online or eid in ("gemini", "openai"):
                self.studio.refresh_voices(eid)
        if not self._loading:
            self._auto_voices()

    @staticmethod
    def _show_row(layout, show: bool) -> None:
        for i in range(layout.count()):
            w = layout.itemAt(i).widget()
            if w is not None:
                w.setVisible(show)

    def _save_key(self) -> None:
        v, eid = self.key.text().strip(), self.eid()
        if v and eid:
            self.app.secrets.set(secret_name(eid), v)
            self.key.clear()
            self.key.setPlaceholderText(tr("ذخیره شد ✓ — برای تغییر، کلید جدید را وارد کنید"))
            self._engine_changed()

    def _save_model(self) -> None:
        if not self._loading and self.eid() in ("gemini", "openai"):
            self.cfg.set_g(f"{self.eid()}_model", self.model.currentText().strip())
        self._style_note()

    def _style_note(self) -> None:
        """Honest state of the style field for the CURRENT model: enabled only when the model really has a separate style field."""
        eng = self.studio.engines.get(self.eid())
        if eng is None or not eng.supports_style:
            return
        ok, why = eng.style_support()
        self.style.setEnabled(ok)
        self.style.setToolTip(why or tr("فقط روی نحوه‌ی بیان اثر دارد و هرگز خوانده نمی‌شود."))
        self.style_hint.setText(why or tr("این دستور فقط نحوه‌ی بیان را تعیین می‌کند و در فیلد جداگانه ارسال می‌شود؛ متن ترجمه همیشه جدا و دست‌نخورده می‌ماند."))

    # ---- updatable model lists (Gemini / OpenAI) -------------------------------------------------------------------------
    def _fill_models(self) -> None:
        eid = self.eid()
        cur = str(self.cfg.g(f"{eid}_model"))
        ids = [m.id for m in self.studio.catalog.entries(eid)]
        if cur and cur not in ids:
            ids.append(cur)                                    # a model the user typed or chose earlier is never dropped
        prev, self._loading = self._loading, True
        self.model.clear()
        self.model.addItems(ids)
        self.model.setCurrentText(cur or (ids[0] if ids else ""))
        self._loading = prev
        self._models_info()

    def _models_info(self) -> None:
        eid = self.eid()
        if eid not in ("gemini", "openai"):
            return
        mid = self.model.currentText().strip()
        e = self.studio.catalog.get(eid, mid)
        ts = self.studio.catalog.last_updated(eid)
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else tr("هنوز از سرور دریافت نشده (فهرست داخلی)")
        lines = [tr('شناسه\u200cی مدل: {0}').format(mid or '—')]
        if e is not None:
            lines.append(tr('وضعیت: {0}').format(e.status_text))
            if e.display and e.display != mid:
                lines.append(tr('نام: {0}').format(e.display))
            if e.description:
                lines.append(tr('توضیح: {0}').format(e.description))
        elif mid:
            lines.append(tr("وضعیت: دستی — در هیچ فهرستی نیست؛ با «آزمایش صدای زبان مقصد» بسنجید."))
        lines.append(tr('آخرین به\u200cروزرسانی فهرست: {0}').format(when))
        lines.append(tr("محدودیت: API رسمی فیلد «پشتیبانی از گفتار» ندارد؛ فقط مدل‌هایی نمایش داده می‌شوند که ")
                     + (tr("generateContent را پشتیبانی می‌کنند و در شناسه‌شان tts هست.") if eid == "gemini" else tr("شناسه‌شان tts-… یا شامل tts است (فهرست OpenAI فقط شناسه می‌دهد).")))
        self.models_info.setText("\n".join(lines))

    def _refresh_models(self) -> None:
        eid = self.eid()
        if eid not in ("gemini", "openai"):
            return
        key = self.app.secrets.get(secret_name(eid))
        self.b_models.setEnabled(False)
        self.models_info.setText(tr("در حال دریافت فهرست مدل‌ها از سرور رسمی…"))
        import threading

        def work():
            self.models_ready.emit(eid, self.studio.catalog.refresh(eid, key))
        threading.Thread(target=work, name="transia-model-list", daemon=True).start()

    def _models_done(self, eid: str, res) -> None:
        self.b_models.setEnabled(True)
        if eid != self.eid():
            return
        self._fill_models()
        if res.ok:
            extra = tr(' مدل جدید: {0}.').format(tr('، ').join(res.added)) if res.added else tr(" مدل جدیدی نبود.")
            self.models_info.setText(tr('{0} مدل گفتاری از سرور دریافت شد.{1} (مدل جدید انتخاب نمی\u200cشود؛ خودتان انتخاب کنید.) {2}\n').format(res.found, extra, res.note) + self.models_info.text())
        else:
            self.models_info.setText(tr('به\u200cروزرسانی ناموفق بود: {0}\nفهرست قبلی حفظ شد.\n').format(res.error) + self.models_info.text())

    def _clear_cache(self) -> None:
        n = self.studio.cache.clear()
        self.cache_info.setText(tr('{0} فایل پاک شد. حجم کش: {1}').format(n, fmt_size(self.studio.cache.size())))

    # ---- voices -----------------------------------------------------------------------------------------------------------
    def _refresh_voices(self) -> None:
        if self.eid():
            self.voice_note.setText(tr("در حال دریافت فهرست صداها…"))
            self.studio.refresh_voices(self.eid())

    def _voices_ready(self, eid: str, vl, err: str) -> None:
        if eid != self.eid():
            return
        if err:
            self.voice_note.setText(err)
            return
        self._fill_voices()

    def _fill_voices(self) -> None:
        eid = self.eid()
        vl = self.studio.voice_cache.get(eid)
        self.voice.clear()
        if vl is None:
            return
        g = self.gender.currentData()
        chosen = self.cfg.engine(eid)["voice"]
        for v in vl.voices:
            if g and v.gender and v.gender != g:
                continue
            if g and not v.gender:
                continue
            tag = {"male": " ♂", "female": " ♀"}.get(v.gender, "")
            self.voice.addItem(f"{v.name}{tag}" + (f"  [{v.locale}]" if v.locale else ""), v.id)
        i = self.voice.findData(chosen)
        if i >= 0:
            self.voice.setCurrentIndex(i)
        elif self.voice.count() and not self._loading:
            usual = self.voice.findData(default_voice(self.studio.lang()))             # the one used so far, if listed
            self.voice.setCurrentIndex(max(0, usual))
            self.cfg.set_engine(eid, "voice", self.voice.currentData())                # a real voice must be selected
        self.voice_note.setText(vl.note or (tr('{0} صدا').format(self.voice.count()) if self.voice.count() else tr("صدایی با این فیلتر پیدا نشد.")))

    def _test_target(self) -> None:
        """A ready-made sentence in the language of the translation, spoken with its voice."""
        self.studio.speak_manual(sample_for(str(self.app.settings.get("general.tgt_lang", "fa"))))

    def _test_source(self) -> None:
        self.studio.speak_manual(sample_for(str(self.app.settings.get("general.src_lang", "en"))), "source")

    def _rt_refresh(self) -> None:
        if self.rt is None:
            return
        busy = self.rt.progress.state == "running"
        self.rt_info.setText(tr('موتور Piper (در فرایند جدا، با Python اختصاصی): {0}\nمجوز Piper: {1} — کد منبع: {2}').format(self.rt.status_text(), piper_lock.PIPER_LICENSE, piper_lock.PIPER_SOURCE))
        self.b_rt_install.setText(tr("نصب مجدد Piper") if self.rt.is_installed() or self.rt.python_exe.exists() else tr("نصب موتور Piper"))
        self.b_rt_install.setEnabled(not busy)
        self.b_rt_cancel.setEnabled(busy)
        self.b_rt_rm.setEnabled(not busy)

    def _rt_install(self) -> None:
        again = self.rt.is_installed() or self.rt.python_exe.exists()
        python_part = tr("یک محیط Python جدا (venv)") if IS_LINUX else tr('Python {0} قابل\u200cحمل از python.org').format(self.rt.python_spec['version'])
        if not confirm(self, tr("نصب موتور Piper"),
                       tr('حدود {0:.0f} MB دانلود می\u200cشود و در پوشه\u200cی داده\u200cهای Transia (جدا از برنامه) ذخیره می\u200cشود:\n• {1}\n• Piper {2} و وابستگی\u200cها (onnxruntime، numpy، …) از PyPI رسمی\nPiper با مجوز {3} منتشر شده است (کد منبع: {4}). این بسته جزو برنامه\u200cی Transia نیست و فقط با تأیید شما دانلود می\u200cشود. ادامه می\u200cدهید؟').format(self.rt.total_size / 1048576, python_part, piper_lock.PIPER_VERSION, piper_lock.PIPER_LICENSE, piper_lock.PIPER_SOURCE), tr("دانلود و نصب"), danger=False):
            return
        self.studio.engines["piper"].shutdown()
        if again:
            try:
                self.rt.remove()
            except RuntimeError_ as exc:
                self.rt_info.setText(str(exc))
                return
        self.rt.start_install()
        self._rt_refresh()

    def _rt_check(self) -> None:
        self.rt_info.setText(tr("در حال بررسی اجرای Piper…"))
        import threading
        threading.Thread(target=lambda: self.rt_checked.emit(*self.rt.verify()), name="transia-piper-check", daemon=True).start()

    def _rt_remove(self) -> None:
        if confirm(self, tr("حذف موتور Piper"), tr("Python اختصاصی و Piper از رایانه حذف شوند؟ (مدل‌های صوتی دانلودشده نگه داشته می‌شوند.)"), tr("حذف")):
            self.studio.engines["piper"].shutdown()
            try:
                self.rt.remove()
            except RuntimeError_ as exc:
                self.rt_info.setText(str(exc))
                return
            self._rt_refresh()

    def _rt_on_progress(self, p) -> None:
        if p.state == "running" and p.total:
            self.bar.show()
            self.bar.setValue(min(1000, int(p.done * 1000 / p.total)))
            self.bar.setFormat(f"Piper: {p.step}" if IS_LINUX else f"Piper: {p.step} — {fmt_size(p.done)} / {fmt_size(p.total)}")
            return
        self.bar.hide()
        self._rt_refresh()
        if p.state == "error":
            self.rt_info.setText(self.rt_info.text() + "\n" + p.error)
        self._engine_changed() if self.eid() == "piper" else None

    # ---- offline models ----------------------------------------------------------------------------------------------------
    def _fetch_catalog(self) -> None:
        if self.piper is None:
            return
        self.model_info.setText(tr("در حال دریافت فهرست رسمی مدل‌ها…"))
        import threading

        def work():
            entries, note = self.piper.fetch_catalog(self.studio.lang())
            source = self.studio.source_lang()
            if "source" in self.studio.cfg()["read_what"] and source != self.studio.lang():
                entries = entries + self.piper.fetch_catalog(source, refresh=False)[0]
            self.catalog_ready.emit(entries, note)
        threading.Thread(target=work, name="transia-catalog", daemon=True).start()

    def _catalog_done(self, entries, note: str) -> None:
        self._catalog = entries
        self.model_info.setText((note + " " if note else "") + (tr('{0} مدل در فهرست رسمی هست.').format(len(entries)) if entries else tr("مدلی برای این زبان در فهرست رسمی پیدا نشد.")))
        self._table()

    def _table(self) -> None:
        if self.piper is None:
            return
        inst = {m.key: m for m in self.piper.installed()}
        rows = [(e.key, e.name, e.quality, e.size, e) for e in self._catalog]
        known = {r[0] for r in rows}
        rows += [(m.key, m.name, m.quality, m.size, None) for k, m in inst.items() if k not in known]
        self.table.setRowCount(len(rows))
        for r, (key, name, qual, size, _e) in enumerate(rows):
            pr = self.piper.progress(key)
            if key in inst:
                status = tr("نصب‌شده ✓")
            elif pr and pr.state in ("running", "paused", "error"):
                status = {"running": tr("در حال دانلود"), "paused": tr("متوقف‌شده"), "error": tr("خطا")}[pr.state]
            else:
                status = tr("دانلود نشده")
            for c, txt in enumerate((f"{name}  ({key})", qual, fmt_size(size), status)):
                it = QTableWidgetItem(txt)
                it.setData(Qt.ItemDataRole.UserRole, key)
                self.table.setItem(r, c, it)
        self.model_info.setText((self.model_info.text().split("\n")[0]) + tr('\nفضای اشغال\u200cشده توسط مدل\u200cها: {0}').format(fmt_size(self.piper.disk_usage())))

    def _sel_key(self) -> str | None:
        r = self.table.currentRow()
        it = self.table.item(r, 0) if r >= 0 else None
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def _entry(self, key):
        return next((e for e in self._catalog if e.key == key), None)

    def _download(self) -> None:
        key = self._sel_key()
        e = self._entry(key) if key else None
        if e is None:
            self.model_info.setText(tr("یک مدل از فهرست رسمی را انتخاب کنید (در صورت نبود فهرست، «دریافت فهرست رسمی» را بزنید)."))
            return
        ok, msg = self.piper.check_compat(e)
        if not ok:
            self.model_info.setText(msg)
            return
        if self.piper.progress(key) is None or self.piper.progress(key).state != "paused":
            if not confirm(self, tr("دانلود مدل"), tr('مدل «{0}» ({1}) حدود {2} حجم دارد و در پوشه\u200cی داده\u200cهای Transia ذخیره می\u200cشود.\n{3}\nمجوز استفاده طبق «کارت مدل» همین مدل است (دکمه\u200cی «مجوز و کارت مدل»). دانلود شود؟').format(e.name, e.quality, fmt_size(e.size), msg), tr("دانلود"), danger=False):
                return
        try:
            self.piper.start(e)
        except ModelError as exc:
            self.model_info.setText(str(exc))
        self._table()

    def _pause_dl(self) -> None:
        if key := self._sel_key():
            self.piper.pause(key)

    def _delete_model(self) -> None:
        key = self._sel_key()
        if key and confirm(self, tr("حذف مدل"), tr('مدل «{0}» از رایانه حذف شود؟').format(key), tr("حذف")):
            try:
                self.piper.delete(key)
            except ModelError as exc:
                self.model_info.setText(str(exc))
            self._table()

    def _show_card(self) -> None:
        e = self._entry(self._sel_key() or "")
        if e is None:
            self.model_info.setText(tr("برای دیدن مجوز، یک مدل از فهرست رسمی را انتخاب کنید."))
            return
        import threading

        def work():
            try:
                self.card_ready.emit(e.name, self.piper.model_card(e))
            except ModelError as exc:
                self.card_ready.emit(e.name, f"{exc}\n{self.piper.card_url(e)}")
        threading.Thread(target=work, name="transia-card", daemon=True).start()

    def _card_done(self, name: str, text: str) -> None:
        show_text(self, tr('کارت مدل — {0}').format(name), text)

    def _on_progress(self, p) -> None:
        sel = self._sel_key()
        if p.state == "running" and p.total:
            self.bar.show()
            self.bar.setValue(int(p.done * 1000 / p.total))
            self.bar.setFormat(f"{p.key}: {fmt_size(p.done)} / {fmt_size(p.total)}")
        else:
            self.bar.hide()
            if p.state == "error":
                self.model_info.setText(p.error)
        if p.state != "running":
            self._table()
