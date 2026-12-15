"""Small bridges to the desktop's own settings."""
from __future__ import annotations

import os
import shutil
import subprocess

_DISPLAY_PANELS = {"gnome": [["gnome-control-center", "display"]],
                   "kde": [["systemsettings", "kcm_kscreen"], ["systemsettings5", "kcm_kscreen"], ["kcmshell6", "kcm_kscreen"]],
                   "xfce": [["xfce4-display-settings"]], "cinnamon": [["cinnamon-settings", "display"]],
                   "mate": [["mate-display-properties"]]}


def display_settings_command(environ: dict | None = None, which=shutil.which) -> list[str] | None:
    """The command that opens the monitor settings of the running desktop (None if not found)."""
    env = os.environ if environ is None else environ
    desktop = env.get("XDG_CURRENT_DESKTOP", "").lower()
    order = [k for k in _DISPLAY_PANELS if k in desktop] or []
    for name in order + [k for k in _DISPLAY_PANELS if k not in order]:
        for cmd in _DISPLAY_PANELS[name]:
            if which(cmd[0]):
                return cmd
    return None


def open_display_settings() -> bool:
    cmd = display_settings_command()
    if not cmd:
        return False
    try:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    except OSError:
        return False
    return True
