from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu,
                               QScrollArea, QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget)

from .. import i18n
from ..i18n import tr
from .. import APP_NAME, __version__
from . import themes
from .kit import compact_combos, logo_pixmap
from .pages_a import EnginesPage, HomePage, RegionsPage
from .pages_b import AppearancePage, GeneralPage, PromptsPage, TMPage
from .pages_c import AboutPage, ProfilesPage
from .pages_guide import GuidePage
from .pages_ocr import CopyTextPage
from .pages_audio import AudioPage
from .pages_tts import SpeechPage

LOGO = Path(__file__).resolve().parent.parent / "assets" / "logo.png"


class MainWindow(QMainWindow):
    NAV = [(tr("صفحه اصلی"), HomePage), (tr("موتورهای ترجمه"), EnginesPage), (tr("محدوده‌های ترجمه"), RegionsPage),
           (tr("بانک ترجمه"), TMPage), (tr("استودیوی گفتار"), SpeechPage), (tr("زیرنویس فیلم و صدا"), AudioPage),
           (tr("ظاهر زیرنویس"), AppearancePage), (tr("هوش مصنوعی و پرامپت"), PromptsPage),
           (tr("کپی متن از صفحه"), CopyTextPage), (tr("پروفایل‌ها"), ProfilesPage),
           (tr("تنظیمات عمومی"), GeneralPage), (tr("راهنمای استفاده"), GuidePage), (tr("درباره‌ی برنامه"), AboutPage)]

    def __init__(self, app, with_tray: bool = True):
        super().__init__()
        self.core = app
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if i18n.rtl() else Qt.LayoutDirection.LeftToRight)
        scr = QApplication.primaryScreen()
        avail = scr.availableGeometry() if scr else None
        # fit the visible desktop (a laptop at 125-150% scaling is only ~1000x600 logical px)
        self.resize(min(1080, int(avail.width() * 0.92)) if avail else 1080, min(780, int(avail.height() * 0.92)) if avail else 780)
        self.setMinimumSize(640, 440)
        self._quitting = False
        icon = QIcon(str(LOGO)) if LOGO.exists() else QIcon()
        self.setWindowIcon(icon)

        side = QWidget()
        sv = QVBoxLayout(side)
        sv.setContentsMargins(8, 10, 8, 8)
        logo = QLabel()
        if LOGO.exists():
            logo.setPixmap(logo_pixmap(LOGO, 64))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title = QLabel(APP_NAME)
        title.setObjectName("h1")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sv.addWidget(logo)
        sv.addWidget(title)
        sv.addWidget(self.nav, 1)
        side.setObjectName("side")
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.side = side
        side.setFixedWidth(themes.px(184))

        self.stack = QStackedWidget()
        self.pages = []
        for name, cls in self.NAV:
            page = cls(app)
            compact_combos(page)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.Shape.NoFrame)
            # the scrollbar's gutter is ALWAYS reserved (its track blends into the sidebar colour), so the text keeps the same
            # distance from the side wall whether or not the page needs scrolling
            scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
            scroll.setWidget(page)
            self.stack.addWidget(scroll)
            self.pages.append(page)
            self.nav.addItem(QListWidgetItem(name))
        self.nav.currentRowChanged.connect(self._page_changed)

        central = QWidget()
        h = QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(side)                 # first = the side reading starts from: right in Persian, left in English
        h.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        app.status.connect(self._status)
        self._zoom_shortcuts()
        self.nav.setCurrentRow(0)

        self.tray = None
        if with_tray and QSystemTrayIcon.isSystemTrayAvailable():
            self._make_tray(icon)

    # ---- zoom (like a browser: Ctrl+ / Ctrl- / Ctrl+0) ---------------------------------------------------
    def _zoom_shortcuts(self) -> None:
        from PySide6.QtGui import QKeySequence, QShortcut
        for keys, step in ((("Ctrl++", "Ctrl+="), themes.ZOOM_STEP), (("Ctrl+-",), -themes.ZOOM_STEP), (("Ctrl+0",), 0)):
            for key in keys:
                sc = QShortcut(QKeySequence(key), self)
                sc.setContext(Qt.ShortcutContext.WindowShortcut)
                sc.activated.connect(lambda step=step: self.set_zoom(100 if step == 0 else themes.zoom_percent(self.core.settings) + step))

    def set_zoom(self, percent: int) -> None:
        """Make the whole program (text, buttons, spacing) bigger or smaller, and remember it."""
        percent = max(themes.ZOOM_MIN, min(themes.ZOOM_MAX, int(round(percent / 5) * 5)))
        self.core.settings.set("theme.zoom", percent)
        themes.apply(QApplication.instance(), self.core.settings)
        self.side.setFixedWidth(themes.px(184))
        from .pages_theme import ThemeCard
        card = self.findChild(ThemeCard)
        if card is not None:
            card.show_zoom(percent)
        self.statusBar().showMessage(tr("اندازه‌ی برنامه: {0} درصد").format(percent), 3000)

    def _page_changed(self, row: int) -> None:
        self.stack.setCurrentIndex(row)
        self.pages[row].on_show()

    def show_page(self, index) -> None:
        """index: row number, a page class, or the class of a section inside a page (callers need not know the order)."""
        if not isinstance(index, int):
            index = next(i for i, p in enumerate(self.pages) if isinstance(p, index) or p.findChild(index))
        self.nav.setCurrentRow(index)

    def page(self, cls):
        return next((p for p in self.pages if isinstance(p, cls)), None) or self.stack.findChild(cls)

    def _status(self, msg: str) -> None:
        if msg == "open_settings":
            self.bring_to_front()
        else:
            self.statusBar().showMessage(msg, 6000)

    def bring_to_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # ---- tray ---------------------------------------------------------------------------------------
    def _make_tray(self, icon: QIcon) -> None:
        self.tray = QSystemTrayIcon(icon, self)
        menu = QMenu()
        for text, fn in ((tr("نمایش پنجره"), self.bring_to_front), (tr("شروع / توقف ترجمه زنده"), self.core.toggle_live),
                         (tr("شروع / توقف زیرنویس فیلم و صدا"), self.core.toggle_listen),
                         (tr("نمایش / پنهان‌کردن ترجمه"), lambda: self.core.handle_action("toggle_overlay")),
                         (tr("کپی متن از صفحه"), lambda: self.core.handle_action("copy_text")), (None, None),
                         (tr("خروج"), self.quit_app)):
            if text is None:
                menu.addSeparator()
            else:
                act = QAction(text, menu)
                act.triggered.connect(lambda _=False, f=fn: f())
                menu.addAction(act)
        self._menu = menu
        self.tray.setContextMenu(menu)
        self.tray.setToolTip(APP_NAME)
        self.tray.activated.connect(lambda r: self.bring_to_front() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    def closeEvent(self, e) -> None:
        if not self._quitting and self.tray is not None and self.core.settings.get("general.minimize_to_tray", True):
            e.ignore()
            self.hide()
            self.tray.showMessage(APP_NAME, tr("برنامه در نوار وظیفه ادامه می‌دهد. برای خروج از منوی آیکن استفاده کنید."),
                                  QSystemTrayIcon.MessageIcon.Information, 3000)
            return
        self._quitting = True
        self.core.shutdown()
        e.accept()
        QApplication.quit()

    def quit_app(self) -> None:
        self._quitting = True
        self.close()
