"""Raw sound from PipeWire / PulseAudio through ``parec``: 16 kHz, mono, 16-bit."""
from __future__ import annotations

import shutil
import subprocess
import sys

from ..i18n import tr

RATE = 16000
CHUNK = RATE // 10 * 2                                        # 100 ms in bytes
SOURCES = {"system": tr("صدای سیستم (هرچه از بلندگو/هدفون پخش می‌شود)"), "mic": tr("میکروفون")}
_DEVICES = {"system": "@DEFAULT_MONITOR@", "mic": "@DEFAULT_SOURCE@"}


class AudioError(RuntimeError):
    pass


def command(source: str, which=shutil.which) -> list[str]:
    exe = which("parec")
    if not exe:
        raise AudioError(tr("برنامه‌ی parec پیدا نشد: sudo dnf/apt install pulseaudio-utils"))
    return [exe, f"--device={_DEVICES.get(source, _DEVICES['system'])}", "--format=s16le", f"--rate={RATE}", "--channels=1",
            "--latency-msec=100", "--client-name=Transia", "--stream-name=audio-translation"]


def AudioCapture(source: str = "system", cmd: list[str] | None = None):
    """The recorder for this system: WASAPI on Windows, parec on Linux (``cmd`` forces the Linux one, for tests)."""
    if cmd is None and sys.platform == "win32":
        from .capture_win import WindowsCapture
        return WindowsCapture(source)
    return ParecCapture(source, cmd)


class ParecCapture:
    def __init__(self, source: str = "system", cmd: list[str] | None = None):
        self._cmd = cmd or command(source)
        self._proc: subprocess.Popen | None = None

    def start(self) -> None:
        try:
            self._proc = subprocess.Popen(self._cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
        except OSError as exc:
            raise AudioError(tr('ضبط صدا شروع نشد: {0}').format(exc)) from None

    def read(self) -> bytes:
        """The next 100 ms. Raises AudioError when the recorder ended on its own."""
        proc = self._proc
        if proc is None:
            return b""
        data = proc.stdout.read(CHUNK)
        if not data and self._proc is proc:
            proc.wait()
            why = proc.stderr.read().decode("utf-8", "replace").strip()[-200:]
            raise AudioError(tr('ضبط صدا قطع شد. {0}').format(why))
        return data

    def stop(self) -> None:
        proc, self._proc = self._proc, None
        if proc is None:
            return
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
