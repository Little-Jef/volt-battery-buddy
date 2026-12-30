"""The focus timer."""
import unittest
from unittest import mock

from PyQt6.QtCore import QPointF

from support import VoltCase  # first, as it finds Volt's code


class FocusTest(VoltCase):
    def test_focus_is_quiet_then_celebrates_and_nags(self):
        self.land_on_window()
        self.assertTrue(self.volt.told("focus")[0])
        self.volt.senses.play(True)
        self.run_for(6)
        self.assertEqual((self.volt.feet.y(), self.volt.perch.window), (self.area.bottom() + 1, None))
        self.assertRegex(self.volt.rig.page[0], r"^\d{2}:\d{2}$")
        self.assertEqual(self.volt.rig.page[1], "Focus")
        spot, self.volt.next_walk, self.volt.next_act = QPointF(self.volt.feet), 0, 0
        self.volt.desktop.popup = (300, 40)
        signs = self.signs_during(100)
        self.assertEqual((self.volt.state, self.volt.feet), ("stand", spot))
        self.assertFalse(signs & {"dance", "huff", "hop", "Ooh, music!"})
        self.assertRegex(self.volt.told("status")[1], r"timer has \d{2}:\d{2} left")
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
        self.volt.menu.choose_flyout(1)
        self.run_for(5)
        self.assertEqual((self.volt.state, self.volt.sign_text()[1]), ("stand", "Focus"))
        self.volt.show_menu()
        self.pick("Stop the timer")
        self.run_for(5)
        self.assertEqual((self.volt.focus, self.volt.sign_text()[0]), (None, "60%"))

    def test_focus_countdown_updates_to_minutes_and_seconds(self):
        self.volt.start_focus(1)
        self.assertEqual(self.volt.companion.focus_countdown.current.text(), "01:00")
        _kind, _start, end = self.volt.focus
        self.skipped += end - self.volt.seconds() - 9.2
        self.volt.mind_the_timer()
        self.assertEqual(self.volt.companion.focus_countdown.current.text(), "00:10")

    def test_focus_sign_is_visible_without_battery_sign_until_timer_ends(self):
        self.volt.panel.show_sign.setChecked(False)
        self.volt.rig.page = self.volt.rig.next_page = ("60%", "On battery", 60, "")
        self.volt.note = ["A queued message"]
        with mock.patch.object(self.volt.desktop, "catch_clicks_in") as clicks:
            self.volt.start_focus(1)
            self.assertFalse(self.volt.settings["show_sign"])
            self.assertTrue(self.volt.rig.show_sign)
            self.assertEqual(self.volt.rig.page[:2], ("01:00", "Focus"))
            self.assertEqual(self.volt.sign_text()[:2], ("01:00", "Focus"))
            self.assertEqual(len(clicks.call_args.args[1]), 2)
            self.run_for(2)
            self.assertRegex(self.volt.rig.page[0], r"^00:5[789]$")
            self.assertEqual(self.volt.rig.page[1], "Focus")
            self.skipped += self.volt.focus[2] - self.volt.seconds()
            self.volt.mind_the_timer()
            self.assertEqual(self.volt.focus[0], "break")
            self.assertTrue(self.volt.rig.show_sign)
            self.assertEqual(self.volt.sign_text()[:2], ("01:00", "Break"))
            self.skipped += 60
            self.volt.mind_the_timer()
            self.assertIsNone(self.volt.focus)
            self.assertFalse(self.volt.rig.show_sign)
            self.assertEqual(len(clicks.call_args.args[1]), 1)

    def test_disabling_battery_sign_during_focus_replaces_battery_immediately(self):
        self.volt.start_focus(1)
        self.volt.rig.page = self.volt.rig.next_page = ("60%", "On battery", 60, "")
        self.volt.panel.show_sign.setChecked(False)
        self.assertTrue(self.volt.rig.show_sign)
        self.assertEqual(self.volt.rig.page[:2], ("01:00", "Focus"))
        self.volt.stop_focus()
        self.assertFalse(self.volt.rig.show_sign)
        self.volt.panel.show_sign.setChecked(True)
        self.volt.start_focus(1)
        self.volt.stop_focus()
        self.assertTrue(self.volt.rig.show_sign)

    def test_focus_countdown_peeks_out_when_minimized(self):
        self.volt.panel.show_sign.setChecked(False)
        self.volt.go("tucked")
        self.volt.start_focus(1)
        self.volt.pose(0.016)
        self.assertTrue(self.volt.rig.show_sign)
        self.assertEqual(self.volt.rig.target["away"], 0)

    def test_only_completed_focus_is_recorded_once(self):
        self.volt.start_focus(1)
        self.volt.stop_focus()
        self.assertEqual(self.volt.companion_store.summary(0, 10**12)[0], 0)
        self.volt.start_focus(1)
        self.skipped += 60
        self.volt.mind_the_timer()
        self.volt.mind_the_timer()
        self.assertEqual(self.volt.companion_store.summary(0, 10**12)[0], 1)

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


if __name__ == "__main__":
    unittest.main()
