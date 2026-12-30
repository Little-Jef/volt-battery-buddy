"""What's happening on the desktop: windows, and how long you've been away.

Talks to X11 directly, which is fast enough for Volt to ride a moving window.
It only reads window positions and types, never their contents or your typing.
"""
import ctypes as c
import os
from collections import namedtuple

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QGuiApplication

Window = namedtuple("Window", "id kind x y width maximized fullscreen")


# How Volt, his night checklist and his props float over everything without taking the keyboard.
FLOATING = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
if os.environ.get("WAYLAND_DISPLAY"):
    # Some Wayland desktops move his window (GNOME keeps it off the screen's edge, so he'd
    # hover above the floor) or won't move it at all. This way they leave it where he puts it.
    FLOATING |= Qt.WindowType.X11BypassWindowManagerHint


def monitors():
    """The usable area of every monitor."""
    return [screen.availableGeometry() for screen in QGuiApplication.screens()]


def monitor_at(spot):
    """The usable area of the monitor this spot is on, or the nearest one."""
    def distance(area):
        return (max(area.left() - spot.x(), 0, spot.x() - area.right())
                + max(area.top() - spot.y(), 0, spot.y() - area.bottom()))
    return min(monitors(), key=distance)


class _Attributes(c.Structure):
    _fields_ = [("x", c.c_int), ("y", c.c_int), ("width", c.c_int), ("height", c.c_int),
                ("border_width", c.c_int), ("depth", c.c_int), ("visual", c.c_void_p),
                ("root", c.c_ulong), ("c_class", c.c_int), ("bit_gravity", c.c_int),
                ("win_gravity", c.c_int), ("backing_store", c.c_int),
                ("backing_planes", c.c_ulong), ("backing_pixel", c.c_ulong),
                ("save_under", c.c_int), ("colormap", c.c_ulong), ("map_installed", c.c_int),
                ("map_state", c.c_int), ("all_event_masks", c.c_long),
                ("your_event_mask", c.c_long), ("do_not_propagate_mask", c.c_long),
                ("override_redirect", c.c_int), ("screen", c.c_void_p)]


class _Idle(c.Structure):
    _fields_ = [("window", c.c_ulong), ("state", c.c_int), ("kind", c.c_int),
                ("since", c.c_ulong), ("idle", c.c_ulong), ("event_mask", c.c_ulong)]


class _Message(c.Structure):
    _fields_ = [("type", c.c_int), ("serial", c.c_ulong), ("send_event", c.c_int),
                ("display", c.c_void_p), ("window", c.c_ulong), ("kind", c.c_ulong),
                ("format", c.c_int), ("data", c.c_long * 5),
                ("spare", c.c_long * 12)]  # Xlib copies a whole XEvent, which is bigger


class _Rect(c.Structure):
    _fields_ = [("x", c.c_short), ("y", c.c_short), ("width", c.c_ushort), ("height", c.c_ushort)]


_ErrorHandler = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_void_p)
# Windows can close while we're asking about them. Xlib's default is to end the program.
_ignore_errors = _ErrorHandler(lambda _display, _event: 0)


def _function(library, name, result, *arguments):
    f = getattr(library, name)
    f.restype, f.argtypes = result, arguments
    return f


