"""The Linux layer. The portal helper is replaced by a small script speaking the same protocol, so these tests
check Transia's side only; they do not exercise a real compositor, PipeWire or the portals."""
import json
import sys
import textwrap
import time

import numpy as np
import pytest

from transia.core.hotkeys import parse_hotkey
from transia.core.regions import Monitor
from transia.overlay.placement import avoid_regions, overlaps

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux only")

from transia.linux import ipc, setup_qt_platform          # noqa: E402
from transia.linux.capture import PortalCapture, match_stream   # noqa: E402
from transia.linux.hotkeys import PortalHotkeys, system_conflict, xdg_trigger    # noqa: E402
from transia.linux.desktop import display_settings_command    # noqa: E402
from transia.linux.capture import workspace_box    # noqa: E402
from transia.capture.base import CaptureError    # noqa: E402
from transia.core.config import Settings    # noqa: E402
from transia.ui.kit import key_event_to_text    # noqa: E402
from PySide6.QtCore import QEvent, Qt    # noqa: E402
from PySide6.QtGui import QKeyEvent    # noqa: E402

FAKE = textwrap.dedent('''
    import json, sys, os
    mode, cfg = sys.argv[1], json.loads(sys.argv[2])
    def send(o, p=b""):
        sys.stdout.buffer.write(json.dumps(o).encode() + b"\\n" + p); sys.stdout.buffer.flush()
    kind = os.environ.get("FAKE_KIND", "ok")
    if kind == "cancel":
        send({"type": "error", "code": "cancelled", "error": "x"}); sys.exit()
    if mode == "shortcuts":
        if kind == "unsupported":
            send({"type": "error", "code": "unsupported", "error": "x"}); sys.exit()
        send({"type": "bound", "ids": [s[0] for s in cfg["shortcuts"]]})
        send({"type": "activated", "id": cfg["shortcuts"][0][0]})
        sys.stdin.read(); sys.exit()
    stype = int(os.environ.get("FAKE_SOURCE", "1"))
    send({"type": "ready", "restore_token": "tok-" + (cfg["restore_token"] or "new"),
          "streams": [{"source_type": stype, "pos": [0, 0], "size": [200, 100]}]})
    FW, FH = int(os.environ.get("FAKE_W", "200")), int(os.environ.get("FAKE_H", "100"))
    for line in sys.stdin:
        _, i, fx, fy, fw, fh = line.split()
        w, h = max(1, round(float(fw) * FW)), max(1, round(float(fh) * FH))
        px = bytes([round(float(fx) * 100), round(float(fy) * 100), 7, 255])
        send({"ok": True, "w": w, "h": h, "fw": FW, "fh": FH, "size": w * h * 4}, px * (w * h))
''')

MONS = [Monitor(0, 0, 0, 200, 100)]


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def fake(tmp_path):
    p = tmp_path / "fake_portal.py"
    p.write_text(FAKE)
    return [sys.executable, str(p)]


def ready(c, timeout=10):
    end = time.monotonic() + timeout
    while c.ensure_started() == "starting" and time.monotonic() < end:
        time.sleep(0.02)
    return c.state


def test_capture_crops_and_remembers_the_choice(tmp_path, fake):
    profile = ["a"]
    c = PortalCapture(tmp_path / "t.json", lambda: MONS, key=lambda: profile[0], command=fake)
    assert ready(c) == "ready" and c.captures_overlay and c.client_rect() is None
    f = c.grab((100, 50, 40, 20))
    assert f.shape == (20, 40, 3) and f[0, 0].tolist() == [50, 50, 7]
    assert c._tokens() == {"monitors|200x100+0+0": "tok-new"} and (tmp_path / "t.json").stat().st_mode & 0o777 == 0o600
    profile[0] = "b"
    c.configure("auto")                                     # all monitors: another game does not ask again
    assert c.state == "ready"
    c.close()
    assert ready(c) == "ready" and c._tokens()["monitors|200x100+0+0"] == "tok-tok-new"      # the token is reused
    c.configure("window")                                   # a game window is remembered per profile
    assert c.state == "idle" and ready(c) == "ready" and c._tokens()["b|window"] == "tok-new"
    c.close()


