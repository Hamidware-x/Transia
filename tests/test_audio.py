"""Audio translation with fake recorder, recogniser and translator (no sound device, no network)."""
import sys
import textwrap
import time
from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402

from tests.test_app import make_app, pump_until  # noqa: E402
from transia.audio.capture import CHUNK, AudioError, command  # noqa: E402
from transia.audio.stt import CloudStt, SttError, key_for, safe_base_url  # noqa: E402
from transia.audio.translator import AudioTranslator  # noqa: E402
from transia.audio.vad import Segmenter  # noqa: E402
from transia.audio.whisper import LocalWhisper  # noqa: E402
from transia.core.service import BlockResult, SentenceResult  # noqa: E402

LOUD = (np.sin(np.arange(CHUNK // 2) / 5) * 8000).astype(np.int16).tobytes()
QUIET = bytes(CHUNK)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def run(seg, chunks):
    return [c for c in (seg.feed(x) for x in chunks) if c]


def test_segmenter_cuts_at_a_pause_and_ignores_silence_and_clicks():
    assert run(Segmenter(), [QUIET] * 50) == []
    out = run(Segmenter(), [QUIET] * 5 + [LOUD] * 10 + [QUIET] * 8)
    assert len(out) == 1 and len(out[0]) == CHUNK * (3 + 10 + 4)      # lead-in, speech, the closing pause
    assert run(Segmenter(), [LOUD] + [QUIET] * 10) == []             # a single click


def test_segmenter_cuts_endless_speech():
    out = run(Segmenter(max_s=2), [LOUD] * 45)
    assert len(out) == 2 and all(len(c) == CHUNK * 20 for c in out)


def test_recorder_listens_to_the_speakers_by_default():
    cmd = command("system", which=lambda n: "/usr/bin/" + n)
    assert "--device=@DEFAULT_MONITOR@" in cmd and "--rate=16000" in cmd
    assert "--device=@DEFAULT_SOURCE@" in command("mic", which=lambda n: n)
    with pytest.raises(AudioError):
        command("system", which=lambda n: None)


class Secrets(dict):
    def get(self, k, d=""):
        return super().get(k, d)


def test_the_openai_key_never_goes_to_another_server():
    s = Secrets(openai="sk-real")
    assert key_for("openai", s) == "sk-real"
    assert key_for("openai", s, "https://api.groq.com/openai/v1") == ""
    s["stt_openai"] = "gsk-own"
    assert key_for("openai", s, "https://api.groq.com/openai/v1") == "gsk-own"
    assert safe_base_url("http://localhost:8000/v1/") == "http://localhost:8000/v1"
    with pytest.raises(SttError):
        safe_base_url("http://example.com/v1")


class Resp:
    def __init__(self, body, code=200):
        self.status_code, self.body, self.text = code, body, str(body)

    def json(self):
        return self.body


class Session:
    def __init__(self, body, code=200):
        self.reply, self.calls = Resp(body, code), []

    def post(self, url, **kw):
        self.calls.append((url, kw))
        return self.reply


@pytest.mark.parametrize("backend,body,host", [
    ("openai", {"text": " Hello there. "}, "api.openai.com"),
    ("gemini", {"candidates": [{"content": {"parts": [{"text": "Hello there."}]}}]}, "generativelanguage.googleapis.com"),
    ("google", {"results": [{"alternatives": [{"transcript": "Hello there."}]}]}, "speech.googleapis.com"),
    ("azure", {"RecognitionStatus": "Success", "DisplayText": "Hello there."}, "westeurope.stt.speech.microsoft.com")])
def test_cloud_recognisers(backend, body, host):
    session = Session(body)
    cfg = {"audio.azure_region": "westeurope"}
    stt = CloudStt(backend, Secrets({f"stt_{backend}": "k-123"}), lambda k, d=None: cfg.get(k, d), session=session)
    stt.check()
    assert stt.transcribe(LOUD * 5, "en") == "Hello there."
    url, kw = session.calls[0]
    assert url.startswith(f"https://{host}/") and "k-123" not in url and "k-123" in str(kw["headers"])


def test_cloud_errors_are_readable_and_a_missing_key_is_refused():
    stt = CloudStt("openai", Secrets(), lambda k, d=None: d)
    with pytest.raises(SttError):
        stt.check()
    stt = CloudStt("openai", Secrets(openai="x"), lambda k, d=None: d, session=Session({}, 429))
    with pytest.raises(SttError, match="429"):
        stt.transcribe(LOUD, "en")


def test_offline_worker_protocol(tmp_path):
    worker = tmp_path / "w.py"
    worker.write_text(textwrap.dedent('''
        import json, sys, wave
        for line in sys.stdin:
            r = json.loads(line)
            n = wave.open(r["path"]).getnframes() if r["path"] else 0
            print(json.dumps({"ok": True, "text": f"{r['model']} {r['lang']} {n}"}), flush=True)
    '''))
    w = LocalWhisper(tmp_path, lambda: "tiny", command=[sys.executable, str(worker)])
    w.check()
    assert w.transcribe(LOUD, "en") == f"tiny en {CHUNK // 2}"
    assert not list(w.root.glob("clip-*.wav"))
    w.shutdown()


def test_offline_engine_says_it_is_not_installed(tmp_path):
    with pytest.raises(SttError):
        LocalWhisper(tmp_path).check()


class Recorder:
    def __init__(self, chunks):
        self.chunks, self.stopped = list(chunks), False

    def start(self):
        pass

    def read(self):
        if self.chunks:
            return self.chunks.pop(0)
        time.sleep(0.01)
        return QUIET

    def stop(self):
        self.stopped = True


class Stt:
    def check(self):
        pass

    def transcribe(self, pcm, lang):
        return "Hello."


class Cfg:
    def get(self, key, default=None):
        return default


def heard(text):
    return BlockResult(None, [SentenceResult(text, "سلام.", "engine")])


def test_speech_becomes_a_translation(tmp_path, qapp):
    rec = Recorder([QUIET] * 3 + [LOUD] * 10 + [QUIET] * 8)
    t = AudioTranslator(tmp_path, Cfg(), Secrets(), heard, capture_factory=lambda: rec, stt_factory=Stt)
    got = []
    t.translated.connect(got.append)
    assert t.start() and t.running
    assert pump_until(lambda: got)
    t.stop()
    assert got[0].translation == "سلام." and rec.stopped and not t.running


def test_nothing_is_heard_while_the_program_itself_speaks(tmp_path, qapp):
    rec = Recorder([LOUD] * 10 + [QUIET] * 8)
    t = AudioTranslator(tmp_path, Cfg(), Secrets(), heard, muted=lambda: True, capture_factory=lambda: rec, stt_factory=Stt)
    got = []
    t.translated.connect(got.append)
    t.start()
    assert pump_until(lambda: not rec.chunks)
    pump_until(lambda: got, timeout=0.3)
    t.stop()
    assert got == []


def test_heard_speech_reaches_the_subtitle_and_the_window_mode(tmp_path, qapp):
    app, *_ = make_app(tmp_path, qapp)
    app._on_heard(heard("Hello."))
    assert pump_until(lambda: "once-audio" in app.overlay.windows)
    app.settings.set("overlay.output", "window")
    assert not app.overlay.windows and app.overlay.window.isVisible() and len(app.overlay.window.lines) == 1
    app.settings.set("audio.show_original", True)
    app._on_heard(heard("Bye."))
    assert pump_until(lambda: "Bye." in str(app.overlay.window.lines))
    assert not app.overlay.window.grab().isNull()
    app.overlay.toggle()
    assert not app.overlay.window.isVisible()
    app.shutdown()


def test_a_film_that_never_goes_quiet_is_still_cut_into_short_pieces():
    out = run(Segmenter(max_s=5, soft_s=2.5), [LOUD] * 160)          # 16 s of speech over music, no pause at all
    assert len(out) >= 3 and all(len(piece) <= 50 * len(LOUD) for piece in out)


def test_a_long_piece_is_cut_at_a_short_breath():
    out = run(Segmenter(silence_ms=800, max_s=8, soft_s=2.0), [LOUD] * 25 + [QUIET] * 2 + [LOUD] * 10)
    assert len(out) == 1 and len(out[0]) == 27 * len(LOUD)
