"""python -m transia"""
from __future__ import annotations

import faulthandler
import logging
import logging.handlers
import os
import sys
import traceback

from PySide6.QtCore import QLockFile, Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from . import i18n
from .i18n import tr
from . import APP_NAME
from .linux import APP_ID, IS_LINUX, ipc, setup_qt_platform
from .core.paths import data_dir


def _setup_logging(d) -> None:
    handler = logging.handlers.RotatingFileHandler(d / "transia.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(handler)
    logging.getLogger().setLevel(logging.INFO)
    try:
        faulthandler.enable(open(d / "crash.log", "a"))
    except Exception:
        pass

    def hook(et, ev, tb):
        logging.getLogger("transia").critical("Unhandled exception", exc_info=(et, ev, tb))
        sys.__excepthook__(et, ev, tb)
    sys.excepthook = hook


def _requested_action(argv: list[str]) -> str:
    for i, a in enumerate(argv):
        if a == "--action" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--action="):
            return a.split("=", 1)[1]
    return ""


def main() -> int:
    action = _requested_action(sys.argv[1:])
    if IS_LINUX and action and ipc.send(action):
        return 0
    if IS_LINUX and not os.environ.get("DISPLAY"):
        print("Transia needs a graphical session with XWayland (DISPLAY is not set).", file=sys.stderr)
        return 1
    d = data_dir()
    i18n.load(d)                     # before any interface module is imported: many texts are module constants
    _setup_logging(d)
    setup_qt_platform()
    app = QApplication(sys.argv)
    if IS_LINUX:
        app.setDesktopFileName(APP_ID)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if i18n.rtl() else Qt.LayoutDirection.LeftToRight)

    lock = QLockFile(str(d / "transia.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(200):
        if IS_LINUX and ipc.send("show"):
            return 0
        QMessageBox.information(None, APP_NAME, tr("Transia از قبل در حال اجراست (آیکن آن را در نوار وظیفه ببینید)."))
        return 0

    from .overlay.render import load_fonts
    from .ui.kit import apply_theme, install_wheel_guard
    from .ui.main_window import LOGO, MainWindow
    load_fonts()
    app.setFont(QFont("Vazirmatn", 10))
    apply_theme(app)
    install_wheel_guard(app)
    if LOGO.exists():
        app.setWindowIcon(QIcon(str(LOGO)))

    from .app import TransiaApp
    core = TransiaApp(d)
    apply_theme(app, core.settings)
    app.aboutToQuit.connect(core.shutdown)
    core.start_ocr_selection()
    win = MainWindow(core)
    win.show()
    server = None
    if IS_LINUX:
        try:
            server = ipc.Server(core.hotkey_action.emit)       # thread-safe: a queued Qt signal
            app.aboutToQuit.connect(server.close)
        except OSError:
            logging.getLogger("transia").warning("command socket unavailable", exc_info=True)
        if action:
            core.ocr_ready.connect(lambda _s, a=action: core.handle_action(a), Qt.ConnectionType.SingleShotConnection)
    core.updates.finished.connect(lambda r: core.status.emit(r.message) if r.status == "available" else None)
    core.updates.maybe_auto_check()              # only if the user enabled it (default: off)
    try:
        code = app.exec()
    except Exception:
        traceback.print_exc()
        return 1
    finally:
        lock.unlock()
    if i18n.restart_requested:       # the language was changed: start again with the new one
        args = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "transia"]
        if sys.platform == "win32":              # execv on Windows does not replace the process: start a new one and leave
            import subprocess
            subprocess.Popen(args, close_fds=True)
            return code
        os.execv(sys.executable, args)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
