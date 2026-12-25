"""Checks that Volt hears each desktop's lock screen, over a real but private message bus."""
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
LISTEN = """
import sys
sys.dont_write_bytecode = True
from PyQt6.QtCore import QCoreApplication, QTimer
from PyQt6.QtDBus import QDBusConnection, QDBusMessage
from senses import Senses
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


@unittest.skipUnless(shutil.which("dbus-run-session"), "needs dbus-run-session")
class LockScreenTest(unittest.TestCase):
    def heard(self, name):
        done = subprocess.run(["dbus-run-session", "--", sys.executable, "-c", LISTEN, name],
                              cwd=PROJECT, capture_output=True, text=True, timeout=30)
        return done.stdout.strip() or done.stderr

    def test_hears_xfce_and_cinnamon_lock(self):
        self.assertEqual(self.heard("org.xfce.ScreenSaver"), "[True, False]")
        self.assertEqual(self.heard("org.cinnamon.ScreenSaver"), "[True, False]")

    def test_ignores_anything_else(self):
        self.assertEqual(self.heard("org.example.ScreenSaver"), "[]")


if __name__ == "__main__":
    unittest.main()
