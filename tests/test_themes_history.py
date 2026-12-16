"""Colour themes, window transparency, and the developer history in the About page."""
import pytest

from transia import __version__
from transia.core import history
from transia.core.config import Settings
from transia.ui import themes

TOKENS = set(themes.derive("#000000", "#111111", "#ffffff", "#00aaff"))


@pytest.fixture
def qapp():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def settings(tmp_path):
    return Settings(tmp_path / "s.json")


def test_defaults_are_the_old_look_and_fully_solid(settings):
    assert settings.get("theme.name") == "dark"
    t = themes.current(settings)
    assert (t["bg"], t["card"], t["text"], t["accent"], t["side"]) == ("#11141b", "#181d28", "#e8ecf3", "#4fd1ff", "#0c0f15")


@pytest.mark.parametrize("key", themes.builtin_keys())
def test_every_builtin_theme_is_complete_and_readable(key):
    t = themes.resolve(key)
    assert themes.contrast(t["hover"], t["side"]) >= 1.12 and t["hover"] != t["card"]      # the item under the mouse can be seen in the side menu
    assert TOKENS <= set(t)
    assert themes.contrast(t["text"], t["bg"]) >= 7 and themes.contrast(t["text"], t["card"]) >= 7
    assert themes.contrast(t["accent"], t["bg"]) >= 3                      # headings and the slider stay visible
    assert themes.contrast(t["on_accent"], t["accent"]) >= 4.5              # text on the main button
    assert themes.contrast(t["muted"], t["bg"]) >= 3 and themes.contrast(t["ok"], t["card"]) >= 3 and themes.contrast(t["bad"], t["card"]) >= 3


def test_there_are_dark_and_light_themes():
    modes = {themes.resolve(k)["dark"] for k in themes.builtin_keys()}
    assert modes == {True, False} and len(themes.builtin_keys()) >= 10


def test_custom_theme_and_fallbacks(settings):
    mine = {"bg": "#202020", "card": "#303030", "text": "#f0f0f0", "accent": "#ff00aa"}
    settings.set("theme.custom", {"Mine": mine, "Broken": {"bg": "red"}, "NotADict": 5})
    assert [k for k, _ in themes.choices(settings)][-1] == "custom:Mine" and "custom:Broken" not in dict(themes.choices(settings))
    assert themes.resolve("custom:Mine", settings)["accent"] == "#ff00aa"
    assert themes.resolve("custom:Gone", settings) is themes.resolve("dark")
    settings.set("theme.name", "nonsense")
    assert themes.current(settings) is themes.resolve("dark")


def test_theme_card_makes_applies_and_deletes_a_theme(tmp_path, qapp, monkeypatch):
    from tests.test_app import make_app
    from transia.ui import pages_theme
    app, *_ = make_app(tmp_path, qapp)
    card = pages_theme.ThemeCard(app)
    monkeypatch.setattr(pages_theme, "confirm", lambda *a, **k: True)
    assert card.combo.count() == len(themes.builtin_keys())
    for key, color in zip(("bg", "card", "text", "accent"), ("#10202a", "#183040", "#eef6ff", "#ffcc00")):
        card.pickers[key].set_color(color)
    card.name.setText("  ")
    card._save()
    assert not app.settings.get("theme.custom")                           # no name: nothing saved
    card.name.setText("Sea")
    card.pickers["text"].set_color("#183040")                             # unreadable on its card and background
    card._save()
    assert not app.settings.get("theme.custom")
    card.pickers["text"].set_color("#eef6ff")
    card._save()
    assert app.settings.get("theme.name") == "custom:Sea" and "Sea" in app.settings.get("theme.custom")
    assert qapp.styleSheet().count("#ffcc00") > 0 and card.combo.currentData() == "custom:Sea"
    card._delete()
    assert app.settings.get("theme.name") == "dark" and not app.settings.get("theme.custom")
    themes.apply(qapp, app.settings)
    assert "#4fd1ff" in qapp.styleSheet()


# ------------------------------------------------------------------------------------------------ history
def test_history_matches_the_current_version():
    assert history.RELEASES[0]["version"] == __version__, "add this release to transia/core/history.py"
    versions = [tuple(int(x) for x in r["version"].split(".")) for r in history.RELEASES]
    assert versions == sorted(set(versions), reverse=True)                  # newest first, no repeats
    for r in history.RELEASES:
        assert r["dev"] in history.DEVELOPERS and r["date"][:2] == "20"
        assert r["added"] or r["changed"] or r["fixed"]
    assert [d for d, _, _ in history.by_developer()] == ["hamid", "farjad"]          # the developer of the newest version first
    for _id, dev, releases in history.by_developer():
        assert dev["profile"].startswith("https://github.com/") and dev["github"].startswith(dev["profile"])
        assert releases == sorted(releases, key=lambda r: [int(x) for x in r["version"].split(".")], reverse=True)


