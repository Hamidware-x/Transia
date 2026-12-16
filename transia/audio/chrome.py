"""Speech recognition without an API key, through the Web Speech feature of Google Chrome or Microsoft Edge.

Transia serves a tiny page on 127.0.0.1 and opens it in a Chrome window (separate profile). The page uses the
browser's standard ``webkitSpeechRecognition``; recognised sentences are posted back here. No key is embedded or
borrowed: Chrome talks to its own speech service, as it does for any web page. It needs Google Chrome itself
(Chromium builds have no speech service).

On Windows the browser records the default microphone (there is no per-program routing): to translate system sound
the user picks "Stereo Mix" / a virtual cable as the default input, or uses Whisper / an API instead.

The browser only offers microphones, so for "system sound" the recording stream is pointed at the monitor of the
default output (PULSE_SOURCE, and ``pactl move-source-output`` if Chrome chose the microphone anyway).
"""
from __future__ import annotations

import json
import logging
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

from ..i18n import tr
from .stt import SttError

log = logging.getLogger("transia.audio")
PORT = 47813                     # fixed, so Chrome remembers the microphone permission for this address
PAGE = Path(__file__).with_name("chrome_page.html")
MAX_BODY = 16 * 1024
WINDOW_TITLE = "Transia — "                  # part of the title of chrome_page.html
ERRORS = {"not-allowed": tr("{b} اجازه‌ی میکروفون ندارد؛ در پنجره‌ی باز شده «Allow» را بزنید و دوباره شروع کنید."),
          "network": tr("سرویس گفتار مرورگر در دسترس نیست (اینترنت یا فیلترشکن را بررسی کنید). مرورگر {b} باید رسمی و به‌روز باشد."),
          "audio-capture": tr("{b} ورودی صدایی پیدا نکرد."),
          "service-not-allowed": tr("سرویس تشخیص گفتار در این مرورگر فعال نیست؛ {b} رسمی را نصب کنید."),
          "language-not-supported": tr("تشخیص گفتار این مرورگر زبان مبدأ انتخاب‌شده را پشتیبانی نمی‌کند."),
          "unsupported": tr("این مرورگر تشخیص گفتار ندارد؛ {b} رسمی را نصب کنید.")}
# id -> (program names, shown name, fixed local port so the browser remembers the microphone permission)
IS_WINDOWS = sys.platform == "win32"
BROWSERS = {"chrome": (("google-chrome-stable", "google-chrome", "/opt/google/chrome/google-chrome"), "Google Chrome", PORT),
            "edge": (("microsoft-edge-stable", "microsoft-edge", "/opt/microsoft/msedge/msedge"), "Microsoft Edge", PORT + 1)}
# Windows: both browsers install to a fixed place (machine-wide or per user); chrome.exe / msedge.exe are not always on PATH
WIN_PATHS = {"chrome": (r"Google\Chrome\Application\chrome.exe",), "edge": (r"Microsoft\Edge\Application\msedge.exe",)}


