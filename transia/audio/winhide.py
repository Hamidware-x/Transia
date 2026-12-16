"""Windows: minimise the speech window of Chrome/Edge (Win32, no extra packages).

Same contract as ``transia.linux.hidewindow.hide``: ``hide(title_part, belongs) -> bool`` (True once a window was
put away). The window is minimised, not hidden, so the user can still bring it back from the taskbar.
"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

SW_SHOWMINNOACTIVE = 7


def _user32():
    return ctypes.WinDLL("user32", use_last_error=True)


def hide(title_part: str, belongs, user32=None) -> bool:
    api = user32 or _user32()
    found: list[int] = []
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def visit(hwnd, _lparam):
        if not api.IsWindowVisible(hwnd) or api.IsIconic(hwnd):
            return True
        n = api.GetWindowTextLengthW(hwnd)
        if n <= 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        api.GetWindowTextW(hwnd, buf, n + 1)
        if title_part not in buf.value:
            return True
        pid = wintypes.DWORD(0)
        api.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if belongs(int(pid.value)):
            found.append(hwnd)
        return True

    api.EnumWindows(enum_proc(visit), 0)
    for hwnd in found:
        api.ShowWindow(hwnd, SW_SHOWMINNOACTIVE)
    return bool(found)


def descends(pid: int, ancestor: int) -> bool:
    """Is ``pid`` the process ``ancestor`` or one of its children (Chrome starts helper processes)? Toolhelp snapshot."""
    if pid == ancestor:
        return True
    parents = _parent_map()
    for _ in range(12):
        pid = parents.get(pid, 0)
        if pid == ancestor:
            return True
        if pid == 0:
            return False
    return False


def _parent_map() -> dict[int, int]:
    class ENTRY(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)                   # TH32CS_SNAPPROCESS
    out: dict[int, int] = {}
    try:
        entry = ENTRY()
        entry.dwSize = ctypes.sizeof(ENTRY)
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            out[entry.th32ProcessID] = entry.th32ParentProcessID
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)
    return out