def test_a_monitor_that_was_not_shared_is_asked_for_again_once(tmp_path, fake):
    mons = [Monitor(0, 0, 0, 200, 100), Monitor(1, 200, 0, 200, 100)]
    c = PortalCapture(tmp_path / "t.json", lambda: mons, command=fake)
    assert ready(c) == "ready" and c.missing_monitors() == [2]
    assert c.grab((250, 10, 20, 20)) is None and c.state in ("starting", "ready")      # dialog opened again
    assert ready(c) == "ready"
    with pytest.raises(CaptureError):
        c.grab((250, 10, 20, 20))
    assert c.grab((10, 10, 20, 20)).shape == (20, 20, 3)     # the shared monitor keeps working
    c.close()


def test_a_new_monitor_layout_starts_a_new_session(tmp_path, fake):
    mons = [Monitor(0, 0, 0, 200, 100)]
    c = PortalCapture(tmp_path / "t.json", lambda: mons, command=fake)
    assert ready(c) == "ready"
    mons.append(Monitor(1, 200, 0, 200, 100))
    c.grab((10, 10, 20, 20))
    assert ready(c) == "ready" and c._session_key == "monitors|200x100+0+0;200x100+200+0"
    c.close()


def test_one_picture_of_the_whole_workspace(tmp_path):
    mons = [Monitor(0, 0, 0, 200, 100), Monitor(1, 200, 0, 200, 100)]
    assert workspace_box(mons, [{"size": [400, 100]}]) == (0, 0, 400, 100)
    assert workspace_box(mons, [{"size": [200, 100]}]) is None


def test_display_settings_command_follows_the_desktop():
    everything = lambda name: "/usr/bin/" + name
    assert display_settings_command({"XDG_CURRENT_DESKTOP": "GNOME"}, everything) == ["gnome-control-center", "display"]
    assert display_settings_command({"XDG_CURRENT_DESKTOP": "KDE"}, everything) == ["systemsettings", "kcm_kscreen"]
    assert display_settings_command({}, lambda name: None) is None


def test_old_windows_default_shortcuts_are_replaced_once(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({"version": 1, "hotkeys": {"toggle_live": "Ctrl+Alt+T", "pause": "Ctrl+F9"}}))
    s = Settings(p)
    assert s.get("hotkeys.toggle_live") == "Alt+Win+T" and s.get("hotkeys.pause") == "Ctrl+F9"
    assert s.get("hotkeys.stop_speech") == "Alt+Win+X" and s.get("version") == 2


def test_shortcut_warnings_and_two_key_combinations():
    assert parse_hotkey("Ctrl+Y").text == "Ctrl+Y" and parse_hotkey("Super+Z").text == "Win+Z"
    assert system_conflict("Ctrl+Alt+T") and system_conflict("Shift+A") and not system_conflict("Alt+Super+T")


def test_shortcuts_are_recorded_with_a_persian_keyboard_layout(qapp):
    e = QKeyEvent(QEvent.Type.KeyPress, 0x0641, Qt.KeyboardModifier.ControlModifier, 28, 0, 0)     # the T key
    assert key_event_to_text(e) == "Ctrl+T"

def test_capture_reports_a_cancelled_dialog_once(tmp_path, fake, monkeypatch):
    from transia.capture.base import CaptureError
    monkeypatch.setenv("FAKE_KIND", "cancel")
    c = PortalCapture(tmp_path / "t.json", lambda: MONS, command=fake)
    assert ready(c) == "error"
    with pytest.raises(CaptureError):
        c.grab((0, 0, 10, 10))
    assert c.grab((0, 0, 10, 10)) is None                   # not once per tick
    c.reset_error()
    assert c.state == "idle"


