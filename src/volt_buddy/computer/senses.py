"""System events Volt can notice: Wi-Fi, USB devices, the charger, the lock screen, music, and heat.

The system announces all of these except heat, so nothing here has to keep checking.
"""
import socket
from pathlib import Path

from PyQt6.QtCore import QObject, QSocketNotifier, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import QDBusConnection, QDBusInterface, QDBusMessage

NETWORK = ("org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager",
           "org.freedesktop.NetworkManager")
DISKS = ("org.freedesktop.UDisks2", "/org/freedesktop/UDisks2",
         "org.freedesktop.DBus.ObjectManager")
SCREENSAVERS = ("org.xfce.ScreenSaver", "org.cinnamon.ScreenSaver",
                "org.freedesktop.ScreenSaver", "org.gnome.ScreenSaver")
BUS = ("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus")
PLAYER, PLAYER_PATH = "org.mpris.MediaPlayer2", "/org/mpris/MediaPlayer2"  # music players and browsers
CONNECTED = 60  # NetworkManager: 60 and 70 mean there's a working network


DEVICES = Path("/sys")
STORAGE, HUB = "08", "09"
# Short enough to fit on his sign
GADGETS = {"01": "Headset", "02": "Network", "06": "Phone", "07": "Printer", "0e": "Camera",
           "e0": "Wireless"}


def read_text(path):
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def describe_gadget(folder):
    """What a USB device is, or None for drives, hubs and built-in parts."""
    parts = [(read_text(p / "bInterfaceClass"), read_text(p / "bInterfaceProtocol"))
             for p in sorted(folder.glob("*:*"))]
    classes = {kind for kind, _protocol in parts}
    if not parts or STORAGE in classes or read_text(folder / "bDeviceClass") == HUB \
            or read_text(folder / "removable") == "fixed":
        return None
    keyboard, mouse = ("03", "01") in parts, ("03", "02") in parts
    if keyboard and mouse:
        return "Mouse + keys"
    if keyboard or mouse:
        return "Keyboard" if keyboard else "Mouse"
    return next((GADGETS[c] for c in sorted(classes) if c in GADGETS), "Some gadget")


def find_thermometer():
    """The processor's sensor, which goes by different names on different computers."""
    found = {read_text(folder / "name"): folder / "temp1_input"
             for folder in (DEVICES / "class/hwmon").glob("hwmon*")}
    return next((found[name] for name in ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz")
                 if name in found), None)


