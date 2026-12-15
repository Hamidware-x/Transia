"""TransiaApp: wires settings, secrets, banks, engines, capture, OCR, runner, overlay and hotkeys.

All long work (OCR provider benchmark, engine check, translation, capture) runs off the GUI
thread; the GUI only reacts to Qt signals.
"""
from __future__ import annotations

import collections
import logging
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication

from .i18n import tr
from .audio.translator import AudioTranslator

from .capture.backends import CaptureManager, MonitorSource, MssBackend
from .capture.base import is_black
from .ocr import copytext
from .ocr.copytext import CopyOcrError
from .ocr.rapid import RapidOcrEngine
from .core.config import Settings
from .core.engine_factory import build_engine
from .core.hotkeys import HotkeyManager
from .core.profiles import ProfileManager
from .core.prompts import PromptStore
from .core.textfilter import build_filter
from .core.regions import RegionStore, region_from_client, region_from_pixels, resolve
from .core.runner import LiveRunner, RunnerEvents
from .core.secrets import SecretStore
from .core.service import BlockResult, SentenceResult, TranslationService
from .core.speaker import SpeakerColors
from .core.tm import BankManager
from .core.updater import UpdateController
from .ocr.base import OcrResult
from .ocr.select import cache_entry, select_engine
from .ocr import rapid
from .ocr.rapid import available_providers
from .linux import IS_LINUX
from .linux.capture import PortalCapture
from .linux.hotkeys import PortalHotkeys
from .overlay.manager import OverlayManager
from .overlay.selector import RegionSelector
from .tts.studio import SpeechStudio
from . import __version__

ACTIONS = ("toggle_live", "select_region", "translate_once", "toggle_overlay", "pause", "open_settings",
           "stop_speech", "toggle_listen", "copy_text")


class _OcrProxy:
    """Lets the runner exist before the OCR benchmark finished; reads fail loudly until then."""

    def __init__(self, app: "TransiaApp"):
        self.app = app

    def read(self, frame) -> OcrResult:
        eng = self.app.ocr_engine
        if eng is None:
            raise RuntimeError(tr("OCR هنوز آماده نیست."))
        return eng.read(frame)