class Desktop:
    def __init__(self):
        try:
            x11, xss, xext = (c.CDLL(n) for n in ("libX11.so.6", "libXss.so.1", "libXext.so.6"))
        except OSError as error:
            raise RuntimeError(f"Volt is missing a system library: {error}") from None
        ptr, ulong, integer = c.c_void_p, c.c_ulong, c.c_int
        _function(x11, "XSetErrorHandler", ptr, _ErrorHandler)(_ignore_errors)
        self.display = _function(x11, "XOpenDisplay", ptr, c.c_char_p)(None)
        if not self.display:
            raise RuntimeError("Volt needs an X11 desktop, or XWayland on a Wayland one.")
        self.root = _function(x11, "XDefaultRootWindow", ulong, ptr)(self.display)
        self._atom = _function(x11, "XInternAtom", ulong, ptr, c.c_char_p, integer)
        self._free = _function(x11, "XFree", integer, ptr)
        self._sync = _function(x11, "XSync", integer, ptr, integer)
        self._property = _function(
            x11, "XGetWindowProperty", integer, ptr, ulong, ulong, c.c_long, c.c_long, integer,
            ulong, c.POINTER(ulong), c.POINTER(integer), c.POINTER(ulong), c.POINTER(ulong),
            c.POINTER(ptr))
        self._attributes = _function(x11, "XGetWindowAttributes", integer, ptr, ulong,
                                     c.POINTER(_Attributes))
        self._translate = _function(
            x11, "XTranslateCoordinates", integer, ptr, ulong, ulong, integer, integer,
            c.POINTER(integer), c.POINTER(integer), c.POINTER(ulong))
        self._idle = _function(xss, "XScreenSaverQueryInfo", integer, ptr, ulong, c.POINTER(_Idle))
        self._suspend = _function(xss, "XScreenSaverSuspend", None, ptr, integer)
        self._shape = _function(xext, "XShapeCombineRectangles", None, ptr, ulong, integer,
                                integer, integer, c.POINTER(_Rect), integer, integer, integer)
        self._send = _function(x11, "XSendEvent", integer, ptr, ulong, integer, c.c_long,
                               c.POINTER(_Message))
        self._power_capable = _function(xext, "DPMSCapable", integer, ptr)
        self._power_on = _function(xext, "DPMSEnable", integer, ptr)
        self._power_level = _function(xext, "DPMSForceLevel", integer, ptr, c.c_ushort)
        self._power = _function(xext, "DPMSInfo", integer, ptr, c.POINTER(c.c_ushort),
                                c.POINTER(c.c_ubyte))
        # XWayland leaves these two out, and would log an error every time we asked.
        self.has_idle, self.has_power = (
            bool(_function(library, name, integer, ptr, c.POINTER(integer), c.POINTER(integer))(
                self.display, c.byref(integer()), c.byref(integer())))
            for library, name in ((xss, "XScreenSaverQueryExtension"), (xext, "DPMSQueryExtension")))
        self.atoms = {}
        self.known = set(self.numbers(self.root, "_NET_CLIENT_LIST"))

    def atom(self, name):
        if name not in self.atoms:
            self.atoms[name] = self._atom(self.display, name.encode(), 0)
        return self.atoms[name]

    def numbers(self, window, name):
        """A window property as a list of numbers, or [] if it has none."""
        kind, size = c.c_ulong(), c.c_int()
        count, more, data = c.c_ulong(), c.c_ulong(), c.c_void_p()
        failed = self._property(self.display, window, self.atom(name), 0, 512, 0, 0, c.byref(kind),
                                c.byref(size), c.byref(count), c.byref(more), c.byref(data))
        if failed or not data.value:
            return []
        values = []
        if size.value == 32:
            values = list(c.cast(data, c.POINTER(c.c_ulong))[:count.value])
        self._free(data)
        return values

    def text(self, window, name):
        """A window property as a list of texts, or [] if it has none."""
        kind, size = c.c_ulong(), c.c_int()
        count, more, data = c.c_ulong(), c.c_ulong(), c.c_void_p()
        failed = self._property(self.display, window, self.atom(name), 0, 64, 0, 0, c.byref(kind),
                                c.byref(size), c.byref(count), c.byref(more), c.byref(data))
        if failed or not data.value:
            return []
        found = c.string_at(data, count.value) if size.value == 8 else b""
        self._free(data)
        return [part.decode("utf-8", "replace") for part in found.split(b"\0") if part]

    def programs(self):
        """Ordinary windows, minimized ones too: [(window, process id, kind of program)]."""
        found = []
        for window in self.numbers(self.root, "_NET_CLIENT_LIST"):
            kinds = self.numbers(window, "_NET_WM_WINDOW_TYPE")
            if kinds and self.atom("_NET_WM_WINDOW_TYPE_NORMAL") not in kinds:
                continue
            pid = (self.numbers(window, "_NET_WM_PID") or [0])[0]
            if pid != os.getpid():
                found.append((window, pid, (self.text(window, "WM_CLASS") or [""])[-1]))
        return found

    def open_windows(self):
        return set(self.numbers(self.root, "_NET_CLIENT_LIST"))

    def close(self, window):
        """Ask a window to close, like clicking its X. It can still ask you to save."""
        message = _Message(type=33, window=window, kind=self.atom("_NET_CLOSE_WINDOW"), format=32)
        message.data[1] = 2  # you asked for it, not the program itself
        self._send(self.display, self.root, 0, 0x180000, c.byref(message))
        self._sync(self.display, 0)

    def is_buried(self, window):
        """Whether an ordinary window is over one that should always be on top."""
        stack = self.numbers(self.root, "_NET_CLIENT_LIST_STACKING")
        if window not in stack:  # hidden, or the desktop doesn't manage it
            return False
        for other in stack[stack.index(window) + 1:]:
            kinds = self.numbers(other, "_NET_WM_WINDOW_TYPE")
            state = self.numbers(other, "_NET_WM_STATE")
            if ((not kinds or self.atom("_NET_WM_WINDOW_TYPE_NORMAL") in kinds)
                    and not any(self.atom("_NET_WM_STATE_" + name) in state
                                for name in ("ABOVE", "FULLSCREEN", "HIDDEN"))):
                return True
        return False

    def put_on_top(self, window):
        """Set "always on top" afresh. Xfce sometimes forgets it, while still listing it as set."""
        for on in (0, 1):
            message = _Message(type=33, window=window, kind=self.atom("_NET_WM_STATE"), format=32)
            message.data[0], message.data[1] = on, self.atom("_NET_WM_STATE_ABOVE")
            message.data[3] = 1
            self._send(self.display, self.root, 0, 0x180000, c.byref(message))
        self._sync(self.display, 0)

    def turn_screen_off(self):
        """Until you touch the mouse or keyboard. False if this desktop won't let him."""
        if not self.has_power or not self._power_capable(self.display):
            return False
        if not self._power_on(self.display):
            return False
        self._sync(self.display, 0)
        if not self._power_level(self.display, 3):
            return False
        self._sync(self.display, 0)
        return True

    def hold_screen(self, on):
        """Keep X11 from blanking the screen when idle. False if this desktop leaves that out."""
        if not self.has_idle:
            return False
        self._suspend(self.display, on)
        self._sync(self.display, 0)
        return True

    def active(self):
        """The window you're using right now, or None."""
        found = self.numbers(self.root, "_NET_ACTIVE_WINDOW")
        return self.window(found[0]) if found and found[0] else None

    def window(self, window):
        """Where a window is, including its title bar. None if closed or minimized."""
        attributes = _Attributes()
        if not self._attributes(self.display, window, c.byref(attributes)):
            return None
        if attributes.map_state != 2:  # 2 means it's on screen
            return None
        x, y, child = c.c_int(), c.c_int(), c.c_ulong()
        if not self._translate(self.display, window, self.root, 0, 0,
                               c.byref(x), c.byref(y), c.byref(child)):
            return None
        left, top, width = x.value, y.value, attributes.width
        frame = self.numbers(window, "_NET_FRAME_EXTENTS")
        if len(frame) == 4:
            left, top, width = left - frame[0], top - frame[2], width + frame[0] + frame[1]
        shadow = self.numbers(window, "_GTK_FRAME_EXTENTS")
        if len(shadow) == 4:
            left, top, width = left + shadow[0], top + shadow[2], width - shadow[0] - shadow[1]
        state = self.numbers(window, "_NET_WM_STATE")
        kinds = self.numbers(window, "_NET_WM_WINDOW_TYPE")
        kind = "normal"
        if kinds and self.atom("_NET_WM_WINDOW_TYPE_NORMAL") not in kinds:
            kind = "desktop" if self.atom("_NET_WM_WINDOW_TYPE_DESKTOP") in kinds else "other"
        return Window(window, kind, left, top, width,
                      self.atom("_NET_WM_STATE_MAXIMIZED_VERT") in state,
                      self.atom("_NET_WM_STATE_FULLSCREEN") in state)

    def new_popup(self):
        """Where a notification just appeared, or None. Only its position is ever looked at."""
        windows = set(self.numbers(self.root, "_NET_CLIENT_LIST"))
        fresh, self.known = windows - self.known, windows
        for window in fresh:
            if self.atom("_NET_WM_WINDOW_TYPE_NOTIFICATION") in self.numbers(
                    window, "_NET_WM_WINDOW_TYPE"):
                place = self.window(window)
                if place:
                    return place.x + place.width / 2, place.y + 30
        return None

    def idle_seconds(self):
        """Seconds since the mouse or keyboard was last used. Always 0 if there's no telling."""
        info = _Idle()
        if not self.has_idle or not self._idle(self.display, self.root, c.byref(info)):
            return 0
        return info.idle / 1000

    def screen_off(self):
        level, enabled = c.c_ushort(), c.c_ubyte()
        return bool(self.has_power and self._power(self.display, c.byref(level), c.byref(enabled))
                    and enabled.value and level.value)

    def catch_clicks_in(self, window, rects):
        """Let clicks through a window everywhere except these (x, y, width, height) boxes."""
        boxes = (_Rect * len(rects))(*[_Rect(*(int(n) for n in r)) for r in rects])
        self._shape(self.display, window, 2, 0, 0, boxes, len(rects), 0, 0)
        self._sync(self.display, 0)