@pytest.mark.parametrize("size,known,rect", [((200, 100), True, (0, 0, 200, 100)), ((100, 100), False, (50, 0, 100, 100))])
def test_window_source_geometry(tmp_path, fake, monkeypatch, size, known, rect):
    monkeypatch.setenv("FAKE_SOURCE", "2")
    monkeypatch.setenv("FAKE_W", str(size[0]))
    monkeypatch.setenv("FAKE_H", str(size[1]))
    c = PortalCapture(tmp_path / "t.json", lambda: MONS, command=fake)
    assert ready(c) == "ready" and not c.captures_overlay
    assert c.client_rect() == rect and c.position_unknown is (not known)
    assert c.grab((rect[0], 0, 10, 10)).shape[2] == 3
    assert c.screenshots(MONS)[0].shape == (100, 200, 3)
    c.close()


def test_match_stream_with_two_scaled_monitors():
    mons = [Monitor(0, 0, 0, 2560, 1440), Monitor(1, 2560, 0, 1920, 1080)]
    streams = [{"pos": [2048, 0], "size": [1536, 864]}, {"pos": [0, 0], "size": [2048, 1152]}]
    assert match_stream(mons[0], mons, streams) == 1 and match_stream(mons[1], mons, streams) == 0
    assert match_stream(mons[1], mons, [{"pos": [0, 0], "size": [2560, 1440]}]) is None     # that monitor is not shared
    assert match_stream(mons[0], mons, []) is None


def test_subtitle_is_moved_off_every_region():
    bounds, region = (0, 0, 1920, 1080), (400, 900, 1100, 150)
    other = (400, 700, 1100, 150)
    x, y = avoid_regions(600, 940, (700, 80), region, [region, other], bounds)
    assert not overlaps((x, y, 700, 80), region) and not overlaps((x, y, 700, 80), other) and 0 <= y <= 1000
    assert avoid_regions(10, 10, (100, 40), region, [region], bounds) == (10, 10)
    assert avoid_regions(10, 10, (100, 40), (0, 0, 1920, 1080), [(0, 0, 1920, 1080)], bounds) is None


def test_shortcut_format():
    assert xdg_trigger(parse_hotkey("Ctrl+Alt+T")) == "CTRL+ALT+t"
    assert xdg_trigger(parse_hotkey("Shift+F5")) == "SHIFT+F5"
    assert xdg_trigger(parse_hotkey("Win+PageUp")) == "LOGO+Page_Up"


def test_hotkeys_bind_and_dispatch(fake):
    got = []
    h = PortalHotkeys(got.append, command=fake)
    st = h.set_bindings({"toggle_live": "Ctrl+Alt+T", "pause": "bad"})
    assert st["toggle_live"] == "ok" and st["pause"].startswith("invalid")
    end = time.monotonic() + 5
    while not got and time.monotonic() < end:
        time.sleep(0.02)
    h.stop()
    assert got == ["toggle_live"]


def test_hotkeys_without_the_portal_explain_the_manual_way(fake, monkeypatch):
    monkeypatch.setenv("FAKE_KIND", "unsupported")
    h = PortalHotkeys(lambda a: None, command=fake)
    assert "transia --action toggle_live" in h.set_bindings({"toggle_live": "Ctrl+Alt+T"})["toggle_live"]
    h.stop()


def test_command_socket(tmp_path):
    got = []
    path = tmp_path / "s.sock"
    assert not ipc.send("toggle_live", path)
    s = ipc.Server(got.append, path)
    assert ipc.send("toggle_live", path) and got == ["toggle_live"]
    s.close()
    assert not path.exists()


def test_qt_runs_through_xwayland():
    env = {"DISPLAY": ":0", "QT_QPA_PLATFORM": "wayland"}
    setup_qt_platform(env)
    assert env["QT_QPA_PLATFORM"] == "xcb"
    env = {"DISPLAY": ":0", "QT_QPA_PLATFORM": "offscreen"}
    setup_qt_platform(env)
    assert env["QT_QPA_PLATFORM"] == "offscreen"
