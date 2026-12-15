"""Speech-to-text back ends. Every one takes 16 kHz mono PCM and returns the recognised text ('' = no speech)."""
from __future__ import annotations

import base64
import re
from urllib.parse import urlparse

import requests

from ..i18n import tr
from ..engines.http import redact
from ..tts.base import pcm_to_wav
from .capture import RATE

BACKENDS = {"chrome": tr("بدون API — گوگل، در پنجره‌ی Google Chrome"),
            "edge": tr("بدون API — مایکروسافت، در پنجره‌ی Microsoft Edge (آزمایشی)"),
            "local": tr("بدون API — آفلاین، روی همین رایانه (Whisper)"),
            "openai": tr("API سازگار با OpenAI (مثل OpenAI یا Groq)"),
            "gemini": "API — Google Gemini",
            "google": "API — Google Cloud Speech-to-Text",
            "azure": "API — Microsoft Azure Speech"}
OPENAI_URL = "https://api.openai.com/v1"
_LOCALES = {"en": "en-US", "fa": "fa-IR", "ja": "ja-JP", "ko": "ko-KR", "zh": "zh-CN", "ru": "ru-RU", "de": "de-DE",
            "fr": "fr-FR", "es": "es-ES", "it": "it-IT", "pt": "pt-BR", "tr": "tr-TR", "ar": "ar-SA"}
# Keys the user already entered elsewhere in the program for the SAME service.
_SHARED_KEYS = {"openai": ("openai", "tts_openai"), "gemini": ("gemini", "tts_gemini"), "google": ("google_cloud",),
                "azure": ("tts_azure",)}


def locale_for(lang: str) -> str:
    return _LOCALES.get(lang, lang)


class SttError(RuntimeError):
    pass


def key_for(backend: str, secrets, base_url: str = OPENAI_URL) -> str:
    own = secrets.get(f"stt_{backend}")
    if own:
        return own
    # never hand the OpenAI key to another company's server
    if backend == "openai" and urlparse(base_url).hostname != "api.openai.com":
        return ""
    return next((k for k in (secrets.get(n) for n in _SHARED_KEYS.get(backend, ())) if k), "")


def safe_base_url(url: str) -> str:
    url = (url or "").strip().rstrip("/") or OPENAI_URL
    p = urlparse(url)
    if p.scheme == "https" and p.hostname:
        return url
    if p.scheme == "http" and p.hostname in ("localhost", "127.0.0.1", "::1"):
        return url
    raise SttError(tr("آدرس سرویس باید با https شروع شود (http فقط برای localhost)."))


class CloudStt:
    def __init__(self, backend: str, secrets, get_setting, session=None):
        self.backend, self.get = backend, get_setting
        self.url = safe_base_url(get_setting("audio.openai_url", OPENAI_URL)) if backend == "openai" else ""
        self.key = key_for(backend, secrets, self.url or OPENAI_URL)
        self.session = session or requests.Session()

    def check(self) -> None:
        """Raise SttError when something needed is missing (before any sound is recorded)."""
        local = self.url.startswith("http://")
        if not self.key and not local:
            raise SttError(tr("کلید API این سرویس وارد نشده است."))
        if self.backend == "azure" and not self._region():
            raise SttError(tr("منطقه‌ی سرویس Azure (مثلاً westeurope) وارد نشده است."))

    def _region(self) -> str:
        r = str(self.get("audio.azure_region", "") or self.get("tts.azure_region", "") or "").strip().lower()
        return r if re.match(r"^[a-z0-9]{3,30}$", r) else ""

    def _post(self, url: str, **kw) -> dict:
        try:
            r = self.session.post(url, timeout=(6, 40), **kw)
        except requests.RequestException as exc:
            raise SttError(tr('اتصال به سرویس تشخیص گفتار برقرار نشد ({0}).').format(type(exc).__name__)) from None
        if r.status_code in (401, 403):
            raise SttError(tr('کلید API نامعتبر است یا دسترسی ندارد ({0}).').format(r.status_code))
        if r.status_code == 429:
            raise SttError(tr("سهمیه یا محدودیت سرعت سرویس تشخیص گفتار تمام شده است (429)."))
        if r.status_code >= 400:
            raise SttError(tr('سرویس تشخیص گفتار خطا داد ({0}): {1}').format(r.status_code, redact(r.text[:200])))
        try:
            return r.json()
        except ValueError:
            raise SttError(tr("پاسخ سرویس تشخیص گفتار خوانا نبود.")) from None

    def transcribe(self, pcm: bytes, lang: str) -> str:
        wav = pcm_to_wav(pcm, rate=RATE)
        locale = _LOCALES.get(lang, lang)
        try:
            return getattr(self, "_" + self.backend)(wav, pcm, lang, locale).strip()
        except (KeyError, IndexError, TypeError, AttributeError):
            raise SttError(tr("پاسخ سرویس تشخیص گفتار ساختار مورد انتظار را نداشت.")) from None

    def _openai(self, wav, pcm, lang, locale) -> str:
        data = {"model": str(self.get("audio.openai_model", "") or "gpt-4o-mini-transcribe"), "language": lang,
                "response_format": "json"}
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        return self._post(f"{self.url}/audio/transcriptions", headers=headers, data=data,
                          files={"file": ("speech.wav", wav, "audio/wav")})["text"]

    def _gemini(self, wav, pcm, lang, locale) -> str:
        model = str(self.get("engines.gemini.model", "") or "gemini-flash-latest")
        if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._\-]{2,79}$", model):
            model = "gemini-flash-latest"
        prompt = (f"Transcribe the speech in this audio. The language is {locale}. Reply with the spoken words only, "
                  "no comments. If there is no speech, reply with nothing.")
        body = {"contents": [{"parts": [{"text": prompt},
                                        {"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(wav).decode()}}]}]}
        d = self._post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                       headers={"x-goog-api-key": self.key}, json=body)
        parts = d["candidates"][0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts)

    def _google(self, wav, pcm, lang, locale) -> str:
        body = {"config": {"encoding": "LINEAR16", "sampleRateHertz": RATE, "languageCode": locale,
                           "enableAutomaticPunctuation": True},
                "audio": {"content": base64.b64encode(pcm).decode()}}
        d = self._post("https://speech.googleapis.com/v1/speech:recognize", headers={"x-goog-api-key": self.key}, json=body)
        return " ".join(r["alternatives"][0]["transcript"] for r in d.get("results", []) if r.get("alternatives"))

    def _azure(self, wav, pcm, lang, locale) -> str:
        d = self._post(f"https://{self._region()}.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1",
                       params={"language": locale, "format": "simple"}, data=wav,
                       headers={"Ocp-Apim-Subscription-Key": self.key,
                                "Content-Type": f"audio/wav; codecs=audio/pcm; samplerate={RATE}"})
        return d.get("DisplayText", "") if d.get("RecognitionStatus") == "Success" else ""
