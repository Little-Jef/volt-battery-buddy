"""Checks that Volt hears lock screens and music players, over a real but private message bus."""
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent / "src"
LISTEN = """
import sys
sys.dont_write_bytecode = True
from PyQt6.QtCore import QCoreApplication, QTimer
from PyQt6.QtDBus import QDBusConnection, QDBusMessage
from volt_buddy.computer.senses import Senses
app = QCoreApplication([])
heard = []
senses = Senses(QDBusConnection.sessionBus())
senses.locked.connect(heard.append)
other = QDBusConnection.connectToBus(QDBusConnection.BusType.SessionBus, "the lock screen")

def announce(locked):
    signal = QDBusMessage.createSignal("/" + sys.argv[1].replace(".", "/"), sys.argv[1], "ActiveChanged")
    signal.setArguments([locked])
    other.send(signal)

QTimer.singleShot(200, lambda: announce(True))
QTimer.singleShot(400, lambda: announce(False))
QTimer.singleShot(800, app.quit)
app.exec()
print(heard)
"""

PLAYER = """
from PyQt6.QtCore import QCoreApplication, QObject, pyqtClassInfo, pyqtProperty
from PyQt6.QtDBus import QDBusConnection

@pyqtClassInfo("D-Bus Interface", "org.mpris.MediaPlayer2.Player")
class Player(QObject):
    PlaybackStatus = pyqtProperty(str, lambda self: "Playing")

app = QCoreApplication([])
bus, player = QDBusConnection.sessionBus(), Player()
bus.registerObject("/org/mpris/MediaPlayer2", player, QDBusConnection.RegisterOption.ExportAllProperties)
bus.registerService("org.mpris.MediaPlayer2.pretend")
print("open", flush=True)
app.exec()
"""
MUSIC = """
import subprocess
import sys
sys.dont_write_bytecode = True
from PyQt6.QtCore import QCoreApplication, QTimer
from PyQt6.QtDBus import QDBusConnection, QDBusMessage
from volt_buddy.computer.senses import Senses

def open_player():
    player = subprocess.Popen([sys.executable, "-c", sys.argv[1]], stdout=subprocess.PIPE)
    player.stdout.readline()
    return player

def announce(bus, **changed):
    signal = QDBusMessage.createSignal("/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties",
                                       "PropertiesChanged")
    signal.setArguments(["org.mpris.MediaPlayer2.Player", changed, []])
    bus.send(signal)

app = QCoreApplication([])
heard = []
SCENE
senses.music_changed.connect(heard.append)
QTimer.singleShot(END, app.quit)
app.exec()
print(heard)
"""


@unittest.skipUnless(shutil.which("dbus-run-session"), "needs dbus-run-session")
class LockScreenTest(unittest.TestCase):
    def heard(self, name):
        done = subprocess.run(["dbus-run-session", "--", sys.executable, "-c", LISTEN, name],
                              cwd=SOURCE, capture_output=True, text=True, timeout=30)
        return done.stdout.strip() or done.stderr

    def test_hears_xfce_and_cinnamon_lock(self):
        self.assertEqual(self.heard("org.xfce.ScreenSaver"), "[True, False]")
        self.assertEqual(self.heard("org.cinnamon.ScreenSaver"), "[True, False]")

    def test_ignores_anything_else(self):
        self.assertEqual(self.heard("org.example.ScreenSaver"), "[]")


@unittest.skipUnless(shutil.which("dbus-run-session"), "needs dbus-run-session")
class MusicTest(unittest.TestCase):
    def heard(self, scene, end=700):
        code = MUSIC.replace("SCENE", "\n".join(line.strip() for line in scene.strip().splitlines()))
        done = subprocess.run(["dbus-run-session", "--", sys.executable, "-c",
                               code.replace("END", str(end)), PLAYER],
                              cwd=SOURCE, capture_output=True, text=True, timeout=30)
        return done.stdout.strip() or done.stderr

    def test_hears_playing_pausing_and_nothing_else(self):
        self.assertEqual(self.heard("""
            senses = Senses(QDBusConnection.sessionBus())
            heard.append(senses.music)
            one = QDBusConnection.connectToBus(QDBusConnection.BusType.SessionBus, "one")
            two = QDBusConnection.connectToBus(QDBusConnection.BusType.SessionBus, "two")
            QTimer.singleShot(100, lambda: announce(one, Metadata={"xesam:title": "A song"}, Volume=0.5))
            QTimer.singleShot(200, lambda: announce(one, PlaybackStatus="Playing"))
            QTimer.singleShot(300, lambda: announce(two, PlaybackStatus="Playing"))
            QTimer.singleShot(400, lambda: announce(one, PlaybackStatus="Paused"))
            QTimer.singleShot(500, lambda: announce(two, PlaybackStatus="Stopped"))
        """), "[False, True, False]")

    def test_notices_a_player_opening_and_closing(self):
        self.assertEqual(self.heard("""
            senses = Senses(QDBusConnection.sessionBus())
            opened = []
            QTimer.singleShot(50, lambda: opened.append(open_player()))
            QTimer.singleShot(1500, lambda: opened[0].kill())
        """, 1900), "[True, False]")

    def test_notices_music_that_was_already_playing(self):
        self.assertEqual(self.heard("""
            player = open_player()
            senses = Senses(QDBusConnection.sessionBus())
            heard.append(senses.music)
            player.kill()
        """, 300), "[True, False]")


if __name__ == "__main__":
    unittest.main()
