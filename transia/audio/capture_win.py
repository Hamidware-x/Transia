"""Windows sound capture through WASAPI (PyAudioWPatch): 16 kHz, mono, 16-bit, in 100 ms pieces.

"System sound" records the loopback of the default speakers/headphones, the microphone records the default input.
The module is imported only on Windows; ``pyaudio`` is imported lazily so the tests can inject a fake one.
"""
from __future__ import annotations

import queue
import threading

import numpy as np

from ..i18n import tr
from .capture import CHUNK, RATE, AudioError


def _pyaudio():
    try:
        import pyaudiowpatch as pa
    except ImportError:
        raise AudioError(tr("ماژول ضبط صدای ویندوز (PyAudioWPatch) نصب نیست.")) from None
    return pa


def find_device(pa, source: str) -> dict:
    """The WASAPI device to record: the loopback twin of the default output, or the default microphone."""
    wasapi = pa.get_host_api_info_by_type(pa.paWASAPI)
    if source == "mic":
        return pa.get_device_info_by_index(wasapi["defaultInputDevice"])
    speakers = pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
    if speakers.get("isLoopbackDevice"):
        return speakers
    for loop in pa.get_loopback_device_info_generator():
        if speakers["name"] in loop["name"]:
            return loop
    raise AudioError(tr("خروجی صدای پیش‌فرض ویندوز پیدا نشد."))


def to_mono_16k(raw: bytes, channels: int, rate: int) -> bytes:
    """Interleaved 16-bit frames at any rate -> mono 16 kHz (linear interpolation: enough for speech)."""
    data = np.frombuffer(raw, dtype="<i2")
    if channels > 1:
        data = data[: len(data) // channels * channels].reshape(-1, channels).astype(np.float32).mean(axis=1)
    else:
        data = data.astype(np.float32)
    if rate != RATE and len(data):
        n = int(len(data) * RATE / rate)
        data = np.interp(np.linspace(0, len(data) - 1, n), np.arange(len(data)), data)
    return np.clip(data, -32768, 32767).astype("<i2").tobytes()


class WindowsCapture:
    """Same interface as AudioCapture: start() / read() -> bytes / stop()."""

    def __init__(self, source: str = "system", pa_module=None):
        self.source = source
        self._pa_module = pa_module
        self._pa = None
        self._stream = None
        self._q: queue.Queue = queue.Queue(maxsize=200)
        self._buf = bytearray()
        self._error = ""
        self._stopped = threading.Event()

    def start(self) -> None:
        mod = self._pa_module or _pyaudio()
        try:
            self._pa = mod.PyAudio()
            dev = find_device(self._pa, self.source)
            channels, rate = int(dev["maxInputChannels"]) or 2, int(dev["defaultSampleRate"])
            self._channels, self._rate = channels, rate
            self._stream = self._pa.open(format=mod.paInt16, channels=channels, rate=rate, input=True,
                                         input_device_index=dev["index"], frames_per_buffer=rate // 10,
                                         stream_callback=self._callback)
            self._stream.start_stream()
        except AudioError:
            self.stop()
            raise
        except Exception as exc:                                  # OSError from PortAudio, KeyError for missing devices…
            self.stop()
            raise AudioError(tr('ضبط صدا شروع نشد: {0}').format(exc)) from None

    def _callback(self, in_data, frame_count, time_info, status):
        try:
            self._q.put_nowait(to_mono_16k(in_data, self._channels, self._rate))
        except queue.Full:
            pass                                                   # the reader is far behind; drop, never block the audio thread
        return (None, 0)                                           # 0 = paContinue

    def read(self) -> bytes:
        """The next 100 ms. Raises AudioError when the device went away."""
        while len(self._buf) < CHUNK:
            if self._stopped.is_set():
                return b""
            try:
                self._buf += self._q.get(timeout=0.5)
            except queue.Empty:
                if self._stream is not None and not self._stream.is_active() and not self._stopped.is_set():
                    raise AudioError(tr('ضبط صدا قطع شد. {0}').format(self._error))
        out = bytes(self._buf[:CHUNK])
        del self._buf[:CHUNK]
        return out

    def stop(self) -> None:
        self._stopped.set()
        stream, self._stream = self._stream, None
        pa, self._pa = self._pa, None
        for obj, names in ((stream, ("stop_stream", "close")), (pa, ("terminate",))):
            for name in names:
                try:
                    if obj is not None:
                        getattr(obj, name)()
                except Exception:
                    pass
