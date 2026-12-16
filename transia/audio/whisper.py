"""Offline speech recognition: faster-whisper in its own virtual environment (downloaded only on request).

Sound never leaves the computer. The model is fetched from Hugging Face once, at install time.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from typing import Callable

from ..i18n import tr
from ..tts.base import pcm_to_wav
from .capture import RATE
from .stt import SttError

log = logging.getLogger("transia.audio")
PACKAGE = "faster-whisper==1.2.1"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)       # Windows: no black console window for helper programs
MODELS = {"tiny": tr("tiny — سریع‌ترین، دقت کم (حدود ۷۵ مگابایت)"), "base": tr("base — سریع، دقت متوسط (حدود ۱۴۵ مگابایت)"),
          "small": tr("small — دقت خوب، کندتر (حدود ۴۸۰ مگابایت)"), "medium": tr("medium — دقیق، به CPU قوی نیاز دارد (حدود ۱٫۵ گیگابایت)")}


def base_python(which=shutil.which) -> list[str]:
    """The Python that builds Whisper's private environment. The packaged Windows program has no Python of its own
    (sys.executable is Transia.exe), so a Python installed on the computer is used."""
    if not getattr(sys, "frozen", False):
        return [sys.executable]
    for name in ("py", "python", "python3"):
        exe = which(name)
        if exe and "WindowsApps" not in exe:                  # the Store stub only opens the Store
            return [exe, "-3"] if name == "py" else [exe]
    raise SttError(tr("برای Whisper آفلاین باید Python روی ویندوز نصب باشد (winget install Python.Python.3.12). "
                      "یا از روش «Chrome/Edge» یا «API» استفاده کنید."))


class LocalWhisper:
    def __init__(self, data_dir: str | Path, model: Callable[[], str] = lambda: "base", command: list[str] | None = None):
        self.root = Path(data_dir) / "runtime" / "whisper"
        self.models_dir = Path(data_dir) / "whisper-models"
        self.model, self._command = model, command
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._pip: subprocess.Popen | None = None
        self.installing = False

    @property
    def python_exe(self) -> Path:
        return self.root / "venv" / ("Scripts" if sys.platform == "win32" else "bin") / ("python.exe" if sys.platform == "win32" else "python")

    def _marker(self, model: str) -> Path:
        return self.root / f"ready-{model}"

    def is_installed(self) -> bool:
        return self._command is not None or (self.python_exe.is_file() and self._marker(self.model()).is_file())

    def check(self) -> None:
        if not self.is_installed():
            raise SttError(tr("تشخیص گفتار آفلاین هنوز نصب نشده است؛ دکمه‌ی «نصب / دانلود مدل» را بزنید."))

    def _request(self, path: str) -> str:
        with self._lock:
            if self._proc is None or self._proc.poll() is not None:
                cmd = self._command or [str(self.python_exe), str(Path(__file__).with_name("whisper_worker.py"))]
                self.root.mkdir(parents=True, exist_ok=True)
                with open(self.root / "worker.log", "ab") as err:
                    self._proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err,
                                                  text=True, encoding="utf-8", cwd=str(self.root), creationflags=NO_WINDOW)
            proc = self._proc
            try:
                req = {"model": self.model(), "models_dir": str(self.models_dir), "path": path, "lang": self._lang}
                proc.stdin.write(json.dumps(req) + "\n")
                proc.stdin.flush()
                reply = json.loads(proc.stdout.readline())
            except (OSError, ValueError):
                self._proc = None
                raise SttError(tr('برنامه\u200cی کمکی Whisper بسته شد. گزارش: {0}').format(self.root / 'worker.log')) from None
        if not reply.get("ok"):
            raise SttError(f"Whisper: {reply.get('error', '')}")
        return reply.get("text", "")

    _lang = ""

    def transcribe(self, pcm: bytes, lang: str) -> str:
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = self.root / f"clip-{uuid.uuid4().hex}.wav"
        tmp.write_bytes(pcm_to_wav(pcm, rate=RATE))
        try:
            self._lang = lang
            return self._request(str(tmp)).strip()
        finally:
            tmp.unlink(missing_ok=True)

    # ---- installation --------------------------------------------------------------------------
    def install(self, progress: Callable[[str], None]) -> None:
        """Blocking (run it on a thread). Raises SttError. Needs internet."""
        self.installing = True
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            if not self.python_exe.is_file():
                progress(tr("ساخت محیط جدا…"))
                self._run([*base_python(), "-m", "venv", "--clear", str(self.root / "venv")])
            progress(tr("دانلود و نصب faster-whisper…"))
            self._run([str(self.python_exe), "-m", "pip", "install", "--only-binary=:all:", PACKAGE])
            model = self.model()
            progress(tr('دانلود مدل {0} (ممکن است چند دقیقه طول بکشد)…').format(model))
            self._lang = ""
            self._request("")                                 # loading the model downloads it
            self._marker(model).write_text("ok", encoding="utf-8")
            progress(tr("آماده ✓"))
        finally:
            self.installing = False

    def _run(self, cmd: list[str]) -> None:
        log_path = self.root / "install.log"
        with open(log_path, "ab") as out:
            try:
                self._pip = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
                code = self._pip.wait()
            except OSError as exc:
                raise SttError(tr('نصب ممکن نشد: {0}').format(exc)) from None
            finally:
                self._pip = None
        if code != 0:
            raise SttError(tr('نصب ناموفق بود. اینترنت و فایل {0} را بررسی کنید.').format(log_path))

    def remove(self) -> None:
        self.shutdown()
        shutil.rmtree(self.root, ignore_errors=True)
        shutil.rmtree(self.models_dir, ignore_errors=True)

    def shutdown(self) -> None:
        for proc in (self._pip, self._proc):
            if proc is not None and proc.poll() is None:
                proc.kill()
                proc.wait()
        self._proc = None
