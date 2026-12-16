"""Text from a piece of the screen, to be copied (not the live translation: accuracy matters more than speed here).

Methods: the built-in OCR (English and Chinese), Tesseract (Persian and many other languages, offline, a system
package), or an AI model online (Gemini / OpenAI), which gets the picture of the selected area.
"""
from __future__ import annotations

import base64
import os
import shutil
import subprocess
import sys
from typing import Callable

import numpy as np

from ..i18n import tr
from ..engines.errors import EngineError
from ..engines.http import HttpClient

PROMPT = ("Transcribe all the text in this image exactly as written, keeping line breaks and the original language. "
          "Do not translate, explain or add anything. If there is no text, answer with nothing.")
# Tesseract language packs offered in the settings (only the installed ones are listed)
TESS_LANGS = [("fas+eng", "فارسی + English"), ("fas", "فارسی"), ("eng", "English"), ("ara+eng", "العربية + English"), ("rus+eng", "Русский + English"),
              ("tur+eng", "Türkçe + English"), ("deu+eng", "Deutsch + English"), ("fra+eng", "Français + English"),
              ("spa+eng", "Español + English"), ("jpn+eng", "日本語 + English"), ("kor+eng", "한국어 + English"),
              ("chi_sim+eng", "中文 + English")]


class CopyOcrError(Exception):
    pass


def tesseract_exe(which=shutil.which, env=os.environ, windows: bool | None = None, exists=os.path.isfile) -> str:
    """Name or path of the program. On Windows the installer does not put Tesseract on PATH, so its usual folders are tried."""
    if which("tesseract"):
        return "tesseract"
    if sys.platform == "win32" if windows is None else windows:
        for root in (env.get("ProgramFiles", ""), env.get("ProgramFiles(x86)", ""), env.get("LOCALAPPDATA", "") and env["LOCALAPPDATA"] + r"\Programs"):
            path = os.path.join(root, "Tesseract-OCR", "tesseract.exe") if root else ""
            if path and exists(path):
                return path
    return ""


NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def tesseract_languages(which=shutil.which, run=subprocess.run) -> set[str]:
    """Installed language packs; empty when Tesseract itself is missing."""
    exe = tesseract_exe(which)
    if not exe:
        return set()
    try:
        out = run([exe, "--list-langs"], capture_output=True, text=True, timeout=10,
                  **({"creationflags": NO_WINDOW} if NO_WINDOW else {})).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {line.strip() for line in out.splitlines()[1:] if line.strip()}


def has_all(langs: str, installed: set[str]) -> bool:
    return all(part in installed for part in langs.split("+"))


def prepare(frame: np.ndarray) -> np.ndarray:
    """Tesseract expects dark text on a light page, larger than screen text is."""
    import cv2
    g = cv2.cvtColor(frame[:, :, :3], cv2.COLOR_BGR2GRAY)
    if max(g.shape) < 2000:
        g = cv2.resize(g, None, fx=2, fy=2, interpolation=cv2.INTER_LINEAR)
    if g.mean() < 127:
        g = 255 - g
    return cv2.copyMakeBorder(g, 20, 20, 20, 20, cv2.BORDER_REPLICATE)


def _png(image: np.ndarray) -> bytes:
    import cv2
    ok, data = cv2.imencode(".png", image)
    if not ok:
        raise CopyOcrError(tr("آماده‌سازی تصویر ممکن نشد."))
    return data.tobytes()


def tesseract(frame: np.ndarray, langs: str, run=subprocess.run) -> str:
    try:
        r = run([tesseract_exe() or "tesseract", "stdin", "stdout", "-l", langs, "--psm", "6"], input=_png(prepare(frame)),
                capture_output=True, timeout=60, **({"creationflags": NO_WINDOW} if NO_WINDOW else {}))
    except (OSError, subprocess.SubprocessError) as exc:
        raise CopyOcrError(tr('اجرای Tesseract ممکن نشد: {0}').format(exc)) from None
    if r.returncode != 0:
        raise CopyOcrError(tr('اجرای Tesseract ممکن نشد: {0}').format(r.stderr.decode(errors="replace")[:200]))
    # direction marks are invisible but travel with the clipboard and confuse other programs
    text = r.stdout.decode("utf-8", "replace").replace("‎", "").replace("‏", "").strip()
    if "fas" in langs.split("+"):
        text = text.translate(str.maketrans("يك", "یک"))   # Arabic yeh/kaf -> the Persian letters
    return text


def mostly_arabic_script(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and sum("؀" <= c <= "ۿ" for c in letters) > 0.3 * len(letters)


def online(frame: np.ndarray, engine: str, settings, secrets, http=None) -> str:
    """Send the picture to Gemini or OpenAI, with the key and model of the translation engine settings."""
    key = secrets.get(engine)
    if not key:
        raise CopyOcrError(tr('اول کلید API {0} را در «موتورهای ترجمه» وارد کنید.').format("Gemini" if engine == "gemini" else "OpenAI"))
    cfg = settings.get(f"engines.{engine}", {}) or {}
    picture = base64.b64encode(_png(frame[:, :, :3])).decode()
    http = http or HttpClient()
    try:
        if engine == "gemini":
            model = cfg.get("model") or "gemini-flash-latest"
            data = http.post_json(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  {"contents": [{"role": "user", "parts": [
                                      {"text": PROMPT}, {"inline_data": {"mime_type": "image/png", "data": picture}}]}]},
                                  {"x-goog-api-key": key}, timeout=(6.0, 60.0))
            parts = data["candidates"][0]["content"].get("parts", [])
            return "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        model = cfg.get("model", "")
        if not model:
            raise CopyOcrError(tr("اول نام مدل OpenAI را در «موتورهای ترجمه» انتخاب کنید."))
        base = (cfg.get("base_url") or "https://api.openai.com/v1").rstrip("/")
        data = http.post_json(f"{base}/chat/completions", {"model": model, "messages": [{"role": "user", "content": [
            {"type": "text", "text": PROMPT}, {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{picture}"}}]}]},
            {"Authorization": f"Bearer {key}"}, timeout=(6.0, 60.0))
        return (data["choices"][0]["message"]["content"] or "").strip()
    except EngineError as exc:
        raise CopyOcrError(str(exc)) from None
    except (KeyError, IndexError, TypeError, AttributeError):
        raise CopyOcrError(tr("پاسخ مدل قابل خواندن نبود.")) from None


def read(frame: np.ndarray, settings, secrets, builtin: Callable[[np.ndarray], str], http=None) -> str:
    method = settings.get("copy_ocr.method", "auto")
    if method in ("gemini", "openai"):
        return online(frame, method, settings, secrets, http)
    installed = tesseract_languages() if method != "builtin" else set()
    if method == "tesseract":
        langs = settings.get("copy_ocr.languages", "fas+eng")
        if not installed:
            raise CopyOcrError(tr("Tesseract نصب نیست؛ دستور نصب در صفحه‌ی «کپی متن از صفحه» آمده است."))
        if not has_all(langs, installed):
            raise CopyOcrError(tr('بسته‌ی زبان «{0}» برای Tesseract نصب نیست.').format(langs))
        return tesseract(frame, langs)
    if method == "auto" and has_all("fas+eng", installed):
        # the built-in engine is better at English but cannot read Persian at all: ask Tesseract which it is
        text = tesseract(frame, "fas+eng")
        if mostly_arabic_script(text):
            return tesseract(frame, "fas") or text            # Persian alone reads Persian a little better
        return builtin(frame).strip() or text
    return builtin(frame).strip()
