"""Checks Volt's behavior on a pretend desktop, much faster than real time.

Run from the project folder:  python3 -m unittest discover tests
"""
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt6.QtCore import QPointF  # noqa: E402
from PyQt6.QtGui import QImage, QPainter  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import battery  # noqa: E402
import buddy  # noqa: E402
import panel  # noqa: E402
from desktop import Window  # noqa: E402
from rig import SPRINGS, Rig  # noqa: E402

app = QApplication.instance() or QApplication([])
BATTERY = {"percent": 60, "status": "Discharging", "plugged": False, "health": 86,
           "watts": 9.0, "hours": 3.0}


class PretendDesktop:
    def __init__(self):
        self.front, self.idle = None, 0

    def active(self):
        return self.front

    def window(self, window):
        return self.front if self.front and self.front.id == window else None

    def idle_seconds(self):
        return self.idle

    def catch_clicks_in(self, *_):
        pass


class VoltTest(unittest.TestCase):
    def setUp(self):
        random.seed(1)
        folder = Path(tempfile.mkdtemp())
        battery.DATA, battery.SETTINGS = folder, folder / "settings.json"
        battery.HEALTH_LOG = folder / "health.csv"
        panel.AUTOSTART = folder / "autostart.desktop"
        self.battery = dict(BATTERY)
        battery.read = lambda: dict(self.battery)
        buddy.Desktop = PretendDesktop
        self.volt = buddy.Buddy()
        self.volt.timer.stop()
        self.volt.show()
        self.area = self.volt.area()
        self.canvas = QImage(290, 290, QImage.Format.Format_ARGB32_Premultiplied)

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

    def test_springs_settle_at_any_frame_rate(self):
        for fps in (4, 10, 60):
            rig = Rig()
            rig.aim(**{name: 1 for name in SPRINGS})
            rig.kick(squash=8, swing=300, ear_l=-500)
            for _ in range(6 * fps):
                rig.step(1 / fps)
            for name in SPRINGS:
                self.assertAlmostEqual(rig.value[name], 1, delta=0.03, msg=f"{name} at {fps} fps")

    def test_flies_to_window_and_lands_on_top(self):
        self.window()
        seen = self.run_for(6)
        for state in ("crouch", "fly", "stand"):
            self.assertIn(state, seen)
        self.assertEqual(self.volt.feet.y(), 350)

    def test_rides_a_window_moved_gently(self):
        self.land_on_window()
        self.volt.offset = 300
        self.run_for(1)
        offset = self.volt.feet.x() - 150
        # far enough left that part of the window leaves the screen
        seen = self.run_for(1, each=lambda t: self.window(x=int(150 - 200 * t)))
        self.assertEqual(seen, ["stand"])
        self.assertAlmostEqual(self.volt.feet.x() - self.volt.desktop.front.x, offset, delta=1)

    def test_falls_off_a_yanked_window_then_returns(self):
        self.land_on_window()
        seen = self.run_for(12, each=lambda t: self.window(x=int(150 + min(3500 * t, 110))))
        self.assertIn("tumble", seen)
        self.assertEqual(self.volt.feet.y(), 350)

    def test_window_closing_or_maximizing_sends_him_to_the_floor(self):
        for change in (lambda: setattr(self.volt.desktop, "front", None),
                       lambda: self.window(maximized=True)):
            self.land_on_window()
            change()
            seen = self.run_for(5)
            self.assertIn("shock", seen)
            self.assertEqual(self.volt.feet.y(), self.area.bottom() + 1)

    def test_throws_always_end_on_the_ground(self):
        for vx, vy in ((2600, -1500), (-2600, 900), (0, 2200), (900, -2200)):
            self.volt.feet = QPointF(400, 400)
            self.volt.tumble(QPointF(vx, vy))
            self.run_for(9)
            self.assertIn(self.volt.state, ("stand", "walk"))
            self.assertEqual(self.volt.feet.y(), self.area.bottom() + 1)
            self.assertLess(abs(self.volt.rig.value["spin"]), 8)

    def test_charger(self):
        self.run_for(2)
        self.battery.update(plugged=True, status="Charging")
        self.run_for(4)
        self.assertGreater(self.volt.rig.value["glow"], 0.9)
        self.assertGreater(self.volt.rig.value["plug"], 0.9)
        self.battery.update(plugged=False, status="Discharging")
        self.run_for(3)
        self.assertLess(self.volt.rig.value["glow"], 0.1)

    def test_stroking_is_petting_but_passing_by_is_not(self):
        self.run_for(2)
        for i in range(12):
            self.volt.feel(QPointF(80 + i * 12, 130))
            self.run_for(0.02)
        self.assertLess(self.volt.petted_until, self.volt.clock)
        for i in range(30):
            self.volt.feel(QPointF(145 + (20 if i % 2 else -20), 130))
            self.run_for(0.03)
        self.assertGreater(self.volt.petted_until, self.volt.clock)
        self.assertTrue(any(p["kind"] == "heart" for p in self.volt.rig.particles))

    def test_sleeps_when_away_and_wakes(self):
        self.volt.next_walk = 1e9
        self.volt.desktop.idle = 999
        self.run_for(4)
        self.assertEqual(self.volt.state, "sleep")
        self.volt.desktop.idle = 0
        self.run_for(1)
        self.assertEqual(self.volt.state, "stand")

    def test_hides_in_fullscreen(self):
        self.window(fullscreen=True)
        self.run_for(1)
        self.assertFalse(self.volt.isVisible())
        self.window()
        self.run_for(1)
        self.assertTrue(self.volt.isVisible())

    def test_stays_put_when_asked(self):
        self.volt.set_stay(True)
        spot = QPointF(self.volt.feet)
        self.window()
        self.run_for(20)
        self.assertEqual(self.volt.feet, spot)


if __name__ == "__main__":
    unittest.main()
