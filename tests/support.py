"""A pretend desktop and battery for the tests, so they never touch your real ones.

Time is simulated too, so minutes of Volt's life pass in moments.
"""
import os
import random
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from PyQt6 import sip  # noqa: E402
from PyQt6.QtCore import QObject, QRect, pyqtSignal  # noqa: E402
from PyQt6.QtGui import QImage, QPainter  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from volt_buddy import buddy  # noqa: E402
from volt_buddy.computer import desktop, system  # noqa: E402
from volt_buddy.computer.desktop import Window  # noqa: E402
from volt_buddy.power import battery, battery_limit  # noqa: E402
from volt_buddy.windows import panel  # noqa: E402
from volt_buddy.windows.menu import Menu  # noqa: E402

app = QApplication.instance() or QApplication([])
BATTERY = {"percent": 60, "status": "Discharging", "plugged": False, "health": 86,
           "watts": 9.0, "hours": 3.0}


class PretendDesktop:
    def __init__(self):
        self.front, self.idle, self.popup = None, 0, None
        self.open, self.stubborn, self.asked, self.dark = [], set(), [], False
        self.buried, self.lifts = False, 0

    def active(self):
        return self.front

    def window(self, window):
        return self.front if self.front and self.front.id == window else None

    def is_buried(self, _window):
        return self.buried

    def put_on_top(self, _window):
        self.lifts += 1

    def programs(self):
        return self.open

    def open_windows(self):
        return {window for window, _pid, _kind in self.open}

    def close(self, window):
        self.asked.append(window)
        if window not in self.stubborn:
            self.open = [program for program in self.open if program[0] != window]

    def turn_screen_off(self):
        self.dark = True
        return True

    def idle_seconds(self):
        return self.idle

    def catch_clicks_in(self, *_):
        pass

    def screen_off(self):
        return False

    def new_popup(self):
        popup, self.popup = self.popup, None
        return popup


class PretendAwake:
    works = True

    def __init__(self, _desktop):
        self.on = False

    def keep(self, on):
        self.on = on and self.works
        return self.works or not on


class PretendSenses(QObject):
    online_changed = pyqtSignal(bool)
    drive_added = pyqtSignal(str)
    drive_named = pyqtSignal(str)
    drive_removed = pyqtSignal()
    gadget_added = pyqtSignal(str)
    gadget_removed = pyqtSignal(str)
    power_changed = pyqtSignal()
    locked = pyqtSignal(bool)
    music_changed = pyqtSignal(bool)
    online, warmth, music = True, 50, False

    def play(self, music):
        self.music = music
        self.music_changed.emit(music)

    def temperature(self):
        return self.warmth


class VoltCase(unittest.TestCase):
    """A test with a Volt on a pretend desktop, in self.volt. run_for() makes time pass."""

    def setUp(self):
        random.seed(1)
        os.environ.pop("WAYLAND_DISPLAY", None)
        folder = Path(tempfile.mkdtemp())  # kept after the test, so nothing late reaches your real files
        battery.DATA, battery.SETTINGS = folder, folder / "settings.json"
        battery.HEALTH_LOG = folder / "health.csv"
        panel.AUTOSTART = folder / "autostart.desktop"
        self.battery = dict(BATTERY)
        self.replace(battery, "read", lambda: dict(self.battery))
        self.replace(buddy, "Desktop", PretendDesktop)
        self.replace(buddy, "Senses", PretendSenses)
        self.replace(buddy, "Awake", PretendAwake)
        self.offer_limits("100", "80", "70", "auto")  # whatever this computer is
        self.replace(buddy.Buddy, "hour", staticmethod(lambda: self.hour))
        self.hour = 14
        self.replace(buddy.Buddy, "today", staticmethod(lambda: self.date))
        self.date = date(2026, 6, 10)
        self.skipped = 0
        self.replace(buddy.Buddy, "seconds", lambda volt: volt.clock + self.skipped)
        self.volt = buddy.Buddy()
        self.volt.timer.stop()
        self.default_battery_visuals = (
            self.volt.rig.show_sign, self.volt.rig.show_percent, self.volt.rig.show_cable,
            self.volt.panel.show_sign.isChecked(), self.volt.panel.show_percent.isChecked(),
            self.volt.panel.show_cable.isChecked())
        for switch in (self.volt.panel.show_sign, self.volt.panel.show_percent,
                       self.volt.panel.show_cable):
            switch.setChecked(True)
        self.volt.show()
        self.area = self.volt.area()
        self.canvas = QImage(290, 290, QImage.Format.Format_ARGB32_Premultiplied)

    def tearDown(self):
        if sip.isdeleted(self.volt):
            return
        popup = QApplication.activePopupWidget()
        if isinstance(popup, Menu):
            popup.close()
            QTest.qWait(150)
        if self.volt.companion is not None:
            self.volt.companion.shutdown()
            self.volt.companion.close()
        self.volt.close()

    def replace(self, where, name, new):
        """Swap part of Volt for a pretend one until the test ends."""
        patch = mock.patch.object(where, name, new)
        patch.start()
        self.addCleanup(patch.stop)

    def offer_limits(self, *limits):
        self.replace(battery_limit, "options", lambda: limits)

    def bedside(self):
        """Open the checklist with a heavy browser, a small editor and a heavy terminal."""
        self.volt.desktop.open = [(1, 10, "Firefox"), (2, 20, "Mousepad"), (3, 30, "QTerminal")]
        P = system.Process
        before = (1000, 0), {p: P(1, "x", 0, 0) for p in (10, 11, 20, 30, 31)}
        after = (2000, 0), {10: P(1, "firefox", 10, 0.3), 11: P(10, "Web Content", 90, 0.5),
                            20: P(1, "mousepad", 0, 0.05), 30: P(1, "qterminal", 0, 0.1),
                            31: P(30, "node", 50, 2.0)}
        with mock.patch.object(system, "snapshot", side_effect=[before, after]):
            self.volt.prepare_night()
            self.volt.card.look.stop()
            self.volt.card.fill()
        return self.volt.card

    def run_for(self, seconds, fps=60, each=None):
        seen = []
        for i in range(int(seconds * fps)):
            if each:
                each(i / fps)
            self.volt.step(1 / fps)
            if i % 5 == 0:
                painter = QPainter(self.canvas)
                self.volt.rig.paint(painter)
                painter.end()
            if not seen or seen[-1] != self.volt.state:
                seen.append(self.volt.state)
        return seen

    def window(self, x=150, y=350, width=500, **changes):
        base = Window(7, "normal", x, y, width, False, False)
        self.volt.desktop.front = base._replace(**changes)
        return self.volt.desktop.front

    def land_on_window(self):
        w = self.window()
        self.run_for(6)
        self.assertEqual(self.volt.perch.window, 7)
        self.volt.next_walk = 1e9
        self.run_for(4)
        return w

    def monitors(self, *areas):
        """Plug in these monitors, given as (x, y, width, height)."""
        found = [QRect(*area) for area in areas]
        for module in (desktop, buddy):
            patch = mock.patch.object(module, "monitors", lambda: found)
            patch.start()
            self.addCleanup(patch.stop)
        return found

    def two_monitors(self):
        self.volt.next_walk = 1e9
        return self.monitors((0, 0, 1920, 1080), (1920, 0, 1920, 1080))

    def signs_during(self, seconds, each=None):
        seen = set()

        def look(t):
            seen.add(self.volt.sign_text()[0])
            seen.add(self.volt.act)
            if each:
                each(t)
        self.run_for(seconds, each=look)
        return seen

    def pick(self, name):
        menu = self.volt.menu
        menu.choose([item.name for item in menu.items].index(name))
