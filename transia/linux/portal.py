#!/usr/bin/env python3
"""xdg-desktop-portal helper. Runs under the SYSTEM python3 (needs python3-gobject + GStreamer), never imports Transia.

    portal.py capture   {"types": 3, "restore_token": "", "app_id": "..."}
    portal.py shortcuts {"shortcuts": [[id, description, trigger], ...], "app_id": "..."}

Protocol: one JSON object per line on stdout. In capture mode, stdin takes ``grab <stream> <fx> <fy> <fw> <fh>``
(fractions of the frame); the reply line is followed by ``size`` bytes of BGRx pixels. Exits when stdin closes.
"""
import json
import os
import sys
import threading

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

BUS, PATH = "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop"
OUT = os.fdopen(os.dup(1), "wb")
os.dup2(2, 1)                                  # libraries that print must not corrupt the protocol


def send(obj, payload=b""):
    OUT.write(json.dumps(obj).encode() + b"\n")
    if payload:
        OUT.write(payload)
    OUT.flush()


class PortalError(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


class Portal:
    def __init__(self, app_id):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.sender = self.bus.get_unique_name()[1:].replace(".", "_")
        self.n = 0
        try:                                   # lets the desktop know who we are (needed by GNOME for shortcuts)
            self.bus.call_sync(BUS, PATH, "org.freedesktop.host.portal.Registry", "Register",
                               GLib.Variant("(sa{sv})", (app_id, {})), None, Gio.DBusCallFlags.NONE, 5000, None)
        except GLib.Error:
            pass

    def version(self, iface, prop="version"):
        try:
            r = self.bus.call_sync(BUS, PATH, "org.freedesktop.DBus.Properties", "Get",
                                   GLib.Variant("(ss)", (iface, prop)), None, Gio.DBusCallFlags.NONE, 10000, None)
            return r.unpack()[0]
        except GLib.Error:
            return 0

    def token(self):
        self.n += 1
        return "transia%d_%d" % (os.getpid(), self.n)

    def request(self, iface, method, signature, args, options):
        """Call a portal method and wait (as long as the user needs) for its Response signal."""
        token = self.token()
        options = dict(options, handle_token=GLib.Variant("s", token))
        path = "%s/request/%s/%s" % (PATH, self.sender, token)
        loop, result = GLib.MainLoop(), {}

        def on_response(*a):
            result["code"], result["data"] = a[5].unpack()
            loop.quit()

        sub = self.bus.signal_subscribe(BUS, "org.freedesktop.portal.Request", "Response", path, None,
                                        Gio.DBusSignalFlags.NONE, on_response)
        try:
            self.bus.call_sync(BUS, PATH, iface, method, GLib.Variant(signature, tuple(args) + (options,)),
                               None, Gio.DBusCallFlags.NONE, 30000, None)
            loop.run()
        finally:
            self.bus.signal_unsubscribe(sub)
        if result["code"] != 0:
            raise PortalError("cancelled" if result["code"] == 1 else "failed", "%s: %s" % (method, result["code"]))
        return result["data"]


class Stream:
    def __init__(self, Gst, fd, node):
        desc = ("pipewiresrc fd=%d path=%d do-timestamp=true keepalive-time=500 always-copy=true ! "
                "videoconvert ! video/x-raw,format=BGRx ! appsink name=sink max-buffers=1 drop=true sync=false" % (fd, node))
        self.Gst = Gst
        self.pipe = Gst.parse_launch(desc)
        self.sink = self.pipe.get_by_name("sink")
        self.data, self.w, self.h = None, 0, 0
        self.pipe.set_state(Gst.State.PLAYING)

    def refresh(self, wait_ns):
        err = self.pipe.get_bus().pop_filtered(self.Gst.MessageType.ERROR)
        if err is not None:
            raise PortalError("closed", err.parse_error()[0].message)
        sample = self.sink.emit("try-pull-sample", 0 if self.data is not None else wait_ns)
        if sample is None:
            return
        s = sample.get_caps().get_structure(0)
        buf = sample.get_buffer()
        ok, info = buf.map(self.Gst.MapFlags.READ)
        if ok:
            self.w, self.h = s.get_value("width"), s.get_value("height")
            self.data = bytes(info.data)
            buf.unmap(info)

    def crop(self, fx, fy, fw, fh):
        x = max(0, min(self.w - 1, int(round(fx * self.w))))
        y = max(0, min(self.h - 1, int(round(fy * self.h))))
        w = max(1, min(self.w - x, int(round(fw * self.w))))
        h = max(1, min(self.h - y, int(round(fh * self.h))))
        stride = len(self.data) // self.h
        if x == 0 and w == self.w and stride == self.w * 4:
            return w, h, self.data[y * stride:(y + h) * stride]
        view = memoryview(self.data)
        return w, h, b"".join(view[r * stride + x * 4: r * stride + (x + w) * 4] for r in range(y, y + h))


def capture(cfg, commands):
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst
    Gst.init(None)
    if Gst.ElementFactory.find("pipewiresrc") is None:
        raise PortalError("missing", "pipewiresrc (package pipewire-gstreamer)")
    p = Portal(cfg["app_id"])
    iface = "org.freedesktop.portal.ScreenCast"
    ver = p.version(iface)
    if not ver:
        raise PortalError("unsupported", "ScreenCast portal is not available")
    res = p.request(iface, "CreateSession", "(a{sv})", (), {"session_handle_token": GLib.Variant("s", p.token())})
    session = res["session_handle"]
    types = cfg.get("types", 3) & (p.version(iface, "AvailableSourceTypes") or 1) or 1
    opts = {"types": GLib.Variant("u", types), "multiple": GLib.Variant("b", types == 1)}   # monitors: take them all
    if ver >= 2 and p.version(iface, "AvailableCursorModes") & 1:
        opts["cursor_mode"] = GLib.Variant("u", 1)                 # hidden: the pointer must not be OCR'd
    if ver >= 4:
        opts["persist_mode"] = GLib.Variant("u", 2)                # remember the choice
        if cfg.get("restore_token"):
            opts["restore_token"] = GLib.Variant("s", cfg["restore_token"])
    p.request(iface, "SelectSources", "(oa{sv})", (session,), opts)
    res = p.request(iface, "Start", "(osa{sv})", (session, ""), {})
    closed = []
    p.bus.signal_subscribe(BUS, "org.freedesktop.portal.Session", "Closed", session, None, Gio.DBusSignalFlags.NONE,
                           lambda *a: closed.append(True))
    streams, infos = [], []
    for node, props in res.get("streams", []):
        r, fds = p.bus.call_with_unix_fd_list_sync(BUS, PATH, iface, "OpenPipeWireRemote", GLib.Variant("(oa{sv})", (session, {})),
                                                   GLib.VariantType("(h)"), Gio.DBusCallFlags.NONE, 10000, None, None)
        streams.append(Stream(Gst, fds.get(r.unpack()[0]), node))
        pos, size = props.get("position"), props.get("size")
        infos.append({"source_type": props.get("source_type", types if types in (1, 2) else 1),
                      "pos": list(pos) if pos else None, "size": list(size) if size else None})
    if not streams:
        raise PortalError("failed", "the portal returned no stream")
    send({"type": "ready", "streams": infos, "restore_token": res.get("restore_token", "")})
    ctx = GLib.MainContext.default()
    while True:
        line = commands()
        parts = line.split()
        if not parts or parts[0] == "quit":
            return
        while ctx.iteration(False):
            pass
        if closed:
            send({"ok": False, "error": "closed"})
            return
        try:
            st = streams[int(parts[1])]
            st.refresh(1500 * 1000 * 1000)
            if st.data is None:
                send({"ok": True, "size": 0})
                continue
            w, h, data = st.crop(*map(float, parts[2:6]))
            send({"ok": True, "w": w, "h": h, "fw": st.w, "fh": st.h, "size": len(data)}, data)
        except (PortalError, IndexError, ValueError) as exc:
            send({"ok": False, "error": str(exc)})


def shortcuts(cfg):
    p = Portal(cfg["app_id"])
    iface = "org.freedesktop.portal.GlobalShortcuts"
    if not p.version(iface):
        raise PortalError("unsupported", "GlobalShortcuts portal is not available")
    res = p.request(iface, "CreateSession", "(a{sv})", (), {"session_handle_token": GLib.Variant("s", p.token())})
    session = res["session_handle"]
    loop = GLib.MainLoop()
    p.bus.signal_subscribe(BUS, iface, "Activated", PATH, None, Gio.DBusSignalFlags.NONE,
                           lambda *a: send({"type": "activated", "id": a[5].unpack()[1]}) if a[5].unpack()[0] == session else None)
    wanted = [(i, {"description": GLib.Variant("s", d), "preferred_trigger": GLib.Variant("s", t)}) for i, d, t in cfg["shortcuts"]]
    res = p.request(iface, "BindShortcuts", "(oa(sa{sv})sa{sv})", (session, wanted, ""), {})
    send({"type": "bound", "ids": [s[0] for s in res.get("shortcuts", [])]})
    loop.run()


def main():
    mode, cfg = sys.argv[1], json.loads(sys.argv[2])
    import queue
    lines = queue.Queue()

    def read_stdin():
        for line in sys.stdin:
            lines.put(line)
        os._exit(0)                            # Transia is gone: the portal session closes with us

    threading.Thread(target=read_stdin, daemon=True).start()
    try:
        if mode == "capture":
            capture(cfg, lines.get)
        else:
            shortcuts(cfg)
    except PortalError as exc:
        send({"type": "error", "code": exc.code, "error": str(exc)})
    except Exception as exc:
        send({"type": "error", "code": "failed", "error": "%s: %s" % (type(exc).__name__, exc)})


if __name__ == "__main__":
    main()
