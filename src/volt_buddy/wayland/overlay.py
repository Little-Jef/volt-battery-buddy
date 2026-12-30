"""Optional Wayland layer-shell pet, loaded only when its dependencies are available."""
import time
from datetime import date

from PyQt6.QtCore import QTimer, QUrl, pyqtProperty
from PyQt6.QtGui import QPainter, QRegion
from PyQt6.QtQml import QQmlApplicationEngine, qmlRegisterType
from PyQt6.QtQuick import QQuickPaintedItem

from volt_buddy.character import outfits
from volt_buddy.character.rig import Rig
from volt_buddy.power import battery


class WalkingPortrait(QQuickPaintedItem):
    def __init__(self, parent=None):
        super().__init__(parent)
        settings = battery.load_settings()
        self.rig = Rig()
        self.rig.configure(settings)
        chosen = settings.get("outfit", "auto")
        self.rig.wear(outfits.for_today(date.today()) if chosen == "auto"
                      else None if chosen == "none" else chosen)
        self.rig.stride = 0.0
        self._direction = 1
        self._last_frame = time.monotonic()
        self.timer = QTimer(self, timeout=self.advance)
        self.timer.start(150)

    @pyqtProperty(int)
    def direction(self):
        return self._direction

    @direction.setter
    def direction(self, direction):
        self._direction = direction
        self.rig.aim(turn=direction * 0.5)

    def advance(self):
        now = time.monotonic()
        elapsed, self._last_frame = min(now - self._last_frame, 0.25), now
        self.rig.stride = (self.rig.stride + elapsed * 0.7) % 1
        self.rig.step(elapsed)
        self.update()

    def set_active(self, active):
        if active:
            self._last_frame = time.monotonic()
            self.timer.start(150)
        else:
            self.timer.stop()

    def set_battery(self, info):
        percent = info.get("percent")
        if info.get("status") == "No battery" or percent is None:
            self.rig.show("No battery", "", 0)
        else:
            self.rig.show(f"{percent}%", info.get("status", ""), percent)
        self.update()

    def paint(self, painter):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(90, 145)
        painter.scale(0.7, 0.7)
        self.rig.paint(painter)


qmlRegisterType(WalkingPortrait, "VoltCompanion", 1, 0, "WalkingPortrait")

_QML = b"""
import QtQuick
import org.kde.layershell 1.0 as Shell
import VoltCompanion 1.0

Window {
    id: pet
    width: 180
    height: 170
    color: "transparent"
    visible: true
    property int offset: 30
    property int direction: 1
    property bool paused: false
    signal dashboardRequested()
    signal petClosed()

    Shell.Window.scope: "volt-companion"
    Shell.Window.anchors: Shell.Window.AnchorBottom | Shell.Window.AnchorLeft
    Shell.Window.layer: Shell.Window.LayerTop
    Shell.Window.exclusionZone: -1
    Shell.Window.keyboardInteractivity: Shell.Window.KeyboardInteractivityNone
    Shell.Window.activateOnShow: false
    Shell.Window.margins.left: offset

    WalkingPortrait {
        objectName: "portrait"
        anchors.fill: parent
        direction: pet.direction
    }

    MouseArea {
        anchors.fill: parent
        onClicked: pet.dashboardRequested()
    }

    Timer {
        interval: 150
        repeat: true
        running: pet.visible && !pet.paused
        onTriggered: {
            let limit = Math.max(0, pet.screen ? pet.screen.width - pet.width : 0)
            let next = pet.offset + 2 * pet.direction
            if (next >= limit) {
                pet.direction = -1
                next = limit
            } else if (next <= 0) {
                pet.direction = 1
                next = 0
            }
            pet.offset = next
        }
    }
    onClosing: pet.petClosed()
}
"""


class NativeOverlay:
    def __init__(self, opened, closed, info):
        self.engine = QQmlApplicationEngine()
        self.engine.loadData(_QML, QUrl("file:///volt-native-overlay.qml"))
        windows = self.engine.rootObjects()
        if not windows:
            raise RuntimeError("Qt could not load the LayerShellQt QML module.")
        self.window = windows[0]
        self.window.setMask(QRegion(30, 8, 120, 142))
        self.window.dashboardRequested.connect(opened)
        self.window.petClosed.connect(closed)
        self.portrait = self.window.findChild(WalkingPortrait, "portrait")
        if self.portrait is None:
            self.window.close()
            raise RuntimeError("Qt could not create Volt's native portrait.")
        self.set_battery(info)

    def set_battery(self, info):
        self.portrait.set_battery(info)

    def set_paused(self, paused):
        self.window.setProperty("paused", paused)
        self.portrait.set_active(not paused)

    def set_locked(self, locked):
        self.window.setVisible(not locked)

    def close(self):
        self.portrait.set_active(False)
        self.window.close()
