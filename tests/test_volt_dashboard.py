"""Volt and his dashboard working together. test_dashboard.py checks the window by itself."""
import ctypes
import gc
import sys
import unittest
import weakref
from unittest import mock

from PyQt6.QtWidgets import QLabel, QPushButton
from support import VoltCase  # first, as it finds Volt's code

from volt_buddy import buddy
from volt_buddy.power import battery
from volt_buddy.windows import panel


class VoltDashboardTest(VoltCase):
    def test_companion_storage_failure_preserves_existing_buddy(self):
        with mock.patch.object(buddy, "Store", side_effect=OSError("disk unavailable")), \
                mock.patch.object(buddy.QTimer, "singleShot"), \
                mock.patch.object(buddy.QMessageBox, "warning") as warning:
            volt = buddy.Buddy()
            volt.timer.stop()
            self.assertIsNone(volt.companion)
            self.assertTrue(volt.told("focus")[0])
            volt.open_companion()
            warning.assert_called_once()
            self.assertIn("disk unavailable", warning.call_args.args[2])
            volt.close()

    def test_companion_initialization_failure_closes_store(self):
        store = mock.Mock()
        error = buddy.sqlite3.DatabaseError("bad schema")
        with mock.patch.object(buddy, "Store", return_value=store), \
                mock.patch.object(buddy, "CompanionPanel", side_effect=error), \
                mock.patch.object(buddy.QTimer, "singleShot"):
            volt = buddy.Buddy()
            volt.timer.stop()
            self.assertIsNone(volt.companion)
            self.assertIsNone(volt.companion_store)
            self.assertIn("bad schema", volt.companion_error)
            store.close.assert_called_once()
            volt.close()

    def test_companion_tools_are_accessible_from_panel_header(self):
        button = next(button for button in self.volt.panel.findChildren(QPushButton)
                      if button.text() == "Tools")
        button.click()
        self.assertTrue(self.volt.companion.isVisible())
        self.volt.companion.close()

    def test_companion_brand_uses_volt_face_instead_of_ai_star(self):
        self.volt.open_companion()
        brand_icons = self.volt.companion.findChildren(QLabel, "brandIcon")
        brand_labels = self.volt.companion.findChildren(QLabel, "brand")
        self.assertEqual(len(brand_icons), 1)
        self.assertFalse(brand_icons[0].pixmap().isNull())
        self.assertEqual([label.text() for label in brand_labels], ["VOLT"])

    def test_care_play_tab_shows_active_game_state(self):
        self.volt.open_companion()
        window = self.volt.companion
        window.set_actions_enabled(True)
        window.set_game_state("bubbles")
        self.assertEqual(window.game_status.text(), "Bubble pop in progress")
        self.assertTrue(window.pop_button.isEnabled())
        self.assertTrue(window.cancel_game_button.isEnabled())
        self.assertTrue(window.play_buttons["bubbles"].isChecked())
        window.set_game_state(None)
        self.assertEqual(window.game_status.text(), "Ready to play")
        self.assertFalse(window.cancel_game_button.isEnabled())

    def test_dashboard_unifies_navigation_and_legacy_controls(self):
        self.volt.toggle_panel()
        window, controls = self.volt.companion, self.volt.panel
        self.assertTrue(window.isVisible())
        self.assertFalse(controls.isVisible())
        self.assertTrue(controls.opened)
        window.battery_button.click()
        self.assertEqual(window.tabs.tabText(window.tabs.currentIndex()), "Battery")
        self.assertTrue(controls.chart.isVisible())
        window.navigation.setCurrentRow(1)
        self.assertEqual(window.page_title.text(), "Productivity")
        self.assertTrue(window.task_text.isVisible())
        self.volt.toggle_panel()
        self.assertFalse(window.isVisible())
        self.assertFalse(controls.opened)

    def test_battery_chart_fits_history_within_selected_range(self):
        controls = self.volt.panel
        controls.range = 100
        with (mock.patch.object(panel.time, "time", return_value=1000),
              mock.patch.object(battery, "charge_history",
                                return_value=[[(850, 80), (920, 75)], [(960, 70), (990, 65)]]),
              mock.patch.object(battery, "story", return_value="")):
            controls.refresh_chart()
        chart = controls.chart
        self.assertEqual(chart.segments, [[(920, 75)], [(960, 70), (990, 65)]])
        self.assertEqual((chart.start, chart.end), (920, 990))
        self.assertAlmostEqual(chart.spot(920, 75).x(), chart.plot().left())
        self.assertAlmostEqual(chart.spot(990, 65).x(), chart.plot().right())

    def test_dashboard_updates_and_stops_computer_gauges_on_navigation(self):
        self.volt.open_companion()
        controls, window = self.volt.panel, self.volt.companion
        window.navigation.setCurrentRow(controls.companion_pages[1])
        self.assertTrue(controls.gauge_timer.isActive())
        window.navigation.setCurrentRow(0)
        self.assertFalse(controls.gauge_timer.isActive())
        window.close()
        self.assertFalse(controls.opened)

    def test_dashboard_shows_current_volt_mood_memories_and_battery_health(self):
        self.volt.mind.memory.update(joy=0.9, bond=0.4, worn=0.0, pets=7)
        self.volt.open_companion()
        window = self.volt.companion
        self.assertIn("cheerful", window.mood_badge.text())
        self.assertIn("Good friends", window.friendship.text())
        self.assertIn("7 cuddles", window.memories.text())
        self.assertEqual(window.battery_health.text(), "86.0%")
        self.volt.mind.memory["joy"] = 0.1
        window.refresh_system()
        self.assertIn("grumpy", window.mood_badge.text())
        self.assertEqual(window.portrait.appearance[2], "grumpy")
        window.close()

    def test_dashboard_stays_stopped_after_shutdown(self):
        companion = self.volt.companion
        companion.shutdown()
        self.assertTrue(companion.closing.is_set())
        self.assertIsNone(companion.store.db)
        companion.sample()
        companion.check_reminders()
        companion.shutdown()

    def test_throwing_volt_away_in_any_order_is_safe(self):
        """Python can empty the dashboard before Volt is gone, which once crashed the program."""
        def collect_last(thing):  # the garbage collector goes through its list in order
            for name in ("PyObject_GC_UnTrack", "PyObject_GC_Track"):
                move = getattr(ctypes.pythonapi, name)
                move.argtypes, move.restype = [ctypes.py_object], None
                move(thing)

        errors = []
        with mock.patch.object(sys, "excepthook", lambda _kind, error, _trace: errors.append(error)):
            for volt_last, dashboard_last in ((True, False), (False, True), (True, True)):
                volt = buddy.Buddy()
                volt.timer.stop()
                if dashboard_last:
                    collect_last(volt.companion)
                if volt_last:
                    collect_last(volt)
                gone = weakref.ref(volt)
                del volt
                gc.collect()
                self.assertIsNone(gone())
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
