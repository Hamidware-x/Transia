"""Listen -> cut into utterances -> speech-to-text -> translate -> show / speak. All heavy work is off the GUI thread."""
from __future__ import annotations

import logging
import queue
import threading
import time
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, Signal

from ..i18n import tr
from .capture import AudioCapture, AudioError
from .chrome import BROWSERS, ChromeSession, find_chrome
from .stt import CloudStt, SttError, locale_for
from .vad import Segmenter
from .whisper import LocalWhisper

log = logging.getLogger("transia.audio")
DEFAULTS = {"source": "system", "backend": "local", "whisper_model": "base", "openai_url": "https://api.openai.com/v1",
            "openai_model": "gpt-4o-mini-transcribe", "azure_region": "", "silence_ms": 400, "speed": "normal", "sensitivity": 2,
            "show_original": False, "rate_guard": False, "hide_window": True}
GUARD_GAP = 2.5                  # with the 429 guard on: at least this long between two translation requests
MAX_BACKLOG = 3                  # older sound is dropped: a subtitle that is a minute late helps nobody
# how long a piece of speech may get: (cut at the next breath after, cut anyway after) seconds
SPEEDS = {"fast": (1.5, 3.5), "normal": (2.5, 5.0), "accurate": (4.0, 9.0)}


class AudioTranslator(QObject):
    running_changed = Signal(bool)
    heard = Signal(str)                       # recognised text (for the settings page)
    translated = Signal(object)               # BlockResult
    failed = Signal(str)                      # message for the user
    status = Signal(str)

    def __init__(self, data_dir: str | Path, settings, secrets, translate: Callable[[str], object],
                 muted: Callable[[], bool] = lambda: False, parent=None, *, capture_factory=None, stt_factory=None,
                 clock=time.monotonic, chrome_factory=None, keyless: Callable[[], bool] = lambda: False):
        super().__init__(parent)
        self.settings, self.secrets, self._translate, self._muted, self._clock = settings, secrets, translate, muted, clock
        self._keyless = keyless
        self.whisper = LocalWhisper(data_dir, lambda: str(self.get("whisper_model")))
        self._capture_factory = capture_factory or (lambda: AudioCapture(str(self.get("source"))))
        self._stt_factory = stt_factory or self._make_stt
        self._chrome_factory = chrome_factory or ChromeSession
        self._data_dir = Path(data_dir)
        self._capture = None                  # the recorder, or the Chrome session in "chrome" mode
        self._stop = threading.Event()
        self._stop.set()

    def get(self, key: str):
        if key == "backend":                                  # not chosen yet: Google without a key if possible
            return self.settings.get("audio.backend", None) or ("chrome" if find_chrome() else DEFAULTS[key])
        return self.settings.get(f"audio.{key}", DEFAULTS[key])

    def _make_stt(self):
        backend = str(self.get("backend"))
        if backend == "local":
            return self.whisper
        return CloudStt(backend, self.secrets, self.settings.get)

    @property
    def running(self) -> bool:
        return not self._stop.is_set()

    def _start_chrome(self) -> bool:
        texts: queue.Queue = queue.Queue()
        stop = threading.Event()

        def on_text(text: str) -> None:
            if not stop.is_set():
                texts.put(text)

        def on_error(message: str, fatal: bool) -> None:
            if not stop.is_set():
                self.failed.emit(message)
                if fatal:
                    self.stop()

        session = self._chrome_factory(self._data_dir, locale_for(str(self.settings.get("general.src_lang", "en"))),
                                       str(self.get("source")), on_text, on_error, self._muted,
                                       browser=str(self.get("backend")), speed=str(self.get("speed")),
                                       hide=bool(self.get("hide_window")))
        try:
            session.check()
            self._capture, self._stop = session, stop         # before start: an early error can already stop us
            session.start()
        except SttError as exc:
            self._capture = None
            stop.set()
            self.failed.emit(str(exc))
            return False
        threading.Thread(target=self._process_texts, args=(texts, stop), name="transia-stt", daemon=True).start()
        self.running_changed.emit(True)
        self.status.emit(tr("زیرنویس زنده شروع شد"))
        return True

    def _process_texts(self, texts: queue.Queue, stop: threading.Event) -> None:
        """Translation runs beside recognition. When it falls behind, the waiting pieces are translated together."""
        last = None
        while not stop.is_set():
            try:
                pieces = [texts.get(timeout=0.2)]
            except queue.Empty:
                continue
            if last is not None and self.get("rate_guard") and self._keyless():
                wait = last + GUARD_GAP - self._clock()
                if wait > 0 and stop.wait(wait):              # what arrives meanwhile goes into the same request
                    return
            last = self._clock()
            while not texts.empty():
                pieces.append(texts.get_nowait())
            text = " ".join(pieces[-8:])
            self.heard.emit(text)
            try:
                result = self._translate(text)
                if not stop.is_set():
                    self.translated.emit(result)
            except Exception:
                log.exception("audio translation")
                self.failed.emit(tr("خطای غیرمنتظره در زیرنویس زنده (جزئیات در فایل گزارش)."))

    def start(self) -> bool:
        if self.running:
            return True
        if self.get("backend") in BROWSERS and self._stt_factory == self._make_stt:
            return self._start_chrome()
        try:
            stt = self._stt_factory()
            stt.check()
            capture = self._capture_factory()
            capture.start()
        except (AudioError, SttError) as exc:
            self.failed.emit(str(exc))
            return False
        self._capture, self._stop = capture, threading.Event()
        clips: queue.Queue = queue.Queue()
        stop = self._stop
        threading.Thread(target=self._listen, args=(capture, clips, stop), name="transia-listen", daemon=True).start()
        threading.Thread(target=self._process, args=(stt, clips, stop), name="transia-stt", daemon=True).start()
        self.running_changed.emit(True)
        self.status.emit(tr("زیرنویس زنده شروع شد"))
        return True

    def stop(self) -> None:
        if not self.running:
            return
        self._stop.set()
        capture, self._capture = self._capture, None
        if capture is not None:
            capture.stop()
        self.running_changed.emit(False)
        self.status.emit(tr("زیرنویس زنده متوقف شد"))

    def shutdown(self) -> None:
        self.stop()
        self.whisper.shutdown()

    def _listen(self, capture, clips: queue.Queue, stop: threading.Event) -> None:
        soft, longest = SPEEDS.get(str(self.get("speed")), SPEEDS["normal"])
        seg = Segmenter(int(self.get("silence_ms")), longest, sensitivity=int(self.get("sensitivity")), soft_s=soft)
        muted_until = 0.0
        try:
            while not stop.is_set():
                chunk = capture.read()
                if not chunk:
                    break
                if self._muted():                             # our own voice must not be translated again
                    muted_until = self._clock() + 0.5
                if self._clock() < muted_until:
                    seg.reset()
                    continue
                clip = seg.feed(chunk)
                if clip:
                    while clips.qsize() >= MAX_BACKLOG:
                        try:
                            clips.get_nowait()
                        except queue.Empty:
                            break
                    clips.put(clip)
        except AudioError as exc:
            if not stop.is_set():
                self.failed.emit(str(exc))
                self.stop()
        finally:
            clips.put(None)

    def _process(self, stt, clips: queue.Queue, stop: threading.Event) -> None:
        texts: queue.Queue = queue.Queue()
        threading.Thread(target=self._process_texts, args=(texts, stop), name="transia-translate", daemon=True).start()
        errors = 0
        while True:
            clip = clips.get()
            if clip is None or stop.is_set():
                return
            try:
                text = stt.transcribe(clip, str(self.settings.get("general.src_lang", "en")))
                errors = 0
                if text and not stop.is_set():
                    texts.put(text)
            except SttError as exc:
                errors += 1
                self.failed.emit(str(exc))
                if errors >= 3:                               # wrong key, no internet ...: stop instead of repeating it
                    self.stop()
                    return
            except Exception:
                log.exception("audio translation")
                self.failed.emit(tr("خطای غیرمنتظره در زیرنویس زنده (جزئیات در فایل گزارش)."))
