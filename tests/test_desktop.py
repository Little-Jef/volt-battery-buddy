"""Where Volt goes: windows, monitors, naps and chasing the mouse."""
import math
import os
import unittest
from unittest import mock

from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtGui import QCursor, QImage, QPainter
from PyQt6.QtTest import QTest
from support import VoltCase  # first, as it finds Volt's code

from volt_buddy import buddy
from volt_buddy.behavior import places, posing
from volt_buddy.character.rig import SPRINGS, Rig
from volt_buddy.computer import desktop


class DPMSTest(unittest.TestCase):
    def test_screen_off_reports_dpms_failures(self):
        for extension, capable, enabled, forced, expected in (
                (False, True, True, True, False),
                (True, False, True, True, False),
                (True, True, False, True, False),
                (True, True, True, False, False),
                (True, True, True, True, True)):
            with self.subTest(extension=extension, capable=capable,
                              enabled=enabled, forced=forced):
                screen = object.__new__(desktop.Desktop)
                screen.has_power = extension
                screen.display = None
                screen._power_capable = mock.Mock(return_value=capable)
                screen._power_on = mock.Mock(return_value=enabled)
                screen._power_level = mock.Mock(return_value=forced)
                screen._sync = mock.Mock()
                self.assertEqual(screen.turn_screen_off(), expected)