class Senses(QObject):
    online_changed = pyqtSignal(bool)
    drive_added = pyqtSignal(str)
    drive_named = pyqtSignal(str)
    drive_removed = pyqtSignal()
    gadget_added = pyqtSignal(str)
    gadget_removed = pyqtSignal(str)
    power_changed = pyqtSignal()
    locked = pyqtSignal(bool)
    music_changed = pyqtSignal(bool)

    def __init__(self, bus=None):
        super().__init__()
        self.bus = bus or QDBusConnection.systemBus()
        self.drives = set()
        self.thermometer = find_thermometer()
        state = self.get(NETWORK[0], NETWORK[1], NETWORK[2], "State")
        self.online = state is None or state >= CONNECTED
        self.bus.connect(*NETWORK, "StateChanged", self.network_message)
        self.bus.connect("org.freedesktop.UPower", "/org/freedesktop/UPower",
                         "org.freedesktop.DBus.Properties", "PropertiesChanged",
                         self.power_message)
        self.session = QDBusConnection.sessionBus()
        for screensaver in SCREENSAVERS:
            self.session.connect("", "", screensaver, "ActiveChanged", self.lock_message)
        self.playing = set()  # the players making music right now, by their address on the bus
        self.session.connect("", PLAYER_PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                             self.player_message)
        self.session.connect(*BUS, "NameOwnerChanged", self.name_message)
        names = QDBusInterface(*BUS, self.session).call("ListNames").arguments()
        for name in names[0] if names and isinstance(names[0], list) else ():
            if name.startswith(PLAYER + "."):
                self.meet_player(name)
        self.bus.connect(*DISKS, "InterfacesAdded", self.disk_added_message)
        self.bus.connect(*DISKS, "InterfacesRemoved", self.disk_removed_message)

        self.gadgets = {}  # {device path: kind}, starting with what's already plugged in
        for folder in (DEVICES / "bus/usb/devices").glob("*-*"):
            found = describe_gadget(folder) if ":" not in folder.name else None
            if found:
                self.gadgets["/" + str(folder.resolve().relative_to(DEVICES))] = found
        try:  # the kernel announces every device here, and any program may listen
            self.kernel = socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM | socket.SOCK_NONBLOCK, 15)
            self.kernel.bind((0, 1))
        except OSError:
            return
        self.listener = QSocketNotifier(self.kernel.fileno(), QSocketNotifier.Type.Read, self)
        self.listener.activated.connect(self.hear_kernel)

    def hear_kernel(self, *_):
        while True:
            try:
                message = self.kernel.recv(65536)
            except BlockingIOError:
                return
            except OSError:  # too many at once; the next ones still arrive
                continue
            self.device_message(message)

    def device_message(self, message):
        fields = dict(part.split("=", 1) for part in message.decode(errors="replace").split("\0")
                      if "=" in part)
        if fields.get("DEVTYPE") != "usb_device":
            return
        path = fields.get("DEVPATH", "")
        if fields.get("ACTION") == "add":  # give it a moment to say what it is
            QTimer.singleShot(900, lambda: self.meet_gadget(path))
        elif fields.get("ACTION") == "remove" and path in self.gadgets:
            self.gadget_removed.emit(self.gadgets.pop(path))

    def meet_gadget(self, path):
        found = describe_gadget(DEVICES / path.lstrip("/"))
        if found and path not in self.gadgets:
            self.gadgets[path] = found
            self.gadget_added.emit(found)

    @property
    def music(self):
        return bool(self.playing)

    def meet_player(self, name):
        """Find out whether a player that was already there, or just opened, is playing."""
        owner = QDBusInterface(*BUS, self.session).call("GetNameOwner", name).arguments()
        status = self.get(name, PLAYER_PATH, PLAYER + ".Player", "PlaybackStatus", self.session)
        if owner and status is not None:
            self.set_playing(owner[0], status == "Playing")

    def set_playing(self, player, playing):
        before = self.music
        (self.playing.add if playing else self.playing.discard)(player)
        if self.music != before:
            self.music_changed.emit(self.music)

    def get(self, service, path, interface, name, bus=None):
        """One property from a service, or None."""
        properties = QDBusInterface(service, path, "org.freedesktop.DBus.Properties", bus or self.bus)
        properties.setTimeout(1000)
        reply = properties.call("Get", interface, name)
        if reply.type() != QDBusMessage.MessageType.ReplyMessage or not reply.arguments():
            return None
        return reply.arguments()[0]

    @pyqtSlot(QDBusMessage)
    def network_message(self, message):
        online = int(message.arguments()[0]) >= CONNECTED
        if online != self.online:
            self.online = online
            self.online_changed.emit(online)

    @pyqtSlot(QDBusMessage)
    def power_message(self, _message):
        self.power_changed.emit()

    @pyqtSlot(QDBusMessage)
    def lock_message(self, message):
        self.locked.emit(bool(message.arguments()[0]))

    @pyqtSlot(QDBusMessage)
    def player_message(self, message):
        """Players also announce what's playing. Only whether they're playing is ever looked at."""
        changed = message.arguments()[1]
        if "PlaybackStatus" in changed:
            self.set_playing(message.service(), changed["PlaybackStatus"] == "Playing")

    @pyqtSlot(QDBusMessage)
    def name_message(self, message):
        name, _old, new = message.arguments()
        if not new:
            self.set_playing(name, False)
        elif name.startswith(PLAYER + "."):  # give it a moment to get ready
            QTimer.singleShot(900, lambda: self.meet_player(name))

    @pyqtSlot(QDBusMessage)
    def disk_added_message(self, message):
        path = message.arguments()[0]
        path = path.path() if hasattr(path, "path") else str(path)
        drive = "org.freedesktop.UDisks2.Drive"
        if "/drives/" in path and path not in self.drives:
            if self.get(DISKS[0], path, drive, "ConnectionBus") == "usb":
                self.drives.add(path)
                name = self.get(DISKS[0], path, drive, "Model") or "USB drive"
                self.drive_added.emit(str(name).strip())
        elif "/block_devices/" in path:
            block = "org.freedesktop.UDisks2.Block"
            owner = self.get(DISKS[0], path, block, "Drive")
            owner = owner.path() if hasattr(owner, "path") else str(owner)
            label = self.get(DISKS[0], path, block, "IdLabel")
            if owner in self.drives and label:
                self.drive_named.emit(str(label))

    @pyqtSlot(QDBusMessage)
    def disk_removed_message(self, message):
        path = message.arguments()[0]
        path = path.path() if hasattr(path, "path") else str(path)
        if path in self.drives:
            self.drives.discard(path)
            self.drive_removed.emit()

    def temperature(self):
        """Processor temperature in Celsius, or None."""
        try:
            return int(self.thermometer.read_text()) / 1000
        except (AttributeError, OSError, ValueError):
            return None
