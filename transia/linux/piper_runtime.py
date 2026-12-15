"""Piper on Linux: the same private, on-demand runtime as on Windows, built as a virtual environment with pip.
It stays in ``<data>/tts/runtime/piper``, separate from Transia's own packages (Piper is GPL-3.0-or-later)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from ..i18n import tr
from ..tts import piper_lock as lock
from ..tts.piper_runtime import RtProgress, RuntimeError_, RuntimeManager

PACKAGES = ("piper-tts", "onnxruntime", "numpy")


class LinuxRuntimeManager(RuntimeManager):
    @property
    def python_exe(self) -> Path:
        return self.root / "python" / "bin" / "python"

    @property
    def total_size(self) -> int:
        return 75 * 1024 * 1024                              # approximate download shown to the user

    def is_installed(self) -> bool:
        return bool(self.info() and self.python_exe.is_file() and any((self.root / "python").glob("lib/python*/site-packages/piper")))

    def verify(self) -> tuple[bool, str]:
        if not self.python_exe.is_file():
            return False, tr("Piper نصب نیست یا فایل‌هایش ناقص است.")
        try:
            r = subprocess.run([str(self.python_exe), "-c", "import onnxruntime, numpy, piper"], capture_output=True, timeout=90,
                               cwd=str(self.root))
        except (OSError, subprocess.SubprocessError) as exc:
            return False, tr('اجرای Python مخصوص Piper ممکن نشد ({0}).').format(type(exc).__name__)
        if r.returncode != 0:
            return False, tr("Piper اجرا نشد: ") + r.stderr.decode("utf-8", "replace").strip()[-300:]
        return True, tr("سالم — Piper قابل اجرا است.")

    def _step(self, text: str, n: int) -> None:
        self.progress.step, self.progress.done, self.progress.total = text, n, 3
        self._emit()

    def _call(self, cmd: list[str]) -> None:
        log = self.root / "install.log"
        with open(log, "ab") as out:
            p = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT)
            while p.poll() is None:
                if self._stop.wait(0.2):                     # pause and cancel both stop pip
                    p.kill()
                    p.wait()
                    return
        if p.returncode != 0:
            raise RuntimeError_(tr('نصب Piper ناموفق بود. اینترنت و فایل {0} را بررسی کنید.').format(log))

    def _run(self) -> None:
        p: RtProgress = self.progress
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            self._step(tr("ساخت محیط جدا"), 0)
            versions = {w["name"]: w["version"] for w in self.wheels}
            self._call([sys.executable, "-m", "venv", "--clear", str(self.root / "python")])
            if not self._stop.is_set():
                self._step(tr("دانلود و نصب بسته‌ها"), 1)
                self._call([str(self.python_exe), "-m", "pip", "install", "--only-binary=:all:",
                            *[f"{n}=={versions[n]}" for n in PACKAGES]])
            if not self._stop.is_set():
                self._step(tr("آزمایش اجرا"), 2)
                ok, msg = self.verify()
                if not ok:
                    raise RuntimeError_(msg)
                self.marker.write_text(json.dumps({
                    "piper": versions["piper-tts"], "python": "%d.%d.%d" % sys.version_info[:3],
                    "onnxruntime": versions["onnxruntime"], "numpy": versions["numpy"], "installed_at": time.time(),
                    "license": lock.PIPER_LICENSE, "source": lock.PIPER_SOURCE, "wheels": []}), encoding="utf-8")
                p.state = "done"
            elif self._cancel.is_set():
                shutil.rmtree(self.root, ignore_errors=True)
                p.state = "cancelled"
            else:
                p.state = "paused"
        except RuntimeError_ as exc:
            p.state, p.error = "error", str(exc)
        except OSError as exc:
            p.state, p.error = "error", tr('نصب Piper ناموفق بود ({0}).').format(type(exc).__name__)
        self._emit()
