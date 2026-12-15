"""Linux (Wayland) support: portal screen capture, global shortcuts, command-line control, Piper runtime."""
from __future__ import annotations

import os
import sys

IS_LINUX = sys.platform.startswith("linux")
APP_ID = "io.github.farjadshp.Transia"


def setup_qt_platform(env=os.environ) -> None:
    """Run the Qt UI through XWayland. Native Wayland does not let a program place its own windows or keep them on top,
    which the subtitle overlay needs. Screen capture and shortcuts still go through the Wayland portals."""
    if IS_LINUX and env.get("DISPLAY"):
        env["QT_QPA_PLATFORM"] = env.get("TRANSIA_QPA") or ("offscreen" if env.get("QT_QPA_PLATFORM") == "offscreen" else "xcb")
