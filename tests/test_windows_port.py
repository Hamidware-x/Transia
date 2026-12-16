"""Windows-specific code, tested with fakes (the real thing needs Windows)."""
import struct
import types

import pytest

from transia.audio import capture, capture_win, chrome, whisper
from transia.audio.capture import CHUNK
from transia.ocr import copytext
from transia.ui.pages_guide import parse


class FakeStream:
    def __init__(self, cb):
        self.cb, self.active = cb, True

    def start_stream(self): pass
    def stop_stream(self): self.active = False
    def close(self): pass
    def is_active(self): return self.active


class FakePA:
    paWASAPI, paInt16 = 13, 8
    last = None

    def __init__(self):
        FakePA.last = self
        self.devs = {1: {"index": 1, "name": "Speakers", "maxInputChannels": 0, "defaultSampleRate": 48000.0},
                     2: {"index": 2, "name": "Speakers [Loopback]", "maxInputChannels": 2, "defaultSampleRate": 48000.0, "isLoopbackDevice": True},
                     3: {"index": 3, "name": "Mic", "maxInputChannels": 1, "defaultSampleRate": 16000.0}}

    def get_host_api_info_by_type(self, t): return {"defaultOutputDevice": 1, "defaultInputDevice": 3}
    def get_device_info_by_index(self, i): return self.devs[i]
    def get_loopback_device_info_generator(self): yield self.devs[2]
    def open(self, **kw):
        self.opened = kw
        self.stream = FakeStream(kw["stream_callback"])
        return self.stream
    def terminate(self): self.terminated = True


def fake_module():
    return types.SimpleNamespace(PyAudio=FakePA, paWASAPI=13, paInt16=8)


def test_loopback_device_is_chosen_for_system_sound():
    cap = capture_win.WindowsCapture("system", fake_module())
    cap.start()
    assert FakePA.last.opened["input_device_index"] == 2 and FakePA.last.opened["rate"] == 48000
    cap.stop()


def test_microphone_device():
    cap = capture_win.WindowsCapture("mic", fake_module())
    cap.start()
    assert FakePA.last.opened["input_device_index"] == 3
    cap.stop()


def test_resampling_and_chunking():
    cap = capture_win.WindowsCapture("system", fake_module())
    cap.start()
    frames = 4800                                              # 100 ms of stereo at 48 kHz
    raw = struct.pack("<" + "h" * frames * 2, *([1000, 3000] * frames))
    cap._callback(raw, frames, None, 0)
    chunk = cap.read()
    assert len(chunk) == CHUNK
    samples = struct.unpack("<" + "h" * (CHUNK // 2), chunk)
    assert all(s == 2000 for s in samples)                     # channels averaged
    cap.stop()
    assert cap.read() == b""


def test_missing_module_is_a_friendly_error(monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "pyaudiowpatch", None)
    with pytest.raises(capture.AudioError):
        capture_win.WindowsCapture("system").start()


def test_audio_capture_factory_keeps_linux_command():
    cap = capture.AudioCapture("system", cmd=["true"])
    assert isinstance(cap, capture.ParecCapture)


def test_windows_browser_paths():
    env = {"ProgramFiles": r"C:\PF", "LOCALAPPDATA": r"C:\U\AppData\Local"}
    paths = chrome._windows_candidates("chrome", env)
    assert any(p.endswith("chrome.exe") and "Google" in p for p in paths)
    found = chrome.find_browser("edge", which=lambda n: "", windows=True, exists=lambda p: p.endswith("msedge.exe"), env=env)
    assert found.endswith("msedge.exe")
    assert chrome.find_browser("chrome", which=lambda n: "", windows=True, exists=lambda p: False, env=env) == ""


def test_tesseract_exe_windows_fallback():
    env = {"ProgramFiles": r"C:\PF"}
    exe = copytext.tesseract_exe(which=lambda n: None, env=env, windows=True, exists=lambda p: "Tesseract-OCR" in p)
    assert exe.endswith("tesseract.exe")
    assert copytext.tesseract_exe(which=lambda n: None, env={}, windows=False) == ""
    assert copytext.tesseract_exe(which=lambda n: "/usr/bin/tesseract", windows=True) == "tesseract"


def test_guide_platform_lines():
    text = "# T\n@linux a\n@win b\nc"
    assert parse(text, "linux")[0][1] == [("text", "a"), ("text", "c")]
    assert parse(text, "win32")[0][1] == [("text", "b"), ("text", "c")]


def test_guide_files_have_both_variants():
    from pathlib import Path
    for lang in ("fa", "en"):
        t = (Path(chrome.__file__).parents[1] / "guide" / f"{lang}.md").read_text(encoding="utf-8")
        assert "@win" in t and "Ctrl+Alt+T" in t
        assert "Super+Alt" not in "\n".join(l for l in t.splitlines() if l.startswith("@win"))


def test_whisper_python_when_frozen(monkeypatch):
    monkeypatch.setattr(whisper.sys, "frozen", True, raising=False)
    assert whisper.base_python(lambda n: r"C:\Windows\py.exe" if n == "py" else None) == [r"C:\Windows\py.exe", "-3"]
    with pytest.raises(whisper.SttError):
        whisper.base_python(lambda n: None)
    monkeypatch.setattr(whisper.sys, "frozen", False, raising=False)
    assert whisper.base_python() == [whisper.sys.executable]


def test_windows_entry_script_avoids_dunder_main():
    """PyInstaller never bundles a module called __main__, so the exe's entry must import transia.startup."""
    from pathlib import Path
    root = Path(chrome.__file__).parents[2]
    entry = (root / "packaging" / "windows" / "run_transia.py").read_text(encoding="utf-8")
    assert "from transia.startup import main" in entry and "from transia.__main__" not in entry
    assert callable(__import__("transia.startup", fromlist=["main"]).main)