def _windows_candidates(browser: str, env=os.environ) -> list[str]:
    roots = [env.get(k, "") for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    return [str(Path(root) / rel) for root in roots if root for rel in WIN_PATHS[browser]]


def find_browser(browser: str = "chrome", which=shutil.which, *, windows: bool | None = None, exists=os.path.isfile, env=os.environ) -> str:
    if IS_WINDOWS if windows is None else windows:
        for path in _windows_candidates(browser, env):
            if exists(path):
                return path
        return which("chrome.exe" if browser == "chrome" else "msedge.exe") or ""
    for name in BROWSERS[browser][0]:
        found = which(name)
        if found:
            return found
    return ""


def find_chrome(which=shutil.which) -> str:
    return find_browser("chrome", which)


def _descends(pid: int, ancestor: int, proc_root: str = "/proc") -> bool:
    for _ in range(12):
        if pid == ancestor:
            return True
        try:
            with open(f"{proc_root}/{pid}/stat", encoding="ascii", errors="replace") as f:
                pid = int(f.read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            return False
        if pid <= 1:
            return False
    return False


class SinkRouter:
    """Keeps Chrome's recording stream on the monitor of the default output, and puts it back afterwards (so the
    desktop does not remember "record the speakers" for the user's everyday Chrome)."""

    def __init__(self, pid: int, run=None, belongs: Callable[[int, int], bool] = _descends):
        self.pid, self._belongs = pid, belongs
        self._run = run or (lambda *a: subprocess.run(["pactl", *a], capture_output=True, text=True, timeout=5).stdout)
        self.moved: set[str] = set()

    def monitor(self) -> str:
        sink = self._run("get-default-sink").strip()
        return f"{sink}.monitor" if sink else ""

    def _streams(self) -> list[dict]:
        try:
            return json.loads(self._run("-f", "json", "list", "source-outputs") or "[]")
        except ValueError:
            return []

    def route(self) -> None:
        target = self.monitor()
        if not target:
            return
        sources = dict(line.split("\t")[1::-1] for line in self._run("list", "short", "sources").splitlines() if "\t" in line)
        for stream in self._streams():
            try:
                pid = int(stream["properties"]["application.process.id"])
                index, source = str(stream["index"]), str(stream.get("source", ""))
            except (KeyError, ValueError, TypeError):
                continue
            current = {number: name for name, number in sources.items()}.get(source, sources.get(source, ""))
            if current != target and self._belongs(pid, self.pid):
                self._run("move-source-output", index, target)
                self.moved.add(index)

    def restore(self) -> None:
        for index in self.moved:
            self._run("move-source-output", index, "@DEFAULT_SOURCE@")
        self.moved.clear()


class ChromeSession:
    """One Chrome window listening. ``on_text`` / ``on_error`` are called from server threads."""

    def __init__(self, data_dir: str | Path, locale: str, source: str, on_text: Callable[[str], None],
                 on_error: Callable[[str, bool], None], muted: Callable[[], bool] = lambda: False, *,
                 command: list[str] | None = None, port: int | None = None, which=shutil.which, browser: str = "chrome", speed: str = "normal",
                 hide: bool = False, hider: Callable[..., bool] | None = None):
        self.speed = speed
        self.hide = hide and (sys.platform.startswith("linux") or sys.platform == "win32")
        self._hider = hider
        self._hide_until = 0.0                           # > 0: the page is listening, its window is to be put away
        self.browser, self.label = browser, BROWSERS[browser][1]
        self.profile = Path(data_dir) / f"{browser}-speech"
        self.locale, self.source = locale, source
        self._on_text, self._on_error, self._muted = on_text, on_error, muted
        self._command, self._which = command, which
        self._port = BROWSERS[browser][2] if port is None else port
        self.token = secrets.token_urlsafe(18)
        self._server: ThreadingHTTPServer | None = None
        self._proc: subprocess.Popen | None = None
        self._router: SinkRouter | None = None
        self._closing = threading.Event()
        self.seen = 0.0                                  # last time the page asked for its state
        self.url = ""
        self._network_errors = 0                         # in a row: one hiccup must not stop the subtitles

    def check(self) -> None:
        if self._command is None and not find_browser(self.browser, self._which):
            raise SttError(tr("مرورگر {0} نصب نیست. این روش به خود همین مرورگر نیاز دارد؛ نصبش کنید یا روش دیگری مثل «Whisper آفلاین» "
                           "را انتخاب کنید.").format(self.label))
        if self.source == "system" and self._command is None and not IS_WINDOWS and not self._which("pactl"):
            raise SttError(tr("برنامه‌ی pactl پیدا نشد: sudo dnf/apt install pulseaudio-utils"))

    def page(self) -> bytes:
        return PAGE.read_bytes()

    def _serve(self) -> None:
        session = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _ok(self) -> str | None:
                """The requested name below our secret path, only for requests really meant for this server."""
                port = self.server.server_address[1]
                if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                    return None
                parts = self.path.split("?")[0].strip("/").split("/")
                if not parts or not secrets.compare_digest(parts[0].encode(), session.token.encode()):
                    return None
                return parts[1] if len(parts) > 1 else ""

            def _send(self, code: int, body: bytes = b"", kind: str = "application/json") -> None:
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                name = self._ok()
                if name is None:
                    return self._send(403)
                if name == "":
                    return self._send(200, session.page(), "text/html; charset=utf-8")
                if name == "state":
                    session.seen = time.monotonic()
                    return self._send(200, json.dumps({"lang": session.locale, "muted": bool(session._muted()), "speed": session.speed}).encode())
                self._send(404)

            def do_POST(self):
                if self._ok() != "event":
                    return self._send(403)
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    event = json.loads(self.rfile.read(size)) if 0 < size <= MAX_BODY else None
                    kind, value = event["type"], str(event["value"])
                except (ValueError, KeyError, TypeError):
                    return self._send(400)
                self._send(204)
                if kind == "listening":                      # only now: the permission question had to be seen
                    if session.hide and session._hide_until == 0.0:
                        session._hide_until = time.monotonic() + 8
                elif kind == "text" and value.strip() and not session._muted():
                    session._network_errors = 0
                    session._on_text(value.strip())
                elif kind == "error":
                    fatal = value in ERRORS
                    if value == "network":
                        session._network_errors += 1
                        fatal = session._network_errors >= 3
                    message = ERRORS[value].format(b=session.label) if value in ERRORS else tr('خطای تشخیص گفتار مرورگر: {0}').format(value[:60])
                    session._on_error(message, fatal)

        for port in (self._port, 0):                     # the usual port is taken (another instance): any free one
            try:
                self._server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
                break
            except OSError:
                continue
        if self._server is None:
            raise SttError(tr("باز کردن درگاه محلی برای مرورگر ممکن نشد."))
        self._server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}/{self.token}/"
        threading.Thread(target=self._server.serve_forever, name="transia-chrome-http", daemon=True).start()

    def start(self) -> None:
        self._serve()
        env = dict(os.environ)
        if self.source == "system" and self._command is None and not IS_WINDOWS:
            try:
                target = SinkRouter(0).monitor()
            except (OSError, subprocess.SubprocessError):
                target = ""
            if target:
                env["PULSE_SOURCE"] = target
                env["PULSE_PROP"] = "application.name=Transia-speech module-stream-restore.id=transia-speech"
        cmd = self._command or [find_browser(self.browser, self._which), f"--user-data-dir={self.profile}", "--no-first-run",
                                "--no-default-browser-check", "--disable-background-timer-throttling",
                                "--disable-renderer-backgrounding", "--window-size=560,360"]
        if self.hide and self._command is None and not IS_WINDOWS:   # only an X11 window can be minimised by another program
            cmd += ["--ozone-platform=x11", "--disable-backgrounding-occluded-windows"]
        try:
            self.profile.mkdir(parents=True, exist_ok=True)
            self._proc = subprocess.Popen([*cmd, f"--app={self.url}"], env=env, stdin=subprocess.DEVNULL,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            self.stop()
            raise SttError(tr('باز کردن مرورگر ممکن نشد: {0}').format(exc)) from None
        threading.Thread(target=self._watch, name="transia-chrome-watch", daemon=True).start()

    def _watch(self) -> None:
        if self.source == "system" and self._command is None and not IS_WINDOWS:
            self._router = SinkRouter(self._proc.pid)
        while not self._closing.wait(0.7):
            proc = self._proc
            if proc is None:
                return
            gone = proc.poll() is not None or (self.seen and time.monotonic() - self.seen > 60)
            if gone and not self._closing.is_set():
                self._on_error(tr("پنجره‌ی مرورگر بسته شد؛ زیرنویس زنده متوقف شد."), True)
                return
            self._put_away()
            if self._router is not None:
                try:
                    self._router.route()
                except (OSError, subprocess.SubprocessError):
                    log.warning("could not route the Chrome recording stream", exc_info=True)

    def _put_away(self) -> None:
        """Once, after the page says it is listening. Tried for a few seconds: the title may not be set yet."""
        if self._hide_until <= 0:
            return
        hider, belongs = self._hider, _descends
        if hider is None:
            if IS_WINDOWS:
                from .winhide import descends as belongs, hide as hider
            else:
                from ..linux.hidewindow import hide as hider
        try:
            proc = self._proc
            done = proc is None or hider(WINDOW_TITLE, lambda pid: belongs(pid, proc.pid))
        except Exception:                                # hiding is a comfort; listening must go on without it
            log.warning("could not hide the speech window", exc_info=True)
            done = True
        if done or time.monotonic() > self._hide_until:
            self._hide_until = -1.0

    def stop(self) -> None:
        self._closing.set()
        if self._router is not None:
            try:
                self._router.restore()
            except (OSError, subprocess.SubprocessError):
                log.warning("could not restore the recording stream", exc_info=True)
        proc, self._proc = self._proc, None
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        server, self._server = self._server, None
        if server is not None:
            threading.Thread(target=lambda: (server.shutdown(), server.server_close()), daemon=True).start()
