"""The Chrome speech bridge: local page, its HTTP side, and routing system sound to the browser."""
import json
import shutil
import sys
import urllib.error
import urllib.request

import pytest

pytest.importorskip("PySide6")

from tests.test_app import pump_until  # noqa: E402
from tests.test_audio import Cfg, Secrets, heard, qapp  # noqa: E402,F401
from transia.audio.chrome import ChromeSession, SinkRouter, find_chrome  # noqa: E402
from transia.audio.stt import SttError  # noqa: E402
from transia.audio.translator import AudioTranslator  # noqa: E402

IDLE = [sys.executable, "-c", "import time; time.sleep(60)"]


def post(url, body, host=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST")
    if host:
        req.add_header("Host", host)
    try:
        return urllib.request.urlopen(req, timeout=5).status
    except urllib.error.HTTPError as exc:
        return exc.code


@pytest.fixture
def session(tmp_path):
    got, errors, muted = [], [], [False]
    s = ChromeSession(tmp_path, "en-US", "mic", got.append, lambda m, f: errors.append(f), lambda: muted[0],
                      command=IDLE, port=0)
    s.start()
    yield s, got, errors, muted
    s.stop()


def test_page_state_and_results(session):
    s, got, errors, muted = session
    assert "webkitSpeechRecognition" in urllib.request.urlopen(s.url, timeout=5).read().decode()
    assert json.load(urllib.request.urlopen(s.url + "state", timeout=5)) == {"lang": "en-US", "muted": False, "speed": "normal"}
    assert post(s.url + "event", {"type": "text", "value": " Hello. "}) == 204
    assert pump_until(lambda: got == ["Hello."])
    muted[0] = True
    post(s.url + "event", {"type": "text", "value": "our own voice"})
    post(s.url + "event", {"type": "error", "value": "not-allowed"})
    assert pump_until(lambda: errors == [True]) and got == ["Hello."]


def test_only_our_page_is_answered(session):
    s, got, *_ = session
    wrong = s.url.replace(s.token, "x" * len(s.token))
    assert post(wrong + "event", {"type": "text", "value": "evil"}) == 403
    assert post(s.url + "event", {"type": "text", "value": "evil"}, host="evil.example") == 403
    assert post(s.url + "event", ["junk"]) == 400 and got == []


def test_chrome_is_required(tmp_path):
    assert find_chrome(lambda name: None) == ""
    with pytest.raises(SttError):
        ChromeSession(tmp_path, "en-US", "mic", print, print, which=lambda name: None).check()


def test_the_recording_stream_is_moved_to_the_speakers_and_back():
    calls = []
    streams = [{"index": 7, "source": 2, "properties": {"application.process.id": "111"}},
               {"index": 9, "source": 2, "properties": {"application.process.id": "222"}}]

    def pactl(*args):
        calls.append(args)
        if args == ("get-default-sink",):
            return "speakers\n"
        if args == ("list", "short", "sources"):
            return "1\tspeakers.monitor\tx\n2\tmicrophone\tx\n"
        if args[:1] == ("-f",):
            return json.dumps(streams)
        return ""

    r = SinkRouter(100, run=pactl, belongs=lambda pid, ancestor: pid == 111)     # 222 is somebody else's recording
    r.route()
    r.restore()
    assert [c for c in calls if c[0] == "move-source-output"] == [
        ("move-source-output", "7", "speakers.monitor"), ("move-source-output", "7", "@DEFAULT_SOURCE@")]


def test_text_from_chrome_is_translated(tmp_path, qapp):
    made = []

    def factory(*args, **kw):
        made.append(ChromeSession(*args, command=IDLE, port=0, **kw))
        return made[0]

    class Chrome(Cfg):
        def get(self, key, default=None):
            return "chrome" if key == "audio.backend" else default

    t = AudioTranslator(tmp_path, Chrome(), Secrets(), heard, chrome_factory=factory)
    got = []
    t.translated.connect(got.append)
    assert t.start()
    post(made[0].url + "event", {"type": "text", "value": "Hello."})
    assert pump_until(lambda: got)
    t.stop()
    assert not t.running and got[0].translation


BROWSER_TEST = """
import sys, time
from playwright.sync_api import sync_playwright
FAKE = '''window.SpeechRecognition = window.webkitSpeechRecognition = class {
  start() { this.onstart && this.onstart();
    if (window.done) return; window.done = true;
    setTimeout(() => this.onresult({resultIndex: 0, results: [Object.assign([{transcript: "from the page"}], {isFinal: true})]}), 100); }
  abort() { this.onend && this.onend(); } };'''
with sync_playwright() as p:
    b = p.chromium.launch(); page = b.new_page(); page.add_init_script(FAKE); page.goto(sys.argv[1]); time.sleep(2); b.close()
"""


def test_the_page_script_in_a_real_browser_engine(session):
    pytest.importorskip("playwright")
    import subprocess
    s, got, errors, _ = session
    proc = subprocess.run([sys.executable, "-c", BROWSER_TEST, s.url], capture_output=True, text=True, timeout=60)
    if proc.returncode and "Executable doesn't exist" in proc.stderr:
        pytest.skip("no browser for playwright here")
    assert proc.returncode == 0, proc.stderr[-500:]
    assert pump_until(lambda: got == ["from the page"]) and not errors


def test_edge_is_its_own_browser(tmp_path):
    which = {"microsoft-edge-stable": "/usr/bin/microsoft-edge-stable"}.get
    edge = ChromeSession(tmp_path, "en-US", "mic", print, print, which=which, browser="edge")
    edge.check()
    assert edge.label == "Microsoft Edge" and edge.profile.name == "edge-speech"
    with pytest.raises(SttError, match="Google Chrome"):
        ChromeSession(tmp_path, "en-US", "mic", print, print, which=which).check()


LONG_SPEECH = """
import sys, time
from playwright.sync_api import sync_playwright
# one long sentence that never becomes "final", as with a film that does not pause
FAKE = '''window.SpeechRecognition = window.webkitSpeechRecognition = class {
  start() { if (window.done) return; window.done = true; let n = 0;
    const t = setInterval(() => { n++;
      const said = Array.from({length: n}, (_, i) => "w" + (i + 1)).join(" ");
      this.onresult({results: [Object.assign([{transcript: said}], {isFinal: n === 30})]});
      if (n === 30) clearInterval(t); }, 150); }
  abort() {} };'''
with sync_playwright() as p:
    b = p.chromium.launch(); page = b.new_page(); page.add_init_script(FAKE); page.goto(sys.argv[1]); time.sleep(7); b.close()
"""


def test_long_speech_is_sent_piece_by_piece(session):
    pytest.importorskip("playwright")
    import subprocess
    s, got, _, _ = session
    proc = subprocess.run([sys.executable, "-c", LONG_SPEECH, s.url], capture_output=True, text=True, timeout=60)
    if proc.returncode and "Executable doesn't exist" in proc.stderr:
        pytest.skip("no browser for playwright here")
    assert proc.returncode == 0, proc.stderr[-500:]
    assert pump_until(lambda: " ".join(got).split() == [f"w{i}" for i in range(1, 31)])      # all, once, in order
    assert len(got) >= 3 and all(len(piece.split()) <= 12 for piece in got)
