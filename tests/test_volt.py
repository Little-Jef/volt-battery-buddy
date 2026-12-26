"""Checks Volt's behavior on a pretend desktop, much faster than real time.

Run from the project folder:  python3 -m unittest discover tests
"""
import math
import os
import random
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt6.QtCore import QObject, QPoint, QPointF, QRect, Qt, pyqtSignal  # noqa: E402
from PyQt6.QtGui import QCursor, QImage, QPainter  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import battery  # noqa: E402
import battery_limit  # noqa: E402
import buddy  # noqa: E402
import desktop  # noqa: E402
import night  # noqa: E402
import panel  # noqa: E402
import system  # noqa: E402
from desktop import Window  # noqa: E402
from mind import Mind  # noqa: E402
from rig import MOODS, SPRINGS, Rig  # noqa: E402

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


class VoltTest(unittest.TestCase):
    def setUp(self):
        random.seed(1)
        os.environ.pop("WAYLAND_DISPLAY", None)
        folder = Path(tempfile.mkdtemp())
        battery.DATA, battery.SETTINGS = folder, folder / "settings.json"
        battery.HEALTH_LOG = folder / "health.csv"
        panel.AUTOSTART = folder / "autostart.desktop"
        self.battery = dict(BATTERY)
        battery.read = lambda: dict(self.battery)
        buddy.Desktop, buddy.Senses = PretendDesktop, PretendSenses
        self.offer_limits("100", "80", "70", "auto")  # whatever this computer is
        buddy.Buddy.hour = staticmethod(lambda: self.hour)
        self.hour = 14
        buddy.Buddy.today = staticmethod(lambda: self.date)
        self.date = date(2026, 6, 10)
        self.skipped = 0
        buddy.Buddy.seconds = lambda volt: volt.clock + self.skipped
        self.volt = buddy.Buddy()
        self.volt.timer.stop()
        self.volt.show()
        self.area = self.volt.area()
        self.canvas = QImage(290, 290, QImage.Format.Format_ARGB32_Premultiplied)

    def offer_limits(self, *limits):
        patch = mock.patch.object(battery_limit, "options", lambda: limits)
        patch.start()
        self.addCleanup(patch.stop)

    def test_installed_package_uses_its_console_launcher(self):
        folder = Path(tempfile.mkdtemp())
        with mock.patch.object(panel, "HERE", folder), \
                mock.patch.object(panel.sysconfig, "get_path", return_value=str(folder / "bin")), \
                mock.patch.object(sys, "argv", [str(folder / "bin/volt-battery-buddy")]):
            launcher = folder / "bin/volt-battery-buddy"
            launcher.parent.mkdir()
            launcher.touch()
            self.assertEqual(panel.launcher(), launcher)

    def test_the_admin_helper_never_runs_a_virtual_environments_python(self):
        with mock.patch.object(sys, "executable", "/home/someone/venv/bin/python3"):
            self.assertNotIn("venv", panel.system_python())

    def test_wayland_goes_through_xwayland(self):
        for before, display, after in (("", ":0", "xcb"), ("wayland;xcb", ":0", "xcb"),
                                       ("offscreen", ":0", "offscreen"), ("", "", "")):
            with mock.patch.dict(os.environ, QT_QPA_PLATFORM=before, DISPLAY=display):
                buddy.use_x11()
                self.assertEqual(os.environ["QT_QPA_PLATFORM"], after)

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

    def test_the_night_checklist_only_lists_heavy_programs_and_spares_terminals(self):
        card = self.bedside()
        self.assertEqual({name: tick.isChecked() for name, (tick, _) in card.ticks.items()},
                         {"Firefox": True, "Terminal": False})
        self.assertIn("10% processor, 0.8 GB", card.ticks["Firefox"][0].text())
        self.assertEqual(self.volt.desktop.asked, [])
        card.close()
        self.run_for(10)
        self.assertEqual(self.volt.desktop.asked, [])
        self.assertFalse(self.volt.desktop.dark)

    def test_comes_back_on_top_when_a_window_covers_him(self):
        self.run_for(3)
        self.assertEqual(self.volt.desktop.lifts, 0)
        self.volt.desktop.buried = True
        self.run_for(1)
        self.assertEqual(self.volt.desktop.lifts, 1)
        self.run_for(9)  # a desktop that won't allow it isn't asked all the time
        self.assertLessEqual(self.volt.desktop.lifts, 3)

    def test_the_night_checklist_is_in_the_center_of_the_screen(self):
        card = self.bedside()
        screen = QApplication.primaryScreen().geometry().center()
        off = card.geometry().center() - screen
        self.assertLessEqual(max(abs(off.x()), abs(off.y())), 1)

    def test_getting_ready_for_the_night(self):
        card = self.bedside()
        card.lower.setChecked(False)
        card.go.click()
        self.assertEqual(self.volt.desktop.asked, [1])
        self.run_for(3)
        self.assertFalse(self.volt.desktop.dark)
        self.run_for(5)
        self.assertTrue(self.volt.desktop.dark)
        self.assertEqual(self.volt.settings["night_close"], {"Firefox": True, "Terminal": False})

    def test_the_screen_stays_on_while_a_program_wants_to_save(self):
        self.volt.desktop.stubborn = {1}
        card = self.bedside()
        card.lower.setChecked(False)
        card.go.click()
        self.run_for(8)
        self.assertEqual(self.volt.note[0], "Firefox")
        self.run_for(20)
        self.assertFalse(self.volt.desktop.dark)
        self.volt.desktop.open = []  # you saved it
        self.run_for(7)
        self.assertTrue(self.volt.desktop.dark)

    def test_he_gives_up_on_a_program_that_never_closes(self):
        self.volt.desktop.stubborn = {1}
        card = self.bedside()
        card.lower.setChecked(False)
        card.go.click()
        self.run_for(140, fps=20)
        self.assertIsNone(self.volt.closing)
        self.assertFalse(self.volt.desktop.dark)
        self.assertEqual(self.volt.desktop.asked, [1])

    def test_nothing_closes_if_the_night_limit_fails(self):
        card = self.bedside()
        self.volt.panel.run_helper = lambda command: self.assertEqual(command, "70")
        card.go.click()
        self.volt.panel.helper_ended.emit(False)
        self.run_for(10)
        self.assertEqual(self.volt.desktop.asked, [])
        self.assertTrue(card.go.isEnabled())
        card.go.click()
        self.volt.panel.helper_ended.emit(True)
        self.assertEqual(self.volt.desktop.asked, [1])

    def test_the_night_can_end_in_sleep(self):
        card = self.bedside()
        card.lower.setChecked(False)
        card.pick("sleep")
        with mock.patch.object(night, "sleep_now") as sleep:
            card.go.click()
            self.run_for(8)
        sleep.assert_called_once()
        self.assertFalse(self.volt.desktop.dark)

    def test_sandboxed_programs_start_unticked(self):
        nothing = (0, 0), {}
        self.assertEqual(night.heavy_programs([(5, 2, "Spotify")], nothing, nothing),
                         [("Spotify", {5}, "couldn't measure", True)])

    def test_he_explains_wayland_once_after_saying_hello(self):
        with mock.patch.dict(os.environ, WAYLAND_DISPLAY="wayland-0"):
            self.run_for(5)
            self.assertFalse(self.volt.note)
            self.run_for(4)
            self.assertEqual(self.volt.note, buddy.WAYLAND_NOTE)
            self.run_for(20)
            self.assertFalse(self.volt.note)
            again = buddy.Buddy()  # the next time he starts
            again.timer.stop()
            for _ in range(600):
                again.step(1 / 60)
            self.assertFalse(again.note or again.notes)

    def test_he_doesnt_mention_wayland_on_x11(self):
        self.run_for(12)
        self.assertFalse(self.volt.note or self.volt.notes)
        self.assertNotIn("told_wayland", self.volt.settings)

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
        self.volt.senses.power_changed.emit()
        self.run_for(4)
        self.assertGreater(self.volt.rig.value["glow"], 0.9)
        self.assertGreater(self.volt.rig.value["plug"], 0.9)
        self.battery.update(plugged=False, status="Discharging")
        self.volt.senses.power_changed.emit()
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
        with mock.patch.object(buddy.QCursor, "pos", lambda: QPoint(2900, 500)):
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
        self.volt.toggle_panel()
        QTest.qWait(600)
        self.assertTrue(right.contains(self.volt.panel.geometry().center()))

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

    def signs_during(self, seconds, each=None):
        seen = set()

        def look(t):
            seen.add(self.volt.sign_text()[0])
            seen.add(self.volt.act)
            if each:
                each(t)
        self.run_for(seconds, each=look)
        return seen

    def test_wifi_drop_and_return(self):
        self.run_for(3)
        self.volt.senses.online_changed.emit(False)
        seen = self.signs_during(8)
        self.assertTrue({"No signal", "search"} <= seen)
        self.volt.senses.online_changed.emit(True)
        self.assertIn("Online!", self.signs_during(5))
        self.assertFalse(self.volt.offline)

    def test_brief_wifi_blip_is_ignored(self):
        self.run_for(3)
        self.volt.senses.online_changed.emit(False)
        self.run_for(1)
        self.volt.senses.online_changed.emit(True)
        self.assertFalse({"No signal", "Online!"} & self.signs_during(8))

    def test_dresses_for_holidays(self):
        for day, outfit in ((date(2026, 12, 25), "santa"), (date(2026, 12, 27), None),
                            (date(2026, 12, 31), "party"), (date(2027, 1, 1), "party"),
                            (date(2026, 10, 31), "witch"), (date(2026, 6, 1), None)):
            self.date = day
            self.run_for(3)
            self.assertEqual(self.volt.rig.outfit, outfit, day)
        self.volt.panel.set_option("outfit", "hacker")
        self.date = date(2026, 12, 25)
        self.run_for(3)
        self.assertEqual(self.volt.rig.outfit, "hacker")  # your choice beats the calendar
        self.volt.panel.set_option("outfit", "none")
        self.assertIsNone(self.volt.rig.outfit)

    def test_hacker_types_on_his_sign(self):
        self.run_for(3)
        self.volt.show_menu()
        self.pick("Change outfit")
        self.assertEqual(self.volt.settings["outfit"], "santa")
        self.run_for(3)
        self.volt.next_outfit()
        self.assertTrue(self.volt.panel.choices["outfit"].buttons["hacker"].isChecked())
        self.run_for(4)
        self.assertIn("hack", self.volt.ideas())
        self.volt.hack = ("whoami", "volt")
        self.volt.do("hack", buddy.FIDGETS["hack"])
        seen = []
        self.run_for(5, each=lambda _t: seen.append(self.volt.rig.page))
        self.assertIn(("who", "", 60, "code"), seen)
        self.assertIn(("whoami", "volt", 60, "code"), seen)
        self.run_for(2)
        self.assertFalse(self.volt.rig.hacking)
        self.assertNotEqual(self.volt.rig.page[3], "code")

    def test_mood_follows_how_you_treat_him(self):
        self.run_for(3)
        self.assertEqual(self.volt.feeling, "content")
        for _ in range(4):
            self.volt.feel_event("pet")
        self.assertEqual(self.volt.feeling, "cheerful")
        self.assertEqual([self.volt.feel_event("throw") for _ in range(8)],
                         ["throw"] * 3 + ["rough"] * 5)
        self.assertEqual(self.volt.feeling, "grumpy")
        self.assertIn("huff", self.volt.ideas())
        while self.volt.feeling == "grumpy":
            self.volt.feel_event("pet")
        self.assertEqual(self.volt.message[0], "Okay, friends!")

    def test_feelings_fade_but_friendship_lasts(self):
        folder = Path(tempfile.mkdtemp())
        m = Mind(folder / "mind.json")
        m.pass_time(1000)
        for i in range(12):
            m.feel("rough", 1000 + i)
        for i in range(60):
            m.feel("pet", 1100 + i)
        bond, joy = m.memory["bond"], m.memory["joy"]
        m.save()
        again = Mind(folder / "mind.json")
        self.assertEqual(again.memory, m.memory)
        again.pass_time(1000 + 24 * 3600)
        self.assertEqual(again.memory["bond"], bond)
        self.assertLess(again.memory["joy"], joy)
        self.assertEqual(again.friendship(), "Good friends")
        (folder / "mind.json").write_text('{"joy": "broken", "bond": 0.4}')
        damaged = Mind(folder / "mind.json").memory
        self.assertEqual((damaged["joy"], damaged["bond"]), (0.6, 0.4))
        (folder / "mind.json").write_text("not json")
        self.assertEqual(Mind(folder / "mind.json").memory["pets"], 0)

    def test_gets_sleepy_towards_bedtime(self):
        m = self.volt.mind
        self.assertEqual([m.mood(h, 23) for h in (9, 15, 22)], ["content", "content", "sleepy"])
        self.assertEqual(m.mood(20, 21), "sleepy")
        self.assertNotEqual(m.mood(20, None), "sleepy")

    def test_greets_once_a_day(self):
        self.run_for(8)
        self.assertEqual(self.volt.mind.memory["days"], 1)
        self.date, self.hour = date(2026, 6, 11), 9
        self.run_for(1)
        self.assertEqual(self.volt.message[0], "Good morning!")
        self.run_for(20)
        self.assertEqual(self.volt.mind.memory["days"], 2)
        self.date = date(2026, 12, 25)
        self.run_for(4)  # he puts his hat on first
        self.assertEqual(self.volt.message[0], "Merry Christmas!")
        self.assertIn("day 199", self.volt.panel.about()[0])

    def test_shows_a_message_then_goes_back_to_the_battery(self):
        self.run_for(8)
        self.assertEqual(self.volt.told("say", "  Build\n\x1b done! "), (True, ""))
        self.run_for(1)
        self.assertEqual(self.volt.rig.page[:2], ("Build done!", ""))
        self.run_for(9)
        self.assertEqual(self.volt.sign_text()[0], "60%")
        self.assertFalse(self.volt.told("say", " \n ")[0])

    def test_messages_wait_their_turn_and_long_ones_come_in_parts(self):
        self.run_for(1)
        words = " ".join(f"word{i}" for i in range(24))
        self.volt.told("say", words)
        self.volt.told("say", "second")
        seen = []

        def look(_t):
            text, _small, icon = self.volt.sign_text()
            if icon == "note" and text not in seen:
                seen.append(text)
        self.run_for(30, each=look)
        self.assertEqual(" ".join(seen), words + " second")
        self.volt.told("say", "x" * 5000)
        self.assertLessEqual(sum(map(len, self.volt.notes[0])), 240)

    def test_holds_a_message_until_you_are_back(self):
        self.volt.next_walk = 1e9
        for hour in (14, 2):  # napping, then hanging upside down
            self.hour = hour
            self.volt.desktop.idle = 999
            self.run_for(8)
            self.volt.told("say", "Done!")
            self.run_for(60)
            self.assertEqual(self.volt.sign_text()[0], "Done!")
            self.volt.desktop.idle = 0
            self.run_for(5)
            self.assertEqual(self.volt.sign_text()[0], "Done!")
            self.run_for(6)
            self.assertNotEqual(self.volt.sign_text()[0], "Done!")

    def test_holds_a_message_until_fullscreen_ends(self):
        self.window(fullscreen=True)
        self.run_for(1)
        self.volt.told("say", "Done!")
        self.run_for(30)
        self.window()
        self.run_for(2)
        self.assertEqual(self.volt.sign_text()[0], "Done!")

    def test_hides_shows_a_message_from_the_corner_and_comes_out(self):
        self.run_for(1)
        self.assertTrue(self.volt.told("hide")[0])
        self.run_for(5)
        self.assertEqual(self.volt.state, "tucked")
        self.assertIn("volt show", self.volt.told("trick")[1])
        self.volt.told("say", "Psst")
        self.run_for(3)
        self.assertLess(self.volt.rig.value["away"], 0.2)
        self.assertEqual(self.volt.state, "tucked")
        self.run_for(9)
        self.assertGreater(self.volt.rig.value["away"], 0.8)
        self.volt.told("show")
        self.run_for(4)
        self.assertEqual(self.volt.state, "stand")

    def test_does_the_trick_he_is_told(self):
        for trick in buddy.TRICKS:
            self.run_for(8)
            self.volt.next_walk = 1e9
            if trick == "loop" and not self.volt.can_loop():
                self.assertFalse(self.volt.told("trick", trick)[0])
                continue
            self.assertTrue(self.volt.told("trick", trick)[0])
            self.assertEqual((self.volt.state, self.volt.trick), ("trick", trick))
        self.assertIn("whirl", self.volt.told("trick", "backflip")[1])

    def test_changes_outfit_when_told(self):
        self.run_for(8)
        self.assertTrue(self.volt.told("outfit", "santa")[0])
        self.assertEqual((self.volt.rig.outfit, self.volt.settings["outfit"]), ("santa", "santa"))
        self.assertIn("hacker", self.volt.told("outfit")[1])
        self.assertFalse(self.volt.told("outfit", "tuxedo")[0])
        self.assertFalse(self.volt.told("sing")[0])
        self.assertEqual(self.volt.told("status"), (True, "Volt: here, feeling content"))

    def test_dances_to_music_with_breaks(self):
        self.volt.next_walk = 1e9
        self.run_for(8)
        self.volt.senses.play(True)
        self.assertTrue(self.volt.rig.headphones)
        self.assertIn("Ooh, music!", self.signs_during(3))
        dancing = []
        self.run_for(120, each=lambda _t: dancing.append(self.volt.act == "dance"))
        self.assertTrue(0.2 < sum(dancing) / len(dancing) < 0.75)
        self.assertEqual(self.volt.state, "stand")
        while self.volt.act != "dance":
            self.run_for(0.1)
        self.volt.senses.play(False)
        self.run_for(1)
        self.volt.senses.play(True)  # the next song
        self.assertEqual((self.volt.rig.headphones, self.volt.queue), (True, {}))
        self.volt.senses.play(False)
        self.run_for(4)
        self.assertFalse(self.volt.rig.headphones)
        self.assertNotIn("dance", self.signs_during(60))

    def test_does_not_dance_when_he_should_not(self):
        self.volt.senses.play(True)
        self.volt.settings["quiet"] = True
        self.assertNotIn("dance", self.signs_during(60))
        self.assertTrue(self.volt.rig.headphones)
        self.volt.settings["quiet"] = False
        self.battery.update(percent=15)
        self.run_for(6)
        self.assertNotIn("dance", self.signs_during(60))
        self.battery.update(percent=60)
        self.volt.panel.dance.setChecked(False)
        self.assertFalse(self.volt.rig.headphones)
        self.assertNotIn("dance", self.signs_during(60))

    def test_focus_is_quiet_then_celebrates_and_nags(self):
        self.land_on_window()
        self.assertTrue(self.volt.told("focus")[0])
        self.volt.senses.play(True)
        self.run_for(6)
        self.assertEqual((self.volt.feet.y(), self.volt.perch.window), (self.area.bottom() + 1, None))
        self.assertEqual(self.volt.rig.page[:2], ("25 min", "Focus"))
        spot, self.volt.next_walk, self.volt.next_act = QPointF(self.volt.feet), 0, 0
        self.volt.desktop.popup = (300, 40)
        signs = self.signs_during(100)
        self.assertEqual((self.volt.state, self.volt.feet), ("stand", spot))
        self.assertFalse(signs & {"dance", "huff", "hop", "Ooh, music!"})
        self.assertIn("24 min left", self.volt.told("status")[1])
        self.skipped += 24 * 60
        signs = set()
        seen = self.run_for(6, each=lambda _t: signs.add(self.volt.sign_text()[0]))
        self.assertIn("trick", seen)
        self.assertIn("Time for a break!", signs)
        self.assertIn("Go stretch!", self.signs_during(100))
        self.assertEqual(self.volt.focus[0], "break")
        self.skipped += 5 * 60
        self.assertIn("Break's over. Ready?", self.signs_during(9))
        self.assertIsNone(self.volt.focus)

    def test_focus_can_be_stopped_and_refuses_nonsense(self):
        self.run_for(1)
        for text in ("0", "-5", "181", "soon", "1e3"):
            self.assertFalse(self.volt.told("focus", text)[0])
        self.assertFalse(self.volt.told("focus", "stop")[0])
        self.volt.show_menu()
        self.pick("Focus for 25 minutes")
        self.run_for(5)
        self.assertEqual((self.volt.state, self.volt.sign_text()[1]), ("stand", "Focus"))
        self.volt.show_menu()
        self.pick("Stop the timer")
        self.run_for(5)
        self.assertEqual((self.volt.focus, self.volt.sign_text()[0]), (None, "60%"))

    def test_focus_ending_while_you_are_away_or_locked(self):
        self.volt.next_walk = 1e9
        for hour in (14, 2):
            self.hour = hour
            self.volt.told("focus", "50")
            self.run_for(5)
            self.volt.desktop.idle = 999
            self.run_for(5)
            self.assertEqual(self.volt.state, "sleep")  # never the ceiling, so the time stays in view
            self.skipped += 50 * 60
            self.run_for(30)
            self.assertEqual(self.volt.sign_text()[0], "Time for a break!")
            self.assertEqual(round(self.volt.focus[2] - self.volt.focus[1]), 600)
            self.volt.desktop.idle = 0
            self.run_for(20)
            self.volt.told("focus", "stop")
            self.run_for(5)
        self.volt.told("focus", "10")
        self.run_for(5)
        self.skipped += 3600  # locked for an hour
        self.run_for(5)
        self.assertEqual((self.volt.focus, self.volt.sign_text()[0]), (None, "Focus time done!"))

    def test_focus_leaves_him_hidden_or_where_you_put_him(self):
        self.run_for(1)
        self.volt.told("hide")
        self.run_for(5)
        self.volt.told("focus", "10")
        self.run_for(5)
        self.assertEqual(self.volt.state, "tucked")
        self.skipped += 600
        self.run_for(3)
        self.assertEqual(self.volt.state, "tucked")
        self.assertLess(self.volt.rig.value["away"], 0.2)  # pops up to tell you
        self.volt.told("focus", "stop")
        self.volt.told("show")
        self.run_for(12)
        self.volt.feet = QPointF(400, 400)
        self.volt.set_stay(True)
        self.volt.settle()
        spot = QPointF(self.volt.feet)
        self.volt.told("focus")
        self.run_for(8)
        self.assertEqual(self.volt.feet, spot)

    def test_every_outfit_draws_in_every_mood(self):
        for outfit in (None, "santa", "hacker", "party", "witch"):
            self.volt.rig.wear(outfit)
            self.volt.rig.listen(not self.volt.rig.headphones)
            for mood in MOODS:
                self.volt.rig.mood(mood)
                self.volt.rig.hacking = mood == "focused"
                painter = QPainter(self.canvas)
                self.volt.rig.step(0.3)
                self.volt.rig.paint(painter)
                painter.end()

    def pick(self, name):
        menu = self.volt.menu
        menu.choose([item.name for item in menu.items].index(name))

    def test_stops_for_the_menu_and_carries_on(self):
        self.run_for(2)
        self.volt.feet.setX(600)
        self.volt.walk_to = 900
        self.volt.go("walk")
        self.volt.rig.stride = 0.0
        self.run_for(1)
        self.volt.show_menu()
        spot = QPointF(self.volt.feet)
        self.run_for(40)
        self.assertEqual((self.volt.state, self.volt.feet), ("wait", spot))
        self.assertAlmostEqual(abs(self.volt.rig.value["point"]), 1, delta=0.05)
        self.volt.menu.fold()
        self.assertEqual((self.volt.state, self.volt.menu), ("stand", None))

    def test_menu_opens_beside_him_on_the_side_with_room(self):
        self.run_for(2)
        for x, right in ((200, True), (self.area.right() - 62, False)):
            self.volt.feet.setX(x)
            self.volt.show_menu()
            menu = self.volt.menu
            card = menu.geometry().adjusted(18, 18, -18, -18)
            self.assertEqual(menu.right_side, right)
            self.assertTrue(self.area.contains(card))
            self.assertTrue(card.left() > x + 50 if right else card.right() < x - 50)
            menu.fold()

    def test_hovers_mid_flight_then_lands_and_does_the_trick(self):
        self.window()
        while self.volt.state != "fly" and self.volt.clock < 10:
            self.run_for(0.1)
        self.run_for(0.5)
        self.assertEqual(self.volt.state, "fly")
        self.volt.show_menu()
        spot = QPointF(self.volt.feet)
        self.run_for(3)
        self.assertEqual((self.volt.state, self.volt.feet), ("wait", spot))
        self.pick("Do a trick")
        self.assertEqual(self.volt.state, "fly")
        self.assertIn("trick", self.run_for(4))

    def test_appearance_switches_hide_cable_sign_and_percentage(self):
        self.volt.message_until = 0
        self.volt.panel.show_cable.setChecked(False)
        self.volt.panel.show_sign.setChecked(False)
        self.volt.panel.show_percent.setChecked(False)
        self.assertFalse(self.volt.rig.show_cable)
        self.assertFalse(self.volt.rig.show_sign)
        self.assertFalse(self.volt.rig.show_percent)
        self.assertNotIn("60%", self.volt.sign_text())
        self.assertFalse(self.volt.rig.show_sign)

        self.volt.panel.show_cable.setChecked(True)
        self.volt.panel.show_sign.setChecked(True)
        self.volt.panel.show_percent.setChecked(True)
        self.assertTrue(self.volt.rig.show_cable)
        self.assertTrue(self.volt.rig.show_sign)
        self.assertTrue(self.volt.rig.show_percent)
        self.assertIn("60%", self.volt.sign_text())

    def test_switches_leave_the_menu_open(self):
        self.run_for(2)
        self.volt.show_menu()
        self.pick("Quiet mode")
        self.pick("Stay here")
        self.assertIsNotNone(self.volt.menu)
        self.assertTrue(self.volt.settings["quiet"] and self.volt.settings["stay"])
        self.pick("Stay here")
        self.run_for(1)
        self.assertEqual(self.volt.state, "wait")
        self.volt.menu.fold()
        self.assertFalse(self.volt.settings["stay"])

    def test_menu_closing_by_itself_never_leaves_him_stuck(self):
        self.run_for(2)
        self.volt.show_menu()
        self.volt.menu.hide()
        self.assertEqual((self.volt.state, self.volt.menu), ("stand", None))
        self.land_on_window()
        self.volt.show_menu()
        self.volt.desktop.front = None
        self.run_for(5)
        self.assertIsNone(self.volt.menu)
        self.assertEqual(self.volt.feet.y(), self.area.bottom() + 1)

    def test_minimizes_to_the_corner_and_comes_back(self):
        self.window()
        self.run_for(5)
        self.volt.show_menu()
        self.pick("Minimize to corner")
        self.run_for(5)
        edge = self.area.bottom() + 1
        self.assertEqual(self.volt.state, "tucked")
        self.assertAlmostEqual(self.volt.feet.y(), edge + buddy.DIP, places=3)
        self.assertGreater(self.volt.rig.value["away"], 0.95)
        self.assertTrue(battery.load_settings()["minimized"])
        self.volt.senses.drive_added.emit("Stick")
        self.volt.desktop.idle = 900
        self.run_for(40)
        self.assertEqual(self.volt.state, "tucked")
        self.assertGreaterEqual(self.volt.pace(), 40)
        again = buddy.Buddy()  # still hiding after a restart
        again.timer.stop()
        self.assertEqual((again.state, again.feet.y()), ("tucked", edge + buddy.DIP))
        frames = 0
        while again.clock < 60:
            again.step(again.pace() / 1000)
            frames += 1
        self.assertLess(frames / 60, 8)  # hiding should cost next to nothing
        self.volt.desktop.idle = 0
        self.volt.desktop.front = None
        self.volt.clicked()
        self.run_for(4)
        self.assertEqual((self.volt.state, self.volt.feet.y()), ("stand", edge))
        self.assertFalse(battery.load_settings()["minimized"])
        self.assertLess(self.volt.rig.value["away"], 0.05)

    def test_minimized_keeps_his_favourite_spot(self):
        self.volt.feet = QPointF(500, 400)
        self.volt.panel.stay.setChecked(True)
        self.volt.minimize()
        self.run_for(5)
        self.assertEqual(self.volt.state, "tucked")
        self.volt.panel.set_option("size", "small")
        self.run_for(1)
        self.assertEqual(self.volt.state, "tucked")
        self.volt.come_out()
        self.run_for(5)
        self.assertEqual(self.volt.feet, QPointF(500, 400))

    def test_notices_a_mouse_or_keyboard(self):
        self.run_for(2)
        self.volt.senses.gadget_added.emit("Mouse + keys")
        seen = []
        self.run_for(6, each=lambda _t: seen.append((self.volt.act, self.volt.message)))
        self.assertTrue(any(act == "inspect" and message == ("New USB!", "Mouse + keys", "usb")
                            for act, message in seen))
        self.volt.senses.gadget_removed.emit("Mouse + keys")
        self.assertEqual(self.volt.message, ("Bye bye!", "Mouse + keys", "usb"))

    def test_tells_gadgets_from_drives(self):
        import senses
        def device(*parts, device_class="00", removable="removable"):
            folder = Path(tempfile.mkdtemp())
            (folder / "bDeviceClass").write_text(device_class)
            (folder / "removable").write_text(removable)
            for i, (kind, protocol) in enumerate(parts):
                part = folder / f"3-4:1.{i}"
                part.mkdir()
                (part / "bInterfaceClass").write_text(kind + "\n")
                (part / "bInterfaceProtocol").write_text(protocol + "\n")
            return senses.describe_gadget(folder)
        self.assertEqual(device(("03", "01"), ("03", "02")), "Mouse + keys")
        self.assertEqual(device(("03", "02")), "Mouse")
        self.assertEqual(device(("01", "00"), ("03", "00")), "Headset")
        self.assertEqual(device(("ff", "00")), "Some gadget")
        self.assertIsNone(device(("08", "50")))
        self.assertIsNone(device(("09", "00"), device_class="09"))
        self.assertIsNone(device(("0e", "00"), removable="fixed"))  # the built-in webcam
        self.assertIsNone(device())

    def test_flies_over_to_a_usb_stick(self):
        self.run_for(3)
        start = self.volt.feet.x()
        self.volt.senses.drive_added.emit("SanDisk Ultra")
        self.volt.senses.drive_named.emit("PHOTOS")
        seen = self.signs_during(9)
        self.assertTrue({"spot", "inspect", "PHOTOS"} <= seen)
        self.assertGreater(abs(self.volt.feet.x() - start), 100)
        self.assertFalse(self.volt.stick.isVisible())

    def test_removing_the_stick_mid_look(self):
        self.run_for(3)
        self.volt.senses.drive_added.emit("SanDisk")
        self.run_for(2)
        self.volt.senses.drive_removed.emit()
        self.assertIn("Bye bye!", self.signs_during(1))
        self.run_for(8)
        self.assertIn(self.volt.state, ("stand", "walk"))

    def test_heat(self):
        self.run_for(2)
        self.volt.senses.warmth = 96
        self.run_for(4)
        self.assertFalse(self.volt.hot)  # a short spike is normal
        self.assertIn("fan", self.signs_during(40))
        self.volt.senses.warmth = 50
        self.run_for(40)
        self.assertFalse(self.volt.hot)

    def test_notification_gets_a_look_but_only_a_twitch_when_asleep(self):
        self.run_for(3)
        self.volt.desktop.popup = (700, 60)
        self.assertIn("ping", self.signs_during(3))
        self.volt.next_walk = 1e9
        self.volt.desktop.idle = 999
        self.run_for(12)
        self.assertEqual(self.volt.state, "sleep")
        self.volt.desktop.popup = (700, 60)
        self.run_for(2)
        self.assertEqual(self.volt.state, "sleep")

    def test_belly_pat_when_the_limit_is_reached(self):
        self.battery.update(plugged=True, status="Charging", percent=79)
        self.run_for(5)
        self.battery.update(status="Not charging", percent=80)
        self.assertTrue({"So full!", "belly"} <= self.signs_during(6))

    def test_every_trick_ends_where_it_began(self):
        self.window()
        self.run_for(6)
        self.volt.next_walk = 1e9
        for trick in ("flip", "whirl", "toss", "loop"):
            self.run_for(2)
            spot = QPointF(self.volt.feet)
            self.volt.do_trick(trick)
            self.assertIn("tada", self.signs_during(3))
            self.assertEqual(self.volt.feet, spot)
            self.assertLess(abs(self.volt.rig.value["spin"]), 5)
            self.assertEqual((self.volt.rig.whirl, self.volt.rig.toss), (0, 0))

    def test_feeding_him_a_bug(self):
        self.run_for(3)
        self.volt.release_bug()
        self.run_for(1)
        self.volt.bug.held = True
        self.volt.bug.spot = self.volt.feet - QPointF(0, 62)
        self.assertTrue({"Yum!", "munch"} <= self.signs_during(3))
        self.assertFalse(self.volt.bug.isVisible())
        self.assertEqual(battery.load_settings()["bugs_eaten"], 1)

    def test_catches_a_bug_you_ignore(self):
        self.run_for(3)
        self.volt.release_bug()
        seen = self.run_for(20)
        self.assertTrue({"hunt", "snack"} <= set(seen))
        self.assertFalse(self.volt.bug.isVisible())
        self.assertEqual(self.volt.feet.y(), self.area.bottom() + 1)

    def test_chase_keeps_its_distance_and_goes_home(self):
        self.run_for(3)
        mouse = [400.0, 300.0]
        buddy.QCursor = type("Mouse", (), {"pos": staticmethod(lambda: QPoint(*map(int, mouse)))})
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
        for size, k in buddy.SCALES.items():
            self.volt.desktop.front = None
            self.volt.panel.set_option("size", size)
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

    def test_bedtime_choices(self):
        for bedtime, hour, night in ((23, 22, False), (23, 23, True), (23, 5, True), (23, 6, False),
                                     (0, 23, False), (0, 0, True), (21, 21, True), (None, 2, False)):
            self.volt.settings["bedtime"], self.hour = bedtime, hour
            self.volt.check_time()
            self.assertEqual(self.volt.night, night, (bedtime, hour))

    def test_calm_moves_less_than_playful(self):
        moves = {}
        for energy in ("calm", "playful"):
            self.volt.panel.set_option("energy", energy)
            self.run_for(20)
            last, count = self.volt.act, 0
            for _ in range(6000):
                self.volt.step(0.05)
                count += self.volt.act != last and self.volt.act is not None
                last = self.volt.act
            moves[energy] = count
        self.assertLess(moves["calm"] * 2, moves["playful"])
        self.assertEqual(buddy.ENERGY["calm"][2], math.inf)

    def test_panel_opens_counts_up_and_only_works_while_open(self):
        self.run_for(2)
        p = self.volt.panel
        self.volt.toggle_panel()
        self.assertEqual(p.picture.toImage().pixelColor(0, 0).alpha(), 0)  # round corners
        QTest.qWait(1300)
        self.assertEqual(p.values["percent"].text(), "60%")
        self.assertEqual(p.values["hours"].text(), "3h 00m")
        self.assertFalse(p.gauge_timer.isActive())
        p.tabs.button(1).click()
        QTest.qWait(900)
        self.assertTrue(p.gauge_timer.isActive())
        self.assertIsNotNone(p.gauges["cpu"].value)
        p.pop_close()
        QTest.qWait(400)
        self.assertFalse(p.gauge_timer.isActive() or p.isVisible())

    def test_charging_sparks_come_in_waves(self):
        self.battery.update(plugged=True, status="Charging")
        self.run_for(20)
        surging = sparks = 0
        for _ in range(60 * 48):
            self.volt.next_act = self.volt.next_walk = self.volt.clock + 99
            self.volt.step(1 / 60)
            surging += self.volt.rig.surge > 0
            sparks += any(q["kind"] == "charge" for q in self.volt.rig.particles)
        self.assertAlmostEqual(surging / (60 * 48), 2.6 / 12, delta=0.03)
        self.assertTrue(0 < sparks < 60 * 48 * 0.35)

    def test_time_left_counts_to_the_limit(self):
        info = {"plugged": True, "percent": 60, "hours": 1.0}
        self.assertEqual(battery.time_left(info, "80"), ("to 80%", 0.5))
        self.assertEqual(battery.time_left(info, "100"), ("to full", 1.0))
        self.assertEqual(battery.time_left(info, "long_life"), ("to firmware limit", None))
        self.assertEqual(battery.time_left(info | {"percent": 80}, "80"), ("to 80%", None))
        self.assertEqual(battery.time_left(info | {"plugged": False}, "80"), ("left", 1.0))

    def test_warns_when_charging_passes_the_limit(self):
        self.volt.settings["limit"] = "80"
        self.battery.update(plugged=True, status="Charging", percent=81)
        self.run_for(12)
        self.assertNotIn("Past", self.volt.message[0])  # a percent over is just rounding
        self.battery.update(percent=82)
        self.run_for(6)
        self.assertEqual(self.volt.message[0], "Past 80%!")
        self.volt.panel.refresh(self.volt.info)
        self.assertIn("isn't working", self.volt.panel.note.text())
        self.volt.message_until = 0
        self.run_for(30)
        self.assertLess(self.volt.message_until, self.volt.clock)  # doesn't nag
        self.battery.update(status="Not charging")
        self.run_for(6)
        self.volt.panel.refresh(self.volt.info)
        self.assertNotIn("isn't working", self.volt.panel.note.text())
        info = {"plugged": True, "status": "Charging", "percent": 95}
        self.assertFalse(battery.past_limit(info, "100") or battery.past_limit(info, "auto"))

    def test_running_down_to_the_limit_while_plugged_in(self):
        info = {"plugged": True, "status": "Discharging", "percent": 88, "hours": None}
        self.assertEqual(battery.describe(info, "80"), "Easing to 80%")
        self.assertIn("down to your 80% limit", battery.story(info, "80"))
        self.assertEqual(battery.describe(info | {"percent": 80}, "80"), "Plugged in")
        self.assertEqual(battery.describe(info | {"plugged": False}, "80"), "On battery")
        self.assertFalse(battery.past_limit(info, "80"))
        self.volt.settings["limit"] = "80"
        self.battery.update(plugged=True, status="Charging", percent=80)
        self.run_for(10)
        self.battery.update(status="Discharging")
        self.run_for(8)
        self.assertEqual(self.volt.message[0], "So full!")

    def test_copes_with_missing_readings_and_no_limit(self):
        self.offer_limits()
        self.battery.update(percent=100, status="No battery", plugged=True, health=None, hours=None)
        volt = buddy.Buddy()
        volt.timer.stop()
        for _ in range(1200):
            volt.step(1 / 30)
        volt.toggle_panel()
        QTest.qWait(700)
        self.assertEqual(volt.panel.values["health"].text(), "--")
        self.assertIn("doesn't offer", volt.panel.note.text())
        self.assertTrue(volt.panel.tip.isHidden())
        self.assertFalse(self.volt.panel.tip.isHidden())
        self.assertEqual(volt.panel.mode_buttons, {})
        self.assertNotIn("belly", volt.queue)

    def test_battery_story(self):
        now = 1_800_000_000
        points = [(now - 9000, 70, 1), (now - 7000, 80, 1), (now - 3600, 80, 2),
                  (now - 1800, 73, 2), (now - 10, 66, 2)]
        for gap in range(0, 3600, 600):
            points.append((now - gap - 5, 66 + 14 * gap / 3600, 2))
        text = battery.tell_story(sorted(points), False, now)
        self.assertIn("On battery since", text)
        self.assertRegex(text, "Using about 1[34567]% an hour")
        self.assertEqual(battery.tell_story([], True, now), "Just plugged in.")

    def test_nap_lasts_until_clicked(self):
        self.run_for(3)
        self.volt.nap()
        self.run_for(5)
        self.assertEqual(self.volt.state, "sleep")
        self.volt.clicked()
        self.run_for(1)
        self.assertEqual(self.volt.state, "stand")
        self.assertFalse(self.volt.panel.opened)

    def test_click_opens_panel_but_double_click_does_a_trick(self):
        self.run_for(3)
        spot = QPoint(145, 150)
        left = Qt.MouseButton.LeftButton
        QTest.mouseClick(self.volt, left, pos=spot)
        self.run_for(0.4)
        self.assertTrue(self.volt.panel.opened)
        self.volt.panel.pop_close()
        self.run_for(1)
        QTest.mouseClick(self.volt, left, pos=spot)
        QTest.mouseDClick(self.volt, left, pos=spot)
        self.run_for(0.4)
        self.assertEqual(self.volt.state, "trick")
        self.assertFalse(self.volt.panel.opened)

    def test_wont_quit_while_changing_the_limit(self):
        self.volt.panel.job = object()
        self.volt.leave()
        self.assertEqual(self.volt.message[0], "One moment")
        self.volt.panel.job = None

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

    def test_most_important_event_goes_first(self):
        self.run_for(3)
        self.volt.react("ping", QPointF(1, 1))
        self.volt.react("usb", "Stick")
        self.volt.react("belly")
        self.run_for(0.1)
        self.assertEqual(self.volt.act, "spot")
        self.assertIn("belly", self.signs_during(16))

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

    def test_usb_wakes_him_from_hanging(self):
        self.hour = 2
        self.volt.next_walk = 1e9
        self.run_for(6)
        self.volt.desktop.idle = 70
        self.run_for(8)
        self.volt.senses.drive_added.emit("Stick")
        self.assertIn("inspect", self.signs_during(12))


if __name__ == "__main__":
    unittest.main()
