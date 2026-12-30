"""Volt performing his tricks. test_tricks.py checks how each trick moves."""
import os
import unittest
from unittest import mock

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtTest import QTest

from support import VoltCase, app  # first, as it finds Volt's code
from volt_buddy.behavior import shared
from volt_buddy.character import tricks
from volt_buddy.character.rig import Rig
from volt_buddy.power import battery
from volt_buddy.windows import panel


class VoltTricksTest(VoltCase):
    def test_every_trick_ends_where_it_began(self):
        self.window(y=550)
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

    def test_gentler_tricks_setting_is_saved(self):
        self.assertFalse(self.volt.panel.reduced_motion.isChecked())
        self.volt.panel.reduced_motion.setChecked(True)
        self.assertTrue(battery.load_settings()["reduced_motion"])

    def test_toss_shows_a_prop_without_enabling_the_battery_sign(self):
        rig = Rig()
        rig.configure({"show_sign": False})
        rig.toss = 1 / 3
        image = QImage(300, 300, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.translate(150, 250)
        rig.paint_sign(painter, rig.value, 0)
        painter.end()
        self.assertGreater(image.pixelColor(150, 65).alpha(), 0)
        self.assertFalse(rig.show_sign)

    def test_gentler_tricks_reduce_travel_and_rotation(self):
        self.volt.panel.reduced_motion.setChecked(True)
        for trick in ("flip", "whirl", "toss", "loop"):
            with self.subTest(trick=trick):
                self.volt.go("stand")
                self.volt.do_trick(trick)
                self.volt.clock = self.volt.since + 0.18 + tricks.TRICK_BY_NAME[trick].duration / 2
                self.volt.step_trick(0)
                self.assertLessEqual(abs(self.volt.rig.value["spin"]), 18.1)
                self.assertLessEqual(abs(self.volt.rig.whirl), 0.081)
                self.assertLessEqual(abs(self.volt.rig.toss), 0.101)
                self.assertLessEqual(abs(self.volt.feet.y() - self.volt.trick_from.y()), 51 * self.volt.scale)
                self.volt.interrupt()

    def test_locked_screen_cancels_trick_and_resets_rig(self):
        self.volt.do_trick("whirl")
        self.volt.clock = self.volt.since + 0.6
        self.volt.step_trick(0)
        self.assertNotEqual(self.volt.rig.whirl, 0)
        self.volt.set_locked(True)
        self.assertEqual(self.volt.state, "stand")
        self.assertEqual((self.volt.rig.whirl, self.volt.rig.toss), (0, 0))
        self.assertFalse(self.volt.told_trick("flip")[0])

    def test_queued_loop_is_rechecked_after_landing(self):
        self.volt.go("fly")
        self.assertTrue(self.volt.told_trick("loop")[0])
        request = self.volt.after_landing
        self.assertIsNotNone(request)
        self.volt.go("stand")
        with (mock.patch.object(self.volt, "can_loop", return_value=False),
              mock.patch.object(self.volt, "do_trick") as do_trick):
            request()
            do_trick.assert_not_called()
        self.assertIn("more room", self.volt.companion.care_message.text())

    def test_explicit_dashboard_trick_works_during_quiet_and_focus(self):
        self.volt.settings["quiet"] = True
        self.volt.focus = ("work", self.volt.clock, self.volt.clock + 60)
        self.volt.dashboard_play("trick")
        self.assertEqual(self.volt.state, "trick")

    def test_named_dashboard_trick_reports_busy_game(self):
        self.volt.game = {"kind": "bubbles"}
        self.volt.dashboard_trick("flip")
        self.assertIn("Finish the current game", self.volt.companion.trick_message.text())
        self.assertFalse(self.volt.told_trick("flip")[0])
        self.volt.game = None

    def test_showcase_performs_the_selected_trick(self):
        area = self.volt.area()
        self.volt.feet = QPointF(area.center().x(), area.bottom() + 1)
        self.volt.companion.trick_list.setCurrentRow(6)
        self.volt.companion.update_trick_availability()
        self.assertTrue(self.volt.companion.perform_trick_button.isEnabled())
        self.volt.companion.perform_trick_button.click()
        self.assertEqual((self.volt.state, self.volt.trick), ("trick", "wingdance"))

    @unittest.skipUnless(app.platformName() == "xcb" and os.environ.get("VOLT_X11_POINTER_TESTS") == "1",
                         "requires an isolated X11 display")
    def test_showcase_keyboard_preview_then_live_performance(self):
        area = self.volt.area()
        self.volt.feet = QPointF(area.center().x(), area.bottom() + 1)
        self.volt.open_trick_showcase()
        QTest.qWait(100)
        panel = self.volt.companion
        panel.trick_list.setFocus()
        QTest.keyClick(panel.trick_list, Qt.Key.Key_End)
        self.assertEqual(panel.selected_trick().name, "swoop")
        panel.preview_trick_button.setFocus()
        QTest.keyClick(panel.preview_trick_button, Qt.Key.Key_Space)
        self.assertTrue(panel.trick_preview.timer.isActive())
        self.assertEqual(self.volt.state, "stand")
        panel.perform_trick_button.setFocus()
        QTest.keyClick(panel.perform_trick_button, Qt.Key.Key_Space)
        self.assertFalse(panel.trick_preview.timer.isActive())
        self.assertEqual((self.volt.state, self.volt.trick), ("trick", "swoop"))

    def test_prototype_effects_follow_playback_and_clear_on_lock(self):
        area = self.volt.area()
        for name in ("skywriting", "juggle"):
            with self.subTest(trick=name):
                self.volt.set_locked(False)
                self.volt.go("stand")
                self.volt.perch = self.volt.floor()
                self.volt.feet = QPointF(area.center().x(), area.bottom() + 1)
                self.assertEqual(self.volt.trick_unavailable(name), "")
                self.assertTrue(self.volt.told_trick(name)[0])
                self.assertTrue(self.volt.trick_effects.isVisible())
                self.volt.clock = self.volt.since + 0.18 + tricks.TRICK_BY_NAME[name].duration * 0.5
                self.volt.step_trick(0)
                self.assertAlmostEqual(self.volt.trick_effects.progress, 0.5)
                if name == "skywriting":
                    self.assertNotEqual(self.volt.feet, self.volt.trick_from)
                self.volt.set_locked(True)
                self.assertFalse(self.volt.trick_effects.isVisible())
                self.assertIsNone(self.volt.trick_effects.name)

    def test_all_tricks_clean_up_after_interruption_in_both_motion_modes(self):
        area = self.volt.area()
        for gentle in (False, True):
            self.volt.settings["reduced_motion"] = gentle
            for name in shared.TRICKS:
                with self.subTest(name=name, gentle=gentle):
                    self.volt.set_locked(False)
                    self.volt.go("stand")
                    self.volt.perch = self.volt.floor()
                    self.volt.feet = QPointF(area.center().x(), area.bottom() + 1)
                    self.assertEqual(self.volt.trick_unavailable(name), "")
                    self.volt.do_trick(name)
                    self.assertEqual(self.volt.state, "trick")
                    self.volt.clock = self.volt.since + 0.18 + tricks.TRICK_BY_NAME[name].duration / 2
                    self.volt.step_trick(0.016)
                    if name == "vanish":
                        self.assertLess(self.volt.rig.trick_opacity, 1)
                        self.assertGreater(self.volt.rig.trick_opacity, 0)
                    self.volt.set_locked(True)
                    self.assertEqual(self.volt.state, "stand")
                    self.assertEqual(self.volt.rig.trick_opacity, 1)
                    self.assertEqual((self.volt.rig.whirl, self.volt.rig.toss), (0, 0))
                    self.assertIsNone(self.volt.rig.juggle)
                    self.assertIsNone(self.volt.rig.wingdance)
                    self.assertIsNone(self.volt.rig.stride)
                    self.assertFalse(self.volt.trick_effects.isVisible())

    def test_all_tricks_finish_at_the_starting_position(self):
        area = self.volt.area()
        for gentle in (False, True):
            self.volt.settings["reduced_motion"] = gentle
            for name in shared.TRICKS:
                with self.subTest(name=name, gentle=gentle):
                    self.volt.go("stand")
                    self.volt.perch = self.volt.floor()
                    self.volt.feet = QPointF(area.center().x(), area.bottom() + 1)
                    start = QPointF(self.volt.feet)
                    self.volt.do_trick(name)
                    self.assertEqual(self.volt.state, "trick")
                    self.volt.clock = self.volt.since + 0.19 + tricks.TRICK_BY_NAME[name].duration
                    self.volt.step_trick(0.016)
                    self.assertEqual(self.volt.state, "stand")
                    self.assertEqual(self.volt.feet, start)
                    self.assertEqual(self.volt.rig.trick_opacity, 1)
                    self.assertFalse(self.volt.trick_effects.isVisible())

    def test_skywriting_refuses_when_there_is_not_enough_room(self):
        area = self.volt.area()
        self.volt.feet = QPointF(area.left() + self.volt.half, area.top() + self.volt.headroom)
        success, reason = self.volt.told_trick("skywriting")
        self.assertFalse(success)
        self.assertIn("more room", reason)

    def test_airborne_tricks_refuse_when_their_path_would_leave_the_screen(self):
        area = self.volt.area()
        self.volt.feet = QPointF(area.center().x(), area.top() + self.volt.headroom)
        self.assertIn("more room", self.volt.told_trick("flip")[1])
        self.volt.feet = QPointF(area.left() + self.volt.half, area.bottom() + 1)
        self.assertIn("more room", self.volt.told_trick("loop")[1])

    def test_moving_a_perch_cancels_the_active_trick(self):
        self.window(y=550)
        self.run_for(6)
        self.volt.next_walk = 1e9
        self.assertIsNotNone(self.volt.perch.window)
        self.volt.do_trick("whirl")
        self.assertEqual(self.volt.state, "trick")
        self.volt.desktop.front = self.volt.desktop.front._replace(y=560)
        self.volt.step_trick(0.016)
        self.assertEqual(self.volt.state, "stand")
        self.assertEqual(self.volt.feet.y(), 560)
        self.assertEqual(self.volt.rig.whirl, 0)


if __name__ == "__main__":
    unittest.main()
