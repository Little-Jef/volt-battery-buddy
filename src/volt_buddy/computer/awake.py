"""Keeps the screen on while you want it to be: no blanking, locking or idle sleep.

He asks the lock screen, the power manager and X11, the same way a video player does. All
of them forget the request by themselves if Volt quits or crashes.
"""
from PyQt6.QtCore import QMetaType, QObject, pyqtSlot
from PyQt6.QtDBus import QDBusArgument, QDBusConnection, QDBusInterface, QDBusMessage

# service, path and interface of everything that might turn the screen off or lock it
KEEPERS = (("org.xfce.ScreenSaver", "/org/xfce/ScreenSaver", "org.xfce.ScreenSaver"),
           ("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver",
            "org.freedesktop.ScreenSaver"),
           ("org.freedesktop.PowerManagement", "/org/freedesktop/PowerManagement/Inhibit",
            "org.freedesktop.PowerManagement.Inhibit"))
WAIT = 1000  # milliseconds for each to answer


class Awake(QObject):
    def __init__(self, desktop, bus=None):
        super().__init__()
        self.desktop = desktop
        self.bus = bus or QDBusConnection.sessionBus()
        self.on = False
        self.cookies = {}  # service -> the number that ends the request
        for service, _path, _interface in KEEPERS:  # they can start later than Volt, or restart
            self.bus.connect("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                             "NameOwnerChanged", [service], "sss", self.owner_changed)

    @pyqtSlot(QDBusMessage)
    def owner_changed(self, message):
        service, _old, new = message.arguments()
        self.cookies.pop(service, None)  # whoever gave it out is gone
        if new:
            self.arrived(service)

    def call(self, keeper, method, *arguments):
        remote = QDBusInterface(*keeper, self.bus)
        remote.setTimeout(WAIT)
        reply = remote.call(method, *arguments)
        return reply if reply.type() == QDBusMessage.MessageType.ReplyMessage else None

    def ask(self, keeper):
        reply = self.call(keeper, "Inhibit", "Volt", "You asked him to keep the screen on")
        if reply is not None and reply.arguments():
            self.cookies[keeper[0]] = reply.arguments()[0]

    def arrived(self, service):
        if self.on and service not in self.cookies:
            self.ask(next(keeper for keeper in KEEPERS if keeper[0] == service))

    def keep(self, on):
        """Start or stop. False if nothing on this desktop would listen."""
        self.on = on
        held = self.desktop.hold_screen(on)
        names = self.bus.interface()
        for keeper in KEEPERS:
            service = keeper[0]
            if on and service not in self.cookies:
                if names is not None and names.isServiceRegistered(service).value():
                    self.ask(keeper)
            elif not on and service in self.cookies:
                cookie = QDBusArgument()  # a plain number would be sent as the wrong type
                cookie.add(self.cookies.pop(service), QMetaType.Type.UInt.value)
                self.call(keeper, "UnInhibit", cookie)
        return not on or held or bool(self.cookies)