def test_about_page_developers_selector(tmp_path, qapp):
    from PySide6.QtWidgets import QLabel
    from tests.test_app import make_app
    from transia.ui.pages_c import AboutPage, DevelopersCard
    app, *_ = make_app(tmp_path, qapp)
    page = AboutPage(app)
    card = page.findChild(DevelopersCard)

    def text():
        return " ".join(l.text() for l in card.findChildren(QLabel))
    everybody = text()
    for needle in ("FarjadShp (Ali)", "Hamidware-x (Hamid Reza)", "0.1.0", "0.2.0", "0.3.0", "0.4.0", "0.5.0", "0.6.0", "github.com/Hamidware-x/Transia",
                   "github.com/FarjadShp/Transia", "github.com/Hamidware-x<", "github.com/FarjadShp<"):
        assert needle in everybody, needle
    assert everybody.index("0.6.0") < everybody.index("0.5.0") < everybody.index("0.4.0") < everybody.index("0.3.0") < everybody.index("0.2.0") < everybody.index("0.1.0")   # newest first
    assert everybody.index("Hamidware-x (Hamid Reza)") < everybody.index("FarjadShp (Ali)")
    assert card.pick.itemText(0) == "نمایش همه با هم" and card.pick.count() == 3
    card.pick.setCurrentIndex(card.pick.findData("farjad"))
    card._show()
    one = text()
    assert "FarjadShp (Ali)" in one and "0.1.0" in one and "0.2.0" in one and "Hamidware-x (Hamid Reza)" not in one and "0.4.0" not in one and "0.5.0" not in one and "0.6.0" not in one
    card.pick.setCurrentIndex(card.pick.findData("hamid"))
    card._show()
    assert "0.6.0" in text() and "0.5.0" in text() and "0.4.0" in text() and "FarjadShp (Ali)" not in text() and "0.1.0" not in text()
    # the page outside the Developers section does not talk about creators at all
    rest = " ".join(l.text() for l in page.findChildren(QLabel) if not card.isAncestorOf(l))
    assert "Farjadshp" not in rest and "Hamidware-x(Hamid" not in rest and "سازندگان" not in rest


def test_no_creators_text_outside_the_about_section():
    import re
    from pathlib import Path
    root = Path(themes.__file__).resolve().parent.parent
    offenders = [f.name for f in root.rglob("*.py") if f.name not in ("history.py",) and re.search(r'tr\("[^"]*سازندگان', f.read_text(encoding="utf-8"))]
    assert not offenders


def test_ocr_core_limit_changes_only_the_thread_count():
    pytest.importorskip("rapidocr_onnxruntime")
    from transia.ocr import rapid
    try:
        rapid.set_threads(1)
        eng = rapid.RapidOcrEngine("cpu")
        assert eng._engine.text_det.infer.session.get_session_options().intra_op_num_threads == 1
        rapid.set_threads(0)
        assert rapid.THREADS == 0
        rapid.set_threads(-3)
        assert rapid.THREADS == 0
    finally:
        rapid.set_threads(0)


def test_zoom_scales_the_whole_style_sheet_and_is_clamped(settings):
    for raw, want in ((100, 100), (150, 150), (10, themes.ZOOM_MIN), (900, themes.ZOOM_MAX), ("x", 100)):
        settings.set("theme.zoom", raw)
        assert themes.zoom_percent(settings) == want
    t = themes.resolve("dark")
    one, big = themes.build_qss(t, True, "/i"), themes.build_qss(t, True, "/i", 1.5)
    assert "font-size: 13px" in one and "font-size: 20px" in big and "padding: 7px 14px" in one and "padding: 10px 21px" in big
    assert themes.build_qss(t, True, "/i", 1.0) == one


def test_zoom_applies_live_from_the_window_and_the_keyboard(tmp_path, qapp):
    from tests.test_app import make_app
    from transia.ui.main_window import MainWindow
    from transia.ui.pages_theme import ThemeCard
    app, *_ = make_app(tmp_path, qapp)
    win = MainWindow(app, with_tray=False)
    try:
        base = win.side.width() if win.side.width() > 0 else themes.px(184)
        assert app.settings.get("theme.zoom") == 100 and win.side.maximumWidth() == 184
        win.set_zoom(150)
        assert app.settings.get("theme.zoom") == 150 and win.side.maximumWidth() == 276
        assert "font-size: 20px" in qapp.styleSheet() and win.findChild(ThemeCard).zoom.value() == 150
        win.set_zoom(10)
        assert app.settings.get("theme.zoom") == themes.ZOOM_MIN
        win.set_zoom(100)
        assert win.side.maximumWidth() == 184 and "font-size: 13px" in qapp.styleSheet()
    finally:
        themes.apply(qapp, None)