class TransiaApp(QObject):
    hotkey_action = Signal(str)
    text_scanned = Signal(str, str)               # text copied from the screen, error message
    _scan_done = Signal(str, str)
    status = Signal(str)                    # human-readable one-liners for the UI
    ocr_ready = Signal(str)                 # provider summary
    engine_checked = Signal(bool, str)
    live_changed = Signal(bool)
    regions_changed = Signal()
    hotkeys_applied = Signal(dict)
    profile_changed = Signal()              # the active game profile switched
    profiles_changed = Signal()             # profiles were created / deleted

    def __init__(self, data_dir: str | Path, *, capture=None, ocr_engine=None, hotkey_api_factory=None,
                 http=None, start_hotkeys: bool = True, monitors=None, parent=None):
        super().__init__(parent)
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.settings = Settings(self.dir / "settings.json")
        self.secrets = SecretStore(self.dir / "secrets.json")
        self.banks = BankManager(self.dir / "banks")
        self.prompts = PromptStore(self.dir / "prompts.json")
        self.regions = RegionStore(self.settings)
        self.profiles = ProfileManager(self.settings, self.banks, self.prompts, self.regions)
        self.regions.migrate()                              # regions from older versions -> the profile active now
        self.profiles.migrate()
        self._loading_profile = False
        self.speech = SpeechStudio(self.dir, self.settings, self.secrets, self.profiles, parent=self)   # idle until the user enables it
        self.updates = UpdateController(self.settings, __version__, parent=self)
        self._filter_cache: tuple = ((), lambda t: t)
        self.colors = SpeakerColors(self.settings.get("speakers.colors", {}), enabled=bool(self.settings.get("speakers.enabled", True)))
        self._http = http
        self._monitors = monitors or MonitorSource()
        if capture is None and IS_LINUX:
            capture = PortalCapture(self.dir / "portal_tokens.json", self._monitors,
                                    key=lambda: self.settings.get("general.game", "") or "",
                                    mode=self.settings.get("capture.mode", "auto"))
        self.capture = capture or CaptureManager(self.settings.get("capture.mode", "auto"), self.settings.get("capture.window_title", ""),
                                                 self.settings.get("capture.window_exe", ""), monitors=self._monitors)
        self.ocr_engine = ocr_engine
        self.ocr_summary = "" if ocr_engine is None else tr("تزریق‌شده")
        self._ocr_thread: threading.Thread | None = None
        self._engine = None
        self._engine_key = None
        self._context = collections.deque(maxlen=4)
        self.api_ok: bool | None = None
        self.api_message = ""
        self.live = False

        self.service = TranslationService(self.current_engine, self._game_bank(), [self.banks.open("")],
                                          store=lambda: not self.settings.get("general.tm_no_save", False),
                                          src_lang=self.settings.get("general.src_lang", "en"),
                                          tgt_lang=self.settings.get("general.tgt_lang", "fa"),
                                          offline_only=bool(self.settings.get("general.offline_only", False)),
                                          min_letters=int(self.settings.get("ocr.min_letters", 3)))
        self.overlay = OverlayManager(self.settings, self.colors, self._monitors, self)
        self.runner = self._make_runner()
        self.overlay.blocked = self._uncoverable_rects
        self.overlay.position_unknown = lambda: getattr(self.capture, "position_unknown", False)
        self.speech.policy_changed.connect(lambda: self.overlay.clear_all() if self.speech.subtitles_suppressed() else None)
        self.listener = AudioTranslator(self.dir, self.settings, self.secrets, self._translate_heard,
                                        muted=lambda: self.speech.state == "playing", parent=self, keyless=lambda: bool(getattr(self.current_engine(), "unofficial", False)))
        self.listener.translated.connect(self._on_heard)
        self.listener.failed.connect(lambda m: self.status.emit(m))
        self.listener.status.connect(lambda m: self.status.emit(m))
        self.selector = RegionSelector(self)
        self.selector.finished.connect(self._on_selected)
        self._pending_select = "region"
        self._edit_id = None
        self._selection_waiting = False
        self._seed_profile_capture()
        if IS_LINUX and hotkey_api_factory is None:
            self.hotkeys = PortalHotkeys(lambda a: self.hotkey_action.emit(a))
        else:
            self.hotkeys = HotkeyManager(lambda a: self.hotkey_action.emit(a), hotkey_api_factory)
        self.hotkey_action.connect(self.handle_action)
        self._copy_engine = None
        self._scan_done.connect(self._finish_scan, Qt.ConnectionType.QueuedConnection)
        self._capture_timer = QTimer(self)
        self._capture_timer.setSingleShot(True)
        self._capture_timer.setInterval(150)
        self._capture_timer.timeout.connect(self._apply_capture_settings)
        self.settings.on_change(self._on_setting)
        if start_hotkeys:
            self.apply_hotkeys()

    # ---- engine / banks / prompt ------------------------------------------------------------------
    def current_engine(self):
        eid = self.settings.get("general.engine", "gemini")
        key = (eid, repr(self.settings.get(f"engines.{eid}")), self.secrets.get(eid))
        if key != self._engine_key:
            self._engine = build_engine(eid, self.settings, self.secrets, self._http)
            self._engine_key = key
        return self._engine

    def _game_bank(self):
        return self.banks.open(self.settings.get("general.game", ""))

    def _translate_kwargs(self) -> dict:
        eid, game = self.settings.get("general.engine", ""), self.settings.get("general.game", "")
        return {"style_prompt": self.prompts.resolve(eid, game).text, "game": game,
                "detect_separator": bool(self.settings.get("speakers.detect_separator", True)),
                "known_speakers": list((self.settings.get("speakers.colors", {}) or {}).keys()),
                "context_lines": list(self._context)}

    def _on_translation(self, rid, result, rect, source) -> None:
        for s in result.sentences:
            if s.translation and s.origin != "skipped":
                self._context.append(s.source)
        try:
            self.speech.on_translation(result)               # independent of the subtitle: never breaks translation
        except Exception:
            import logging
            logging.getLogger("transia.tts").exception("speech studio")
        if self.speech.subtitles_suppressed():               # 'read only' mode: the text goes to the speech studio, not on screen
            return
        self.overlay.show(rid, result, rect, source)

    # ---- audio translation --------------------------------------------------------------------------------------
    def toggle_listen(self) -> None:
        self.listener.stop() if self.listener.running else self.listener.start()

    def _translate_heard(self, text: str):
        """Called on the recognition thread."""
        kwargs = {**self._translate_kwargs(), "detect_separator": False, "known_speakers": []}
        return self.service.translate_block(text, **kwargs)

    def _audio_rect(self) -> tuple:
        """Where the spoken subtitle goes: the lower part of the chosen monitor."""
        mons = self._monitors()
        index = int(self.settings.get("audio.monitor", 0) or 0)
        m = mons[index] if 0 <= index < len(mons) else mons[0]
        return (m.left + m.width // 10, m.top + int(m.height * 0.78), m.width * 8 // 10, m.height // 8)

    def _on_heard(self, result) -> None:
        if not result.translation:
            if result.error:
                self.status.emit(result.error)
            return
        shown = result
        if self.settings.get("audio.show_original", False):
            original = " ".join(s.source for s in result.sentences)
            text = f"{result.translation}\n\u202a{original}\u202c"
            shown = BlockResult(speaker=None, sentences=[SentenceResult(original, text, "engine")])
        for s in result.sentences:
            if s.translation and s.origin != "skipped":
                self._context.append(s.source)
        try:
            self.speech.on_translation(result)
        except Exception:
            import logging
            logging.getLogger("transia.tts").exception("speech studio")
        if not self.speech.subtitles_suppressed() and self._monitors():
            self.overlay.show("once-audio", shown, self._audio_rect(), "")

    def _make_runner(self) -> LiveRunner:
        ev = RunnerEvents(on_translation=self._on_translation, on_clear=self.overlay.clear,
                          on_status=lambda m: self.status.emit(m))
        return LiveRunner(capture=self.capture, ocr=_OcrProxy(self), service=self.service, regions=self.regions.enabled,
                          monitors=self._monitors, events=ev,
                          poll_s=int(self.settings.get("ocr.poll_ms", 120)) / 1000,
                          min_gap_s=int(self.settings.get("ocr.min_gap_ms", 150)) / 1000,
                          hold_s=int(self.settings.get("display.hold_ms", 700)) / 1000,
                          text_diff=int(self.settings.get("ocr.text_diff", 3)),
                          min_letters=int(self.settings.get("ocr.min_letters", 3)),
                          translate_kwargs=self._translate_kwargs, client_rect=lambda: self.capture.client_rect(),
                          text_filter=self._filter_text)

    # ---- profiles ------------------------------------------------------------------------------------------------
    def _filter_text(self, text: str) -> str:
        """Remove this profile's ignore-words from OCR text (compiled once per word list)."""
        key = (tuple(self.profiles.ignore_words()), *self.profiles.ignore_options())
        if key != self._filter_cache[0]:
            self._filter_cache = (key, build_filter(list(key[0]), key[1], key[2]))
        return self._filter_cache[1](text)

    def _seed_profile_capture(self) -> None:
        """First run with profiles: the game window chosen so far becomes the active profile's window."""
        d = self.profiles.data()
        if "window_title" not in d and (self.settings.get("capture.window_title") or self.settings.get("capture.window_exe")):
            self.profiles.set_data("window_title", self.settings.get("capture.window_title", ""))
            self.profiles.set_data("window_exe", self.settings.get("capture.window_exe", ""))

    def _load_profile_capture(self) -> None:
        d = self.profiles.data()
        self._loading_profile = True
        try:
            self.settings.set("capture.window_title", d.get("window_title", ""), save=False)
            self.settings.set("capture.window_exe", d.get("window_exe", ""), save=False)
        finally:
            self._loading_profile = False

    def create_profile(self, name: str, activate: bool = True) -> str:
        n = self.profiles.create(name)
        self.profiles_changed.emit()
        if activate:
            self.profiles.set_active(n)
        return n

    def delete_profile(self, name: str, delete_bank: bool = False) -> dict:
        info = self.profiles.delete(name, delete_bank)
        self.overlay.clear_all()
        self.profiles_changed.emit()
        self.regions_changed.emit()
        return info

    # ---- settings reactions --------------------------------------------------------------------------
    def _on_setting(self, key: str) -> None:
        if key == "general.game":
            self.service.set_memories(self._game_bank(), [self.banks.open("")])
            self._context.clear()
            self._load_profile_capture()                      # this game's window ...
            self.runner.clear_all()                           # ... and its regions replace the previous game's
            self.overlay.clear_all()
            self.speech.on_profile_changed()
            self.profile_changed.emit()
            self.regions_changed.emit()
        elif key == "general.offline_only":
            self.service.offline_only = bool(self.settings.get(key))
        elif key in ("general.src_lang", "general.tgt_lang"):
            self.service.src_lang = self.settings.get("general.src_lang", "en")
            self.service.tgt_lang = self.settings.get("general.tgt_lang", "fa")
        elif key == "ocr.poll_ms":
            self.runner.poll_s = int(self.settings.get(key)) / 1000
        elif key == "ocr.min_gap_ms":
            self.runner.min_gap_s = int(self.settings.get(key)) / 1000
        elif key == "display.hold_ms":
            self.runner.hold_s = int(self.settings.get(key)) / 1000
        elif key == "ocr.text_diff":
            self.runner.text_diff = int(self.settings.get(key))
        elif key.startswith("capture."):
            if not self._loading_profile and key in ("capture.window_title", "capture.window_exe"):
                self.profiles.set_data(key.split(".")[1], self.settings.get(key, ""))      # remembered for THIS profile
            self._capture_timer.start()                       # several capture.* keys change together: apply once
        elif key.endswith((".models", ".models_at")):
            pass                                                # a refreshed model list changes nothing about the connection
        elif key.startswith("general.engine") or key.startswith("engines."):
            self.api_ok, self.api_message = None, ""
            self.warm_engine()

    def _apply_capture_settings(self) -> None:
        self.capture.configure(self.settings.get("capture.mode", "auto"), self.settings.get("capture.window_title", ""),
                               self.settings.get("capture.window_exe", ""))
        self.runner.clear_all()                               # old geometry/surface: re-read everything

    # ---- OCR -------------------------------------------------------------------------------------------
    def start_ocr_selection(self) -> None:
        """Benchmark/choose the OCR provider in the background (first start takes a few seconds)."""
        if self.ocr_engine is not None or (self._ocr_thread and self._ocr_thread.is_alive()):
            return

        def work():
            try:
                rapid.set_threads(int(self.settings.get("ocr.threads", 0) or 0))
                have = available_providers()
                sel = select_engine(self.settings.get("ocr.provider", "auto"), self.settings.get("ocr.provider_cache", {}))
                if sel.engine is None:
                    self.ocr_summary = tr("OCR راه‌اندازی نشد: ") + sel.summary()
                else:
                    self.ocr_engine = sel.engine
                    self.ocr_summary = f"{sel.engine.info()}  ({sel.summary()})"
                    if not sel.from_cache and self.settings.get("ocr.provider", "auto") == "auto":
                        self.settings.set("ocr.provider_cache", cache_entry(sel, have))
            except Exception as exc:
                self.ocr_summary = tr('OCR راه\u200cاندازی نشد: {0}').format(exc)
            self.ocr_ready.emit(self.ocr_summary)
        self._ocr_thread = threading.Thread(target=work, name="transia-ocr-init", daemon=True)
        self._ocr_thread.start()

    def warm_engine(self) -> None:
        """Open the connection to the translation service in the background so the first subtitle is not slowed
        down by the TLS handshake."""
        def work():
            try:
                eng = self.current_engine()
                if eng is not None and not self.settings.get("general.offline_only", False):
                    eng.warm()
            except Exception:
                pass
        threading.Thread(target=work, name="transia-warm", daemon=True).start()

    # ---- engine check -----------------------------------------------------------------------------------
    def check_engine(self) -> None:
        def work():
            eng = self.current_engine()
            if eng is None:
                self.api_ok, self.api_message = False, tr("موتور انتخاب‌شده فعال/تنظیم نشده است.")
            else:
                try:
                    out = eng.check()
                    self.api_ok, self.api_message = bool(out), (tr('متصل ✓  نمونه: {0}').format(out) if out else tr("پاسخ خالی"))
                except Exception as exc:
                    self.api_ok, self.api_message = False, str(exc)
            self.engine_checked.emit(bool(self.api_ok), self.api_message)
        threading.Thread(target=work, name="transia-engine-check", daemon=True).start()

    # ---- live control -----------------------------------------------------------------------------------------
    def start_live(self) -> bool:
        if self.ocr_engine is None:
            self.status.emit(tr("OCR هنوز آماده نیست؛ چند ثانیه دیگر دوباره امتحان کنید."))
            self.start_ocr_selection()
            return False
        if not self.regions.enabled():
            self.status.emit(tr("هیچ محدوده‌ی فعالی تعریف نشده است. ابتدا یک محدوده انتخاب کنید."))
            return False
        self.warm_engine()
        if hasattr(self.capture, "ensure_started"):
            self.capture.reset_error()
            self.capture.ensure_started()                 # opens the system's share dialog the first time
        self.runner.resume()
        self.runner.start()
        self.live = True
        self.live_changed.emit(True)
        return True

    def stop_live(self) -> None:
        self.runner.stop()
        self.runner = self._make_runner()                 # a stopped runner cannot restart: build a fresh one
        self.overlay.clear_all()
        self.live = False
        self.live_changed.emit(False)

    def toggle_live(self) -> None:
        self.stop_live() if self.live else self.start_live()

    # ---- hotkeys -----------------------------------------------------------------------------------------------
    def apply_hotkeys(self) -> dict:
        st = self.hotkeys.set_bindings({a: self.settings.get(f"hotkeys.{a}", "") for a in ACTIONS})
        self.hotkeys_applied.emit(st)
        return st

    def handle_action(self, action: str) -> None:
        if action == "toggle_live":
            self.toggle_live()
        elif action == "select_region":
            self.begin_selection("region")
        elif action == "translate_once":
            self.begin_selection("once")
        elif action == "copy_text":
            self.begin_selection("copy")
        elif action == "toggle_overlay":
            self.status.emit(tr("ترجمه نمایش داده می‌شود") if self.overlay.toggle() else tr("ترجمه پنهان شد"))
        elif action == "pause":
            if not self.live:
                return
            self.runner.resume() if self.runner.paused else self.runner.pause()
            self.status.emit(tr("متوقف شد") if self.runner.paused else tr("ادامه یافت"))
        elif action == "stop_speech":
            self.speech.stop()
            self.status.emit(tr("پخش صدا متوقف شد"))
        elif action == "toggle_listen":
            self.toggle_listen()
        elif action in ("open_settings", "show"):
            self.status.emit("open_settings")

    # ---- selection -----------------------------------------------------------------------------------------------
    def _uncoverable_rects(self) -> list:
        """Live regions, when the capture would read our own subtitle if it covered them."""
        if not self.live or not getattr(self.capture, "captures_overlay", False):
            return []
        mons = self._monitors()
        return [r for r in (resolve(g, mons, self.capture.client_rect()) for g in self.regions.enabled()) if r]

    def reselect_source(self) -> None:
        self.runner.clear_all()
        self.capture.reselect()

    def _when_capture_ready(self, then, deadline: float) -> None:
        """Wait, without freezing the UI, for the share dialog to be answered and a first frame to arrive."""
        state = self.capture.ensure_started()
        if state == "ready":
            QTimer.singleShot(600, then)                  # let the dialog disappear from the picture
        elif state == "error" or time.monotonic() > deadline:
            self._selection_waiting = False
            self.status.emit(self.capture.error or tr("ضبط صفحه آماده نشد."))
        else:
            QTimer.singleShot(200, lambda: self._when_capture_ready(then, deadline))

    def _screenshots(self) -> dict:
        if hasattr(self.capture, "screenshots"):
            return self.capture.screenshots(self._monitors())
        shots = {}
        try:
            be = MssBackend(self._monitors)
            for m in self._monitors():
                f = be.grab((m.left, m.top, m.width, m.height))
                shots[m.index] = None if f is None or is_black(f) else f
        except Exception as exc:
            self.status.emit(tr('گرفتن تصویر برای انتخاب محدوده ممکن نشد: {0}').format(exc))
        return shots

    def begin_selection(self, mode: str = "region", initial=None, region_id: str | None = None) -> None:
        """mode: 'region' (new persistent), 'once' (one-shot), 'edit' (replace the geometry of ``region_id``)."""
        if self.selector.active:
            return
        if hasattr(self.capture, "ensure_started") and self.capture.ensure_started() != "ready":
            if not self._selection_waiting:
                self._selection_waiting = True
                self.capture.reset_error()
                self._when_capture_ready(lambda: self.begin_selection(mode, initial, region_id), time.monotonic() + 120)
            return
        self._selection_waiting = False
        self._pending_select = mode
        self._edit_id = region_id
        mons = self._monitors()
        existing = []
        client = self.capture.client_rect()
        for r in self.regions.all():
            rr = resolve(r, mons, client)
            if rr:
                existing.append(rr)
        auto = mode == "once" and bool(self.settings.get("general.once_auto_confirm", True))
        hint = tr("ناحیه را بکشید؛ با رها کردن ماوس ترجمه می‌شود  •  Esc = لغو") if auto else None
        if mode == "copy":
            auto, hint = True, tr("دور متن کادر بکشید؛ با رها کردن ماوس متن خوانده می‌شود  •  Esc = لغو")
            existing = []
        self.selector.start(mons, self._screenshots(), existing, initial, auto, hint)

    def _on_selected(self, rect) -> None:
        if rect is None:
            return
        if self._pending_select == "copy":
            self.copy_text_from(rect)
            return
        if self._pending_select == "once":
            if self.ocr_engine is None:
                self.status.emit(tr("OCR هنوز آماده نیست."))
                return
            delay = 0.4 if IS_LINUX else 0.0              # the dimmed selector must be gone from the captured stream

            def once():
                time.sleep(delay)
                self.runner.translate_once(rect)
            threading.Thread(target=once, name="transia-once", daemon=True).start()
            return
        n = len(self.regions.all()) + 1
        reg = self._region_from_rect(rect, tr('محدوده {0}').format(n))
        if self._pending_select == "edit" and self._edit_id:
            old = next((r for r in self.regions.all() if r.id == self._edit_id), None)
            if old is not None:
                reg.id, reg.name, reg.enabled = old.id, old.name, old.enabled
                self.regions.update(reg)
                self.runner.invalidate_region(reg.id)
                self.regions_changed.emit()
                self.status.emit(tr('«{0}» به\u200cروز شد').format(reg.name))
                return
        self.regions.add(reg)
        self.regions_changed.emit()
        self.status.emit(tr('«{0}» ذخیره شد').format(reg.name))

    def copy_text_from(self, rect: tuple) -> None:
        """Read the text inside ``rect`` in the background; ``text_scanned(text, error)`` reports it."""
        self.status.emit(tr("در حال خواندن متن…"))
        delay = 0.4 if IS_LINUX else 0.0                  # the dimmed selector must be gone from the captured stream

        def work():
            try:
                time.sleep(delay)
                frame = self.runner.grab_once(rect)
                if frame is None:
                    raise CopyOcrError(tr("گرفتن تصویر صفحه ممکن نشد."))
                text = copytext.read(frame, self.settings, self.secrets, self._builtin_text, self._http)
                if not text:
                    raise CopyOcrError(tr("متنی در این ناحیه پیدا نشد."))
                self._scan_done.emit(text, "")
            except CopyOcrError as exc:
                self._scan_done.emit("", str(exc))
            except Exception:
                logging.getLogger("transia.ocr").exception("copy text")
                self._scan_done.emit("", tr("خواندن متن ممکن نشد (جزئیات در فایل گزارش)."))
        threading.Thread(target=work, name="transia-copy-ocr", daemon=True).start()

    def _builtin_text(self, frame) -> str:
        """The built-in OCR with room for a large selection (the live one shrinks pictures for speed)."""
        engine = self._copy_engine
        if engine is None:
            if self.ocr_engine is None or not isinstance(self.ocr_engine, RapidOcrEngine):
                if self.ocr_engine is None:
                    raise CopyOcrError(tr("OCR هنوز آماده نیست."))
                engine = self.ocr_engine
            else:
                rapid.set_threads(int(self.settings.get("ocr.threads", 0) or 0))
                engine = self._copy_engine = RapidOcrEngine("cpu", side_len=2400)
        return engine.read(frame).text

    def _finish_scan(self, text: str, error: str) -> None:
        if text and self.settings.get("copy_ocr.auto_copy", True):
            QGuiApplication.clipboard().setText(text)
        if not error:
            self.status.emit(tr("متن خوانده شد."))
        self.text_scanned.emit(text, error)

    def _region_from_rect(self, rect, name):
        client = self.capture.client_rect()
        if client is not None and self.settings.get("capture.mode", "auto") != "screen" and \
                client[0] <= rect[0] < client[0] + client[2] and client[1] <= rect[1] < client[1] + client[3]:
            return region_from_client(rect, client, name)
        return region_from_pixels(rect, self._monitors(), name)

    # ---- shutdown ----------------------------------------------------------------------------------------------------
    def shutdown(self) -> None:
        try:
            self.listener.shutdown()
            self.speech.shutdown()
            self.runner.stop()
        finally:
            self.hotkeys.stop()
            self.capture.close()
            self.overlay.clear_all()
            self.banks.close_all()
