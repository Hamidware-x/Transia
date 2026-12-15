"""Start ``portal.py`` under the system Python (the one that has PyGObject), whatever Python runs Transia."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import threading
from pathlib import Path

SCRIPT = Path(__file__).with_name("portal.py")
log = logging.getLogger("transia.portal")


def system_python() -> str:
    return os.environ.get("TRANSIA_SYSTEM_PYTHON") or "/usr/bin/python3"


def spawn(mode: str, config: dict, command: list[str] | None = None) -> subprocess.Popen:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")}
    proc = subprocess.Popen([*(command or [system_python(), str(SCRIPT)]), mode, json.dumps(config)],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, bufsize=0)

    def drain():
        for line in proc.stderr:
            log.info("portal: %s", line.decode("utf-8", "replace").rstrip())

    threading.Thread(target=drain, name="transia-portal-log", daemon=True).start()
    return proc


def read_message(proc: subprocess.Popen) -> dict | None:
    line = proc.stdout.readline()
    if not line:
        return None
    try:
        return json.loads(line)
    except ValueError:
        return None


def stop(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    try:
        proc.stdin.close()
        proc.wait(timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        proc.kill()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
