"""System events Volt can notice: Wi-Fi, USB drives, the charger, the lock screen, and heat.

The system announces all of these except heat, so nothing here has to keep checking.
"""
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import QDBusConnection, QDBusInterface, QDBusMessage

NETWORK = ("org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager",
           "org.freedesktop.NetworkManager")
DISKS = ("org.freedesktop.UDisks2", "/org/freedesktop/UDisks2",
         "org.freedesktop.DBus.ObjectManager")
CONNECTED = 60  # NetworkManager: 60 and 70 mean there's a working network


def find_thermometer():
    for folder in Path("/sys/class/hwmon").glob("hwmon*"):
        try:
            if (folder / "name").read_text().strip() == "coretemp":
                return folder / "temp1_input"
        except OSError:
            pass
    return None


class Senses(QObject):
    online_changed = pyqtSignal(bool)
    drive_added = pyqtSignal(str)
    drive_named = pyqtSignal(str)
    drive_removed = pyqtSignal()
    power_changed = pyqtSignal()
    locked = pyqtSignal(bool)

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
        self.session.connect("", "", "org.xfce.ScreenSaver", "ActiveChanged", self.lock_message)
        self.bus.connect(*DISKS, "InterfacesAdded", self.disk_added_message)
        self.bus.connect(*DISKS, "InterfacesRemoved", self.disk_removed_message)

    def get(self, service, path, interface, name):
        """One property from a system service, or None."""
        properties = QDBusInterface(service, path, "org.freedesktop.DBus.Properties", self.bus)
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
