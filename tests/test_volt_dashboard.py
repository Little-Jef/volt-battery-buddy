"""Volt and his dashboard working together. test_dashboard.py checks the window by itself."""
import ctypes
import gc
import sys
import time
import unittest
import weakref
from unittest import mock

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QLabel
from support import VoltCase  # first, as it finds Volt's code

from volt_buddy import buddy
from volt_buddy.power import battery


class VoltDashboardTest(VoltCase):
    def without_storage(self):
        """A Volt whose saved data can't be opened."""
        real = buddy.Store

        def store(path):
            if path is not None:
                raise OSError("disk unavailable")
            return real(path)

        with mock.patch.object(buddy, "Store", store), mock.patch.object(buddy.QTimer, "singleShot"):
            volt = buddy.Buddy()
        volt.timer.stop()
        self.addCleanup(volt.close)
        self.addCleanup(volt.dashboard.close)
        self.addCleanup(volt.dashboard.shutdown)
        return volt

    def test_carries_on_when_saved_data_cannot_be_opened(self):
        volt = self.without_storage()
        with mock.patch.object(buddy.QMessageBox, "warning") as warning:
            volt.show_storage_error()
        self.assertIn("disk unavailable", warning.call_args.args[2])
        self.assertTrue(volt.told("focus")[0])
        volt.toggle_dashboard()
        window = volt.dashboard
        self.assertTrue(window.isVisible())
        self.assertIn("disk unavailable", window.status.text())
        hidden = {window.tabs.tabText(i) for i in range(window.tabs.count())
                  if window.navigation.item(i).isHidden()}
        self.assertEqual(hidden, {"Productivity", "Reminders", "History & privacy"})
        window.show_page("Battery")
        self.assertTrue(window.chart.isVisible())

    def test_dashboard_failure_closes_the_store_and_tries_without_it(self):
        store, real = mock.Mock(), buddy.Dashboard
        error = buddy.sqlite3.DatabaseError("bad schema")
        stores = [store, buddy.Store(None)]
        with mock.patch.object(buddy, "Store", side_effect=stores), \
                mock.patch.object(buddy, "Dashboard", side_effect=[error, mock.DEFAULT]) as made, \
                mock.patch.object(buddy.QTimer, "singleShot"):
            made.return_value = real(stores[1], {}, lambda: None, lambda: dict(self.battery), lambda: False)
            volt = buddy.Buddy()
        volt.timer.stop()
        store.close.assert_called_once()
        self.assertIs(volt.store, stores[1])
        self.assertIn("bad schema", volt.storage_error)
        self.assertFalse(made.call_args.kwargs["saves"])
        volt.dashboard.shutdown()
        volt.close()

    def test_dashboard_brand_uses_volt_face_instead_of_ai_star(self):
        self.volt.open_dashboard()
        brand_icons = self.volt.dashboard.findChildren(QLabel, "brandIcon")
        brand_labels = self.volt.dashboard.findChildren(QLabel, "brand")
        self.assertEqual(len(brand_icons), 1)
        self.assertFalse(brand_icons[0].pixmap().isNull())
        self.assertEqual([label.text() for label in brand_labels], ["VOLT"])

    def test_care_play_tab_shows_active_game_state(self):
        self.volt.open_dashboard()
        window = self.volt.dashboard
        window.set_actions_enabled(True)
        window.set_game_state("bubbles")
        self.assertEqual(window.game_status.text(), "Bubble pop in progress")
        self.assertTrue(window.pop_button.isEnabled())
        self.assertTrue(window.cancel_game_button.isEnabled())
        self.assertTrue(window.play_buttons["bubbles"].isChecked())
        window.set_game_state(None)
        self.assertEqual(window.game_status.text(), "Ready to play")
        self.assertFalse(window.cancel_game_button.isEnabled())

    def test_dashboard_opens_moves_between_pages_and_closes(self):
        self.volt.toggle_dashboard()
        window = self.volt.dashboard
        self.assertTrue(window.isVisible() and window.opened)
        window.battery_button.click()
        self.assertEqual(window.tabs.tabText(window.tabs.currentIndex()), "Battery")
        self.assertTrue(window.chart.isVisible())
        window.navigation.setCurrentRow(1)
        self.assertEqual(window.page_title.text(), "Productivity")
        self.assertTrue(window.task_text.isVisible())
        self.volt.toggle_dashboard()
        self.assertFalse(window.isVisible() or window.opened)

    def test_every_page_fits_without_scrolling_sideways(self):
        self.volt.open_dashboard()
        window = self.volt.dashboard
        for width in (1, 799, 800):  # as small as it goes, and either side of the sidebar changing
            window.resize(width, 680)
            for index in range(window.tabs.count()):
                window.navigation.setCurrentRow(index)
                QTest.qWait(20)
                with self.subTest(width=window.width(), page=window.tabs.tabText(index)):
                    self.assertEqual(window.tabs.widget(index).horizontalScrollBar().maximum(), 0)

    def test_sidebar_shows_only_icons_in_a_small_window(self):
        self.volt.open_dashboard()
        window = self.volt.dashboard
        item = window.navigation.item(window.page_index("Wardrobe"))
        for width, text, tip in ((920, "Wardrobe", ""), (640, "", "Wardrobe"), (920, "Wardrobe", "")):
            window.resize(width, 680)
            QTest.qWait(20)
            self.assertEqual((item.text(), item.toolTip()), (text, tip))
            self.assertEqual(item.data(Qt.ItemDataRole.AccessibleTextRole), "Wardrobe")
        window.show_page("Wardrobe")
        self.assertEqual(window.page_title.text(), "Wardrobe")

    def test_battery_chart_fits_history_within_selected_range(self):
        controls = self.volt.dashboard
        controls.range = 100
        with (mock.patch.object(time, "time", return_value=1000),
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
        self.volt.open_dashboard()
        window = self.volt.dashboard
        window.show_page("Computer")
        self.assertTrue(window.gauge_timer.isActive())
        window.navigation.setCurrentRow(0)
        self.assertFalse(window.gauge_timer.isActive())
        window.close()
        self.assertFalse(window.opened)

    def test_dashboard_shows_current_volt_mood_memories_and_battery_health(self):
        self.volt.mind.memory.update(joy=0.9, bond=0.4, worn=0.0, pets=7)
        self.volt.open_dashboard()
        window = self.volt.dashboard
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
        dashboard = self.volt.dashboard
        dashboard.shutdown()
        self.assertTrue(dashboard.closing.is_set())
        self.assertIsNone(dashboard.store.db)
        dashboard.sample()
        dashboard.check_reminders()
        dashboard.shutdown()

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
                    collect_last(volt.dashboard)
                if volt_last:
                    collect_last(volt)
                gone = weakref.ref(volt)
                del volt
                gc.collect()
                self.assertIsNone(gone())
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
