"""Copy text from the screen, the Microsoft keyless engine, and the optional behaviours (all off by default)."""
import subprocess
import time
import types

import numpy as np
import pytest

pytest.importorskip("PySide6")

from transia.core.config import DEFAULTS, Settings  # noqa: E402
from transia.core.service import TranslationService  # noqa: E402
from transia.core.tm import TranslationMemory  # noqa: E402
from transia.engines.base import EngineContext  # noqa: E402
from transia.engines.errors import BadResponseError  # noqa: E402
from transia.engines.webtranslate import MicrosoftFreeEngine, reset_shared_state  # noqa: E402
from transia.ocr import copytext  # noqa: E402

FRAME = np.full((40, 120, 3), 20, np.uint8)


class Http:
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def post_json(self, url, body, headers=None, timeout=None):
        self.calls.append((url, body, headers or {}))
        return self.answer

    def warm(self, url):
        return True


def test_new_options_are_off_by_default():
    assert DEFAULTS["general"]["tm_no_save"] is False and DEFAULTS["display"]["once_until_click"] is False
    assert DEFAULTS["engines"]["microsoft_free"]["enabled"] is False


def test_microsoft_engine_request_and_answer():
    reset_shared_state()
    http = Http([{"translations": [{"text": "سلام", "to": "fa"}]}, {"translations": [{"text": "خداحافظ", "to": "fa"}]}])
    engine = MicrosoftFreeEngine(http)
    assert engine.translate_batch(["hello", "bye"], EngineContext("en", "fa")) == ["سلام", "خداحافظ"]
    url, body, _ = http.calls[0]
    assert url.startswith("https://edge.microsoft.com/translate/translatetext?from=en&to=fa") and body == ["hello", "bye"]
    assert engine.unofficial


def test_microsoft_engine_rejects_an_unexpected_answer():
    reset_shared_state()
    with pytest.raises(BadResponseError):
        MicrosoftFreeEngine(Http({"error": "nope"}), sleep=lambda s: None).translate_batch(["hello"], EngineContext("en", "fa"))


class Engine:
    id, model_name, uses_prompt, max_batch = "fake", "m", False, 8

    def __init__(self):
        self.calls = 0

    def translate_batch(self, texts, ctx):
        self.calls += 1
        return ["ترجمه " + t for t in texts]


def test_not_saving_writes_nothing_but_does_not_repeat_requests(tmp_path):
    bank, engine, save = TranslationMemory(tmp_path / "tm.sqlite"), Engine(), [False]
    service = TranslationService(lambda: engine, bank, store=lambda: save[0])
    for _ in range(3):
        assert service.translate_block("Open the door.").translation == "ترجمه Open the door."
    assert engine.calls == 1 and bank.get("Open the door.", "en", "fa") is None
    save[0] = True
    service.translate_block("Close the door.")
    assert bank.get("Close the door.", "en", "fa") is not None