class DesktopTest(VoltCase):
    def test_wayland_goes_through_xwayland(self):
        for before, display, after in (("", ":0", "xcb"), ("wayland;xcb", ":0", "xcb"),
                                       ("offscreen", ":0", "offscreen"), ("", "", "")):
            with mock.patch.dict(os.environ, QT_QPA_PLATFORM=before, DISPLAY=display):
                buddy.use_x11()
                self.assertEqual(os.environ["QT_QPA_PLATFORM"], after)

    def test_comes_back_on_top_when_a_window_covers_him(self):
        self.run_for(3)
        self.assertEqual(self.volt.desktop.lifts, 0)
        self.volt.desktop.buried = True
        self.run_for(1)
        self.assertEqual(self.volt.desktop.lifts, 1)
        self.run_for(9)  # a desktop that won't allow it isn't asked all the time
        self.assertLessEqual(self.volt.desktop.lifts, 3)

    def test_effects_on_a_still_volt_dont_redraw_him(self):
        rig = Rig()
        rig.clock = 4 * math.pi / 2.2  # between breaths, when both ways of drawing should match
        rig.value.update(plug=1.0, glow=1.0)
        rig.page = rig.next_page = ("60%", "Charging", 60, "")

        def picture():
            image = QImage(290, 290, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(Qt.GlobalColor.white)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.translate(145, 240)
            rig.paint(painter)
            painter.end()
            return image

        for outfit, surge, hacking in ((None, 1.0, False), ("santa", 0.5, False),
                                       ("hacker", 0.0, True), ("hacker", 1.0, True)):
            with self.subTest(outfit=outfit, surge=surge, hacking=hacking):
                rig.wear(outfit)
                rig.surge, rig.hacking = surge, hacking
                self.assertTrue(rig.busy())  # still smooth
                picture()
                with mock.patch.object(rig, "paint_volt", side_effect=AssertionError("redrawn")):
                    saved = picture()
                with mock.patch.object(rig, "body_moving", return_value=True):
                    fresh = picture()
                a, b = (i.constBits().asstring(i.sizeInBytes()) for i in (saved, fresh))
                different = sum(abs(x - y) > 48 for x, y in zip(a, b))
                self.assertLess(different, 60)
                rig.surge, rig.hacking = 0.0, False
                with mock.patch.object(rig, "body_moving", return_value=True):
                    self.assertNotEqual(picture(), fresh)  # the effect does show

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

    def test_follows_a_maximized_window_to_another_monitor_and_back(self):
        self.volt.next_walk = 1e9
        for second in ((1920, 0, 1920, 1080), (1920, 200, 1280, 720)):
            left, right = self.monitors((0, 0, 1920, 1080), second)
            for monitor in (right, left):
                self.window(x=monitor.left(), y=monitor.top(), width=monitor.width(), maximized=True)
                self.run_for(6)
                self.assertEqual(self.volt.state, "stand")
                self.assertTrue(monitor.left() < self.volt.feet.x() < monitor.right())
                self.assertEqual(self.volt.feet.y(), monitor.bottom() + 1)

    def test_lands_on_a_window_on_another_monitor(self):
        self.two_monitors()
        self.window(x=2400, y=400)
        self.run_for(6)
        self.assertEqual((self.volt.perch.window, self.volt.feet.y()), (7, 400))
        self.assertTrue(2400 < self.volt.feet.x() < 2900)

    def test_rides_a_window_from_one_monitor_to_the_other(self):
        self.two_monitors()
        self.window(x=1300, y=400)
        self.run_for(6)
        steps = []

        def drag(t):
            steps.append(self.volt.feet.x())
            self.window(x=int(1300 + 400 * t), y=400)
        self.assertEqual(self.run_for(3, each=drag), ["stand"])
        self.assertGreater(self.volt.feet.x(), 1920)
        self.assertLess(max(abs(b - a) for a, b in zip(steps, steps[1:])), 12)  # no jumps

    def test_a_throw_crosses_to_the_other_monitor(self):
        _left, right = self.two_monitors()
        self.volt.feet = QPointF(1700, 900)
        self.volt.tumble(QPointF(2600, -600))
        self.run_for(9)
        self.assertGreater(self.volt.feet.x(), right.left())
        self.assertEqual(self.volt.feet.y(), right.bottom() + 1)

    def test_chases_the_mouse_onto_the_other_monitor(self):
        self.two_monitors()
        self.run_for(1)
        with mock.patch.object(posing.QCursor, "pos", lambda: QPoint(2900, 500)):
            self.run_for(0.1)
            self.volt.start_chase(30)
            self.run_for(5)
        self.assertLess(abs(self.volt.feet.x() - 2900), 200)

    def test_stays_on_the_other_monitor_until_it_is_unplugged(self):
        self.two_monitors()
        self.volt.feet = QPointF(2500, 700)
        self.volt.set_stay(True)
        self.volt.settle()
        self.run_for(3)
        self.assertEqual(self.volt.feet, QPointF(2500, 700))
        only, = self.monitors((0, 0, 1920, 1080))
        self.run_for(1)
        self.assertLess(self.volt.feet.x(), only.right())

    def test_comes_back_when_the_other_monitor_is_unplugged(self):
        self.two_monitors()
        self.window(x=1920, y=0, width=1920, maximized=True)
        self.run_for(6)
        self.volt.desktop.front = None
        only, = self.monitors((0, 0, 1920, 1080))
        self.run_for(6)
        self.assertLess(self.volt.feet.x(), only.right())

    def test_panel_opens_on_his_monitor(self):
        _left, right = self.two_monitors()
        self.window(x=1920, y=0, width=1920, maximized=True)
        self.run_for(6)
        self.volt.toggle_dashboard()
        QTest.qWait(600)
        self.assertTrue(right.contains(self.volt.dashboard.geometry().center()))

    def test_monitors_above_each_other(self):
        self.volt.next_walk = 1e9
        for monitor in self.monitors((0, 0, 1920, 1080), (0, 1080, 1920, 1080)):
            self.window(x=0, y=monitor.top(), width=1920, maximized=True)
            self.run_for(6)
            self.assertEqual(self.volt.feet.y(), monitor.bottom() + 1)

    def test_stays_put_when_asked(self):
        self.volt.set_stay(True)
        spot = QPointF(self.volt.feet)
        self.window()
        self.run_for(20)
        self.assertEqual(self.volt.feet, spot)

    def test_chase_keeps_its_distance_and_goes_home(self):
        self.run_for(3)
        mouse = [400.0, 300.0]
        self.replace(posing, "QCursor",
                     type("Mouse", (), {"pos": staticmethod(lambda: QPoint(*map(int, mouse)))}))
        self.addCleanup(setattr, buddy, "QCursor", QCursor)
        self.volt.start_chase()
        near = []

        def wander(t):
            mouse[0] = 400 + 90 * math.sin(t)
            if t > 1.5:
                near.append(abs(self.volt.feet.x() - mouse[0]))
        self.run_for(7, each=wander)
        self.assertGreater(min(near), 62)  # half his width, so he never covers the pointer
        self.assertIn("Got you!", self.signs_during(3))
        self.run_for(6)
        self.assertEqual(self.volt.feet.y(), self.area.bottom() + 1)

    def test_only_bored_when_allowed(self):
        self.run_for(1)
        self.volt.last_attention = -601
        self.volt.cursor_moved = self.volt.clock
        self.assertTrue(self.volt.bored())
        for name in ("quiet", "stay"):
            self.volt.settings[name] = True
            self.assertFalse(self.volt.bored())
            self.volt.settings[name] = False
        self.volt.night = True
        self.assertFalse(self.volt.bored())

    def test_every_size_fits_on_windows_and_floor(self):
        for size, k in places.SCALES.items():
            self.volt.desktop.front = None
            self.volt.dashboard.set_option("size", size)
            self.run_for(5)
            self.assertEqual(self.volt.feet.y(), self.area.bottom() + 1)
            self.assertEqual(self.volt.width(), math.ceil(290 * k))
            self.window()
            self.run_for(6)
            self.assertEqual(self.volt.feet.y(), 350)
            self.volt.settings["bedtime"] = 14
            self.volt.next_walk = 1e9
            self.volt.desktop.idle = 70
            self.run_for(10)
            self.assertEqual((self.volt.state, self.volt.feet.y()),
                             ("hang", self.area.top() + 120 * k))
            self.volt.desktop.idle = 0
            self.volt.settings["bedtime"] = 23
            self.run_for(4)

    def test_calm_moves_less_than_playful(self):
        moves = {}
        for energy in ("calm", "playful"):
            self.volt.dashboard.set_option("energy", energy)
            self.run_for(20)
            last, count = self.volt.act, 0
            for _ in range(6000):
                self.volt.step(0.05)
                count += self.volt.act != last and self.volt.act is not None
                last = self.volt.act
            moves[energy] = count
        self.assertLess(moves["calm"] * 2, moves["playful"])
        self.assertEqual(buddy.ENERGY["calm"][2], math.inf)

    def test_nap_lasts_until_clicked(self):
        self.run_for(3)
        self.volt.nap()
        self.run_for(5)
        self.assertEqual(self.volt.state, "sleep")
        self.volt.clicked()
        self.run_for(1)
        self.assertEqual(self.volt.state, "stand")
        self.assertFalse(self.volt.dashboard.opened)

    def test_does_nothing_while_the_screen_is_off_or_locked(self):
        self.run_for(1)
        for freeze in (lambda on: setattr(self.volt.desktop, "screen_off", lambda: on),
                       self.volt.set_locked):
            freeze(True)
            before = self.volt.clock
            self.volt.tick()
            self.assertEqual((self.volt.clock, self.volt.timer.interval()), (before, 1500))
            freeze(False)
            self.volt.tick()
            self.assertGreater(self.volt.clock, before)

    def test_hangs_from_the_ceiling_at_night_and_wakes(self):
        self.hour = 23
        self.assertIn("Bedtime", self.signs_during(6))
        self.volt.next_walk = 1e9
        self.volt.desktop.idle = 70
        self.run_for(8)
        self.assertEqual(self.volt.state, "hang")
        self.assertAlmostEqual(self.volt.rig.value["spin"], 180, delta=3)
        self.assertEqual(self.volt.feet.y(), self.area.top() + 120)
        self.volt.desktop.idle = 0
        self.run_for(5)
        self.assertEqual(self.volt.feet.y(), self.area.bottom() + 1)
        self.assertLess(abs(self.volt.rig.value["spin"]), 5)


if __name__ == "__main__":
    unittest.main()
