"""Put the speech window of the browser out of sight by minimising it.

The window is NOT marked "skip taskbar": GNOME's window manager (Mutter) then refuses every minimise request for it, which
made the hide option fail and the window's own minimise buttons stop working (tried on Mutter 46).

Only an X11 (XWayland) window can be handled from outside, so the browser is started with ``--ozone-platform=x11``.
The window manager decides what to honour; when it cannot be done the window simply stays where it is.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import time
from typing import Callable

CLIENT_MESSAGE, SUBSTRUCTURE_MASK = 33, (1 << 20) | (1 << 19)     # SubstructureRedirect | SubstructureNotify (used by the tests)


class _ClientMessage(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                ("window", ctypes.c_ulong), ("message_type", ctypes.c_ulong), ("format", ctypes.c_int), ("data", ctypes.c_long * 5)]


class _Event(ctypes.Union):
    _fields_ = [("client", _ClientMessage), ("pad", ctypes.c_long * 24)]


def _load():
    x = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
    pointer, window, atom = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong
    x.XOpenDisplay.restype, x.XOpenDisplay.argtypes = pointer, [ctypes.c_char_p]
    x.XCloseDisplay.argtypes = [pointer]
    x.XDefaultRootWindow.restype, x.XDefaultRootWindow.argtypes = window, [pointer]
    x.XDefaultScreen.argtypes = [pointer]
    x.XInternAtom.restype, x.XInternAtom.argtypes = atom, [pointer, ctypes.c_char_p, ctypes.c_int]
    x.XGetWindowProperty.argtypes = [pointer, window, atom, ctypes.c_long, ctypes.c_long, ctypes.c_int, atom,
                                     ctypes.POINTER(atom), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_ulong),
                                     ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(pointer)]
    x.XFree.argtypes = [pointer]
    x.XIconifyWindow.argtypes = [pointer, window, ctypes.c_int]
    x.XSendEvent.argtypes = [pointer, window, ctypes.c_int, ctypes.c_long, ctypes.POINTER(_Event)]
    x.XFlush.argtypes = [pointer]
    x.XSetErrorHandler.argtypes, x.XSetErrorHandler.restype = [pointer], pointer
    return x


def _property(x, display, win: int, name: bytes) -> list[int] | bytes:
    atom = x.XInternAtom(display, name, False)
    kind, fmt, count, left, data = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
    if x.XGetWindowProperty(display, win, atom, 0, 4096, False, 0, ctypes.byref(kind), ctypes.byref(fmt),
                            ctypes.byref(count), ctypes.byref(left), ctypes.byref(data)) != 0 or not data:
        return b""
    try:
        if fmt.value == 32:                                        # Xlib hands 32-bit items over as C longs
            return list(ctypes.cast(data, ctypes.POINTER(ctypes.c_ulong))[: count.value])
        return ctypes.string_at(data, count.value)
    finally:
        x.XFree(data)


# a window can vanish between being listed and being asked about: the default Xlib handler would end the program
_IGNORE = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(lambda _display, _error: 0)


def hide(title_part: str, owner: Callable[[int], bool] = lambda pid: True) -> bool:
    """True when a window with ``title_part`` in its title, belonging to ``owner``, is minimised now. Called again until it is."""
    try:
        x = _load()
        display = x.XOpenDisplay(None)
    except OSError:
        return False
    if not display:
        return False
    previous = x.XSetErrorHandler(ctypes.cast(_IGNORE, ctypes.c_void_p))
    try:
        root = x.XDefaultRootWindow(display)
        found = False
        for win in _property(x, display, root, b"_NET_CLIENT_LIST"):
            title = _property(x, display, win, b"_NET_WM_NAME")
            if not isinstance(title, bytes) or title_part not in title.decode("utf-8", "replace"):
                continue                                           # (browsers wrap a Persian title in direction marks)
            pid = _property(x, display, win, b"_NET_WM_PID")
            if not isinstance(pid, list) or not pid or not owner(pid[0]):
                continue                                           # somebody's own window with a similar title
            hidden_atom = x.XInternAtom(display, b"_NET_WM_STATE_HIDDEN", False)
            if hidden_atom in _property(x, display, win, b"_NET_WM_STATE"):
                found = True                                       # already out of sight
                continue
            x.XIconifyWindow(display, win, x.XDefaultScreen(display))
            x.XFlush(display)
            time.sleep(0.2)                                        # let the window manager answer, then check that it did
            found = hidden_atom in _property(x, display, win, b"_NET_WM_STATE") or found
        return found
    finally:
        x.XSetErrorHandler(previous)
        x.XCloseDisplay(display)
