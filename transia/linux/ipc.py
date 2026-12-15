"""``transia --action NAME``: send a command to the running instance over a private Unix socket."""
from __future__ import annotations

import os
import socket
import threading
from pathlib import Path
from typing import Callable


def socket_path() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR")
    if base:
        return Path(base) / "transia.sock"
    from ..core.paths import data_dir
    return data_dir() / "transia.sock"


def send(action: str, path: Path | None = None) -> bool:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(2)
        try:
            s.connect(str(path or socket_path()))
            s.sendall(action.encode() + b"\n")
            return s.recv(8).startswith(b"ok")
        except OSError:
            return False


class Server:
    """Only call after the single-instance lock is held: a leftover socket file is then stale and replaced."""

    def __init__(self, dispatch: Callable[[str], None], path: Path | None = None):
        self.path, self._dispatch = path or socket_path(), dispatch
        self.path.unlink(missing_ok=True)
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(str(self.path))
        os.chmod(self.path, 0o600)
        self._sock.listen(4)
        threading.Thread(target=self._run, name="transia-ipc", daemon=True).start()

    def _run(self) -> None:
        while True:
            try:
                conn, _ = self._sock.accept()
            except OSError:
                return
            with conn:
                try:
                    conn.settimeout(2)
                    action = conn.recv(64).decode("utf-8", "replace").strip()
                    if action:
                        self._dispatch(action)
                        conn.sendall(b"ok\n")
                except OSError:
                    pass

    def close(self) -> None:
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self._sock.close()
        self.path.unlink(missing_ok=True)