def test_one_shot_stays_until_clicked(tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from transia.core.speaker import SpeakerColors
    from transia.core.regions import Monitor
    from transia.overlay.manager import OverlayManager
    app = QApplication.instance() or QApplication([])
    st = Settings(tmp_path / "s.json")
    st.set("display.once_until_click", True)
    st.set("display.once_seconds", 1)
    manager = OverlayManager(st, SpeakerColors({}), lambda: [Monitor(0, 0, 0, 1920, 1080)])
    result = types.SimpleNamespace(translation="سلام", speaker=None)
    manager.show("once", result, (100, 100, 300, 60))
    manager.show("region1", result, (100, 500, 300, 60))
    QTest.qWait(1300)
    once, live = manager.windows["once"], manager.windows["region1"]
    assert once.clickable and not live.clickable
    assert live.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    QTest.mouseClick(once, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert "once" not in manager.windows and "region1" in manager.windows
    manager.clear_all()
    app.processEvents()


def test_guard_spaces_translation_requests_only_when_on(tmp_path):
    import queue
    import threading
    from transia.audio import translator

    def run(guard, keyless):
        settings = types.SimpleNamespace(get=lambda k, d=None: guard if k == "audio.rate_guard" else d)
        sent = []
        listener = translator.AudioTranslator(tmp_path, settings, None, lambda t: sent.append((time.monotonic(), t)),
                                              keyless=lambda: keyless)
        texts, stop = queue.Queue(), threading.Event()
        thread = threading.Thread(target=listener._process_texts, args=(texts, stop))
        thread.start()
        texts.put("one")
        time.sleep(0.2)
        texts.put("two")
        time.sleep(0.1)
        texts.put("three")
        time.sleep(0.6)
        stop.set()
        thread.join(3)
        return [t for _, t in sent]

    original, translator.GUARD_GAP = translator.GUARD_GAP, 0.6
    try:
        assert run(True, True) == ["one", "two three"]
        assert run(False, True) == ["one", "two", "three"]
        assert run(True, False) == ["one", "two", "three"]           # an engine with a key is never slowed down
    finally:
        translator.GUARD_GAP = original


class Secrets(dict):
    def get(self, k):
        return super().get(k, "")


def settings(tmp_path, **values):
    st = Settings(tmp_path / "s.json")
    for k, v in values.items():
        st.set(k.replace("__", "."), v)
    return st


def test_copy_auto_prefers_the_built_in_engine_for_english(tmp_path, monkeypatch):
    monkeypatch.setattr(copytext, "tesseract_languages", lambda: {"fas", "eng"})
    monkeypatch.setattr(copytext, "tesseract", lambda frame, langs: "Helio world")
    assert copytext.read(FRAME, settings(tmp_path), Secrets(), lambda f: "Hello world") == "Hello world"


def test_copy_auto_uses_tesseract_for_persian(tmp_path, monkeypatch):
    monkeypatch.setattr(copytext, "tesseract_languages", lambda: {"fas", "eng"})
    monkeypatch.setattr(copytext, "tesseract", lambda frame, langs: "سلام دنیا")
    assert copytext.read(FRAME, settings(tmp_path), Secrets(), lambda f: "{cuwl") == "سلام دنیا"


def test_copy_without_tesseract(tmp_path, monkeypatch):
    monkeypatch.setattr(copytext, "tesseract_languages", lambda: set())
    assert copytext.read(FRAME, settings(tmp_path), Secrets(), lambda f: "abc") == "abc"
    with pytest.raises(copytext.CopyOcrError):
        copytext.read(FRAME, settings(tmp_path, copy_ocr__method="tesseract"), Secrets(), lambda f: "abc")


def test_tesseract_output_uses_persian_letters():
    def run(cmd, **kw):
        return subprocess.CompletedProcess(cmd, 0, "‏كتاب علي‎\n".encode(), b"")
    assert copytext.tesseract(FRAME, "fas", run=run) == "کتاب علی"


@pytest.mark.parametrize("method, answer", [
    ("gemini", {"candidates": [{"content": {"parts": [{"text": "read text"}]}}]}),
    ("openai", {"choices": [{"message": {"content": "read text"}}]}),
])
def test_copy_online(tmp_path, method, answer):
    http = Http(answer)
    st = settings(tmp_path, copy_ocr__method=method, engines__openai__model="vision-model")
    with pytest.raises(copytext.CopyOcrError):                              # no key yet: nothing is sent
        copytext.read(FRAME, st, Secrets(), lambda f: "", http)
    assert not http.calls
    assert copytext.read(FRAME, st, Secrets({method: "k"}), lambda f: "", http) == "read text"
    url, _, headers = http.calls[0]
    assert "k" not in url and any("k" in v for v in headers.values())


def test_copy_from_the_screen_reaches_the_clipboard(tmp_path, monkeypatch):
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication
    from tests.test_app import make_app
    qapp = QApplication.instance() or QApplication([])
    app, cap, ocr, _ = make_app(tmp_path, qapp)
    app.settings.set("copy_ocr.method", "builtin")
    monkeypatch.setattr(app, "_builtin_text", lambda frame: "copied words")
    monkeypatch.setattr(app.runner, "grab_once", lambda rect: FRAME)
    got = []
    app.text_scanned.connect(lambda text, error: got.append((text, error)))
    app.copy_text_from((0, 0, 100, 40))
    end = time.time() + 5
    while not got and time.time() < end:
        qapp.processEvents()
        time.sleep(0.02)
    assert got == [("copied words", "")] and QGuiApplication.clipboard().text() == "copied words"
    app.shutdown()


def test_hidden_window_is_only_asked_for_after_the_page_listens(tmp_path):
    from transia.audio.chrome import ChromeSession
    asked = []
    session = ChromeSession(tmp_path, "en-US", "mic", lambda t: None, lambda m, f: None, hide=True,
                            hider=lambda title, owner: asked.append(title) or True)
    session._proc = types.SimpleNamespace(pid=1)
    session._put_away()
    assert not asked
    session._hide_until = time.monotonic() + 5                             # what the "listening" event sets
    session._put_away()
    session._put_away()
    assert asked == ["Transia — "]
