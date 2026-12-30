"""Volt and his menu working together. test_menu.py checks the menu by itself."""
import unittest
from unittest import mock

from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtTest import QTest
from support import PretendAwake, VoltCase  # first, as it finds Volt's code

from volt_buddy import buddy
from volt_buddy.behavior import menus
from volt_buddy.power import battery


class VoltMenuTest(VoltCase):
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

    def test_keeping_the_screen_on_plays_its_animation_with_the_menu_open(self):
        self.run_for(2)
        self.volt.show_menu()
        self.run_for(1)
        self.pick("Keep screen on")
        self.assertTrue(self.volt.awake.on and battery.load_settings()["keep_awake"])
        self.run_for(1)
        self.assertEqual((self.volt.state, self.volt.act), ("wait", "screen_on"))
        self.assertIsNotNone(self.volt.screen_progress())
        self.volt.grab()  # draws the little screen
        self.run_for(3)
        self.assertIsNone(self.volt.screen_progress())
        self.pick("Keep screen on")
        self.assertFalse(self.volt.awake.on or battery.load_settings()["keep_awake"])
        self.assertEqual(self.volt.act, "screen_off")
        self.volt.grab()
        self.volt.menu.fold()
        self.run_for(3)
        self.assertNotIn(self.volt.act, menus.SCREEN_TIME)

    def test_the_screen_stays_on_after_volt_restarts(self):
        battery.save_settings({**self.volt.settings, "keep_awake": True})
        again = buddy.Buddy()
        again.timer.stop()
        self.assertTrue(again.awake.on and again.dashboard.keep_awake.isChecked())
        again.dashboard.shutdown()
        again.dashboard.close()
        again.close()

    def test_says_so_when_the_desktop_will_not_keep_the_screen_on(self):
        self.run_for(2)
        self.volt.show_menu()
        with mock.patch.object(PretendAwake, "works", False), \
                mock.patch.object(buddy.QMessageBox, "warning") as warning:
            self.pick("Keep screen on")
            QTest.qWait(20)
        warning.assert_called_once()
        self.assertFalse(self.volt.settings["keep_awake"])
        self.assertFalse(self.volt.dashboard.keep_awake.isChecked())
        self.assertNotEqual(self.volt.act, "screen_on")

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

    def test_menu_focus_and_trick_items_expand_into_shortcuts(self):
        self.run_for(2)
        self.volt.show_menu()
        menu = self.volt.menu
        trick = next(item for item in menu.items if item.name == "Do a trick")
        focus = next(item for item in menu.items if item.name.startswith("Focus for"))
        self.assertEqual([item.name for item in trick.children],
                         ["Surprise me", "Flip", "Whirl", "Skywriting", "Juggling", "All tricks..."])
        self.assertEqual([item.name for item in focus.children],
                         ["15 minutes", "25 minutes", "45 minutes", "60 minutes"])
        menu.choose([item.name for item in menu.items].index("Focus for 25 minutes"))
        self.assertIsNotNone(menu.flyout)
        menu.fold()

    def test_right_click_menu_omits_dashboard_tools(self):
        self.run_for(2)
        self.volt.show_menu()
        names = [item.name for item in self.volt.menu.items]
        self.assertNotIn("Companion tools", names)
        self.assertIn("Care & play", names)
        self.assertIn("Wardrobe", names)
        self.volt.menu.fold()

    def test_menu_timer_shortcut_starts_selected_duration(self):
        self.run_for(2)
        self.volt.show_menu()
        menu = self.volt.menu
        index = next(i for i, item in enumerate(menu.items) if item.name.startswith("Focus for"))
        menu.choose(index)
        menu.choose_flyout(2)
        self.assertEqual(self.volt.focus[0], "work")
        self.assertEqual(self.volt.focus[2] - self.volt.focus[1], 45 * 60)
        self.assertIsNone(self.volt.menu)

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
        self.volt.menu.choose_flyout(0)
        self.assertEqual(self.volt.state, "fly")
        self.assertIn("trick", self.run_for(4))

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
        self.volt.dashboard.stay.setChecked(True)
        self.volt.minimize()
        self.run_for(5)
        self.assertEqual(self.volt.state, "tucked")
        self.volt.dashboard.set_option("size", "small")
        self.run_for(1)
        self.assertEqual(self.volt.state, "tucked")
        self.volt.come_out()
        self.run_for(5)
        self.assertEqual(self.volt.feet, QPointF(500, 400))

    def test_click_opens_panel_but_double_click_does_a_trick(self):
        self.run_for(3)
        spot = QPoint(145, 150)
        left = Qt.MouseButton.LeftButton
        QTest.mouseClick(self.volt, left, pos=spot)
        self.run_for(0.4)
        self.assertTrue(self.volt.dashboard.opened)
        self.volt.dashboard.hide()
        self.run_for(1)
        QTest.mouseClick(self.volt, left, pos=spot)
        QTest.mouseDClick(self.volt, left, pos=spot)
        self.run_for(0.4)
        self.assertEqual(self.volt.state, "trick")
        self.assertFalse(self.volt.dashboard.opened)


if __name__ == "__main__":
    unittest.main()
