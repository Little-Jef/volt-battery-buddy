"""The dashboard by itself, on a pretend desktop."""
import csv
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
import time
import unittest
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from PyQt6.QtCore import QByteArray, QParallelAnimationGroup, QProcess, Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog

from volt_buddy.dashboard import widgets
from volt_buddy.dashboard import window as dashboard_window
from volt_buddy.dashboard.data import Store
from volt_buddy.dashboard.metrics import Sampler
from volt_buddy.dashboard.pages import system, wardrobe
from volt_buddy.dashboard.style import volt_face_icon
from volt_buddy.dashboard.widgets import Portrait
from volt_buddy.power import battery
from volt_buddy.wayland import native

app = QApplication.instance() or QApplication([])


class DashboardTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        path = Path(self.folder.name)
        self.store = Store(path / "companion.sqlite3")
        self.addCleanup(self.store.close)
        self.patch = mock.patch.object(battery, "SETTINGS", path / "settings.json")
        self.patch.start()
        self.addCleanup(self.patch.stop)
        backlights = mock.patch.object(system, "BACKLIGHTS", path / "backlights")
        backlights.start()
        self.addCleanup(backlights.stop)
        with mock.patch.object(QTimer, "singleShot"):
            self.panel = dashboard_window.Dashboard(
                self.store, {}, lambda: None,
                lambda: {"percent": 55, "status": "Discharging"}, lambda: False)
        self.panel.reminder_timer.stop()
        self.panel.sample_timer.stop()
        self.panel.live_timer.stop()
        self.addCleanup(self.panel.close)

    def test_create_complete_and_reopen_task(self):
        self.panel.task_text.setText("Write notes")
        self.panel.add_task()
        self.assertEqual(self.panel.task_list.count(), 1)
        self.panel.task_list.setCurrentRow(0)
        self.panel.toggle_task()
        self.assertEqual(self.store.summary(0, 10**12)[1], 1)
        self.panel.task_list.setCurrentRow(0)
        self.panel.toggle_task()
        self.assertEqual(self.store.summary(0, 10**12)[1], 0)

    def test_summary_advances_when_local_day_changes(self):
        second = date(2026, 1, 2)
        noon = time.mktime(datetime(2026, 1, 2, 12).timetuple())
        self.store.record_focus("tomorrow", noon)
        self.panel.show()
        with mock.patch.object(dashboard_window, "date", wraps=date) as calendar:
            calendar.today.return_value = date(2026, 1, 1)
            self.panel.refresh_summary()
            self.assertIn("0 completed focus sessions", self.panel.summary.text())
            calendar.today.return_value = second
            self.panel.refresh_system()
            self.assertIn("1 completed focus sessions", self.panel.summary.text())

    def test_overview_opens_battery_settings(self):
        callback = mock.Mock()
        self.panel.battery_settings.connect(callback)
        self.panel.battery_button.click()
        callback.assert_called_once()

    def test_overview_portrait_renders(self):
        self.panel.show()
        portrait = self.panel.findChild(Portrait)
        image = portrait.grab().toImage()
        colors = {image.pixel(x, y) for x in range(0, image.width(), 4)
                  for y in range(0, image.height(), 4)}
        self.assertGreater(len(colors), 5)

    def test_dashboard_face_loads(self):
        self.assertFalse(volt_face_icon().isNull())

    def test_grumpy_portrait_stays_grumpy_when_volt_is_resting(self):
        self.panel.portrait.sync({}, "grumpy", asleep=True)
        self.assertGreater(self.panel.portrait.rig.target["brow"], 0)
        self.assertLess(self.panel.portrait.rig.target["curve"], 0)

    def test_overview_portrait_hides_battery_cable_by_default(self):
        self.assertFalse(self.panel.portrait.rig.show_cable)

    def test_navigation_and_live_overview_update_on_open(self):
        self.panel.show()
        self.assertIn("55.0%", self.panel.overview.text())
        self.panel.navigation.setFocus()
        QTest.keyClick(self.panel.navigation, Qt.Key.Key_Down)
        self.assertEqual(self.panel.page_title.text(), "Productivity")
        self.assertEqual(self.panel.tabs.currentIndex(), 1)

    def test_focus_countdown_drops_new_values_and_formats_seconds(self):
        self.panel.set_focus_countdown(24 * 60 + 9)
        self.assertEqual(self.panel.focus_countdown.current.text(), "24:09")
        self.assertEqual(self.panel.focus_countdown.animation.state(),
                         QParallelAnimationGroup.State.Running)
        QTest.qWait(300)
        self.panel.set_focus_countdown(5 * 60)
        self.assertEqual(self.panel.focus_countdown.current.text(), "05:00")
        self.assertEqual(self.panel.focus_countdown.animation.state(),
                         QParallelAnimationGroup.State.Running)

    def test_screen_sleep_countdown_can_restart_and_cancel(self):
        action = mock.Mock(return_value=True)
        self.assertFalse(self.panel.screen_sleep_start.isEnabled())
        self.panel.set_screen_sleep_action(action)
        self.panel.screen_sleep_minutes.setValue(2)
        with mock.patch.object(time, "monotonic", return_value=100):
            self.panel.screen_sleep_start.click()
        with mock.patch.object(time, "monotonic", return_value=130):
            self.panel.update_screen_sleep()
            self.assertEqual(self.panel.screen_sleep_status.text(), "Screen sleeps in 1:30")
            self.panel.screen_sleep_minutes.setValue(1)
            self.panel.screen_sleep_start.click()
        self.panel.hide()
        with mock.patch.object(time, "monotonic", return_value=189):
            self.panel.update_screen_sleep()
        action.assert_not_called()
        self.panel.screen_sleep_cancel.click()
        with mock.patch.object(time, "monotonic", return_value=200):
            self.panel.update_screen_sleep()
        action.assert_not_called()
        self.assertFalse(self.panel.screen_sleep_timer.isActive())

    def test_screen_sleep_fires_once_and_reports_failure(self):
        for success in (True, False):
            with self.subTest(success=success):
                action = mock.Mock(return_value=success)
                self.panel.set_screen_sleep_action(action)
                with mock.patch.object(time, "monotonic", return_value=100):
                    self.panel.screen_sleep_minutes.setValue(1)
                    self.panel.screen_sleep_start.click()
                with mock.patch.object(time, "monotonic", return_value=160):
                    self.panel.update_screen_sleep()
                    self.panel.update_screen_sleep()
                action.assert_called_once_with()
                self.assertFalse(self.panel.screen_sleep_timer.isActive())
                self.assertFalse(self.panel.screen_sleep_cancel.isEnabled())
                if success:
                    self.assertIn("complete", self.panel.screen_sleep_status.text())
                else:
                    self.assertIn("could not turn off", self.panel.error_alert.text())
                    self.panel.error_alert.close()

    def test_brightness_slider_reads_backlight_and_sets_latest_value(self):
        device = system.BACKLIGHTS / "panel0"
        device.mkdir(parents=True)
        (device / "brightness").write_text("400")
        (device / "max_brightness").write_text("1000")
        with mock.patch.object(shutil, "which", return_value="/usr/bin/gdbus"):
            self.panel.setup_brightness()
        self.assertTrue(self.panel.brightness_slider.isEnabled())
        self.assertEqual(self.panel.brightness_slider.value(), 40)
        with mock.patch.object(self.panel.brightness_process, "start") as start:
            self.panel.brightness_slider.setValue(20)
            self.panel.brightness_slider.setValue(25)
            self.panel.apply_brightness()
        args = start.call_args.args
        self.assertEqual(args[0], "/usr/bin/gdbus")
        self.assertEqual(args[1][-3:], ["backlight", "panel0", "uint32 250"])
        self.panel.brightness_timeout.stop()
        (device / "brightness").write_text("250")
        self.panel.brightness_finished(0, QProcess.ExitStatus.NormalExit)
        self.assertEqual(self.panel.brightness_status.text(), "Brightness: 25%")
        (device / "brightness").write_text("600")
        self.panel.refresh_brightness()
        self.assertEqual(self.panel.brightness_slider.value(), 60)

    def test_brightness_failure_restores_reading_and_reports_error(self):
        device = system.BACKLIGHTS / "panel0"
        device.mkdir(parents=True)
        (device / "brightness").write_text("5")
        (device / "max_brightness").write_text("100")
        with mock.patch.object(shutil, "which", return_value="/usr/bin/gdbus"):
            self.panel.setup_brightness()
        self.panel.brightness_slider.setValue(1)
        with mock.patch.object(self.panel.brightness_process, "start") as start:
            self.panel.apply_brightness()
        self.assertEqual(start.call_args.args[1][-1], "uint32 1")
        with mock.patch.object(self.panel.brightness_process, "readAllStandardError",
                               return_value=QByteArray(b"access denied")):
            self.panel.brightness_finished(1, QProcess.ExitStatus.NormalExit)
        self.assertEqual(self.panel.brightness_slider.value(), 5)
        self.assertIn("access denied", self.panel.error_alert.text())
        self.panel.error_alert.close()

    def test_brightness_unavailable_without_backlight_or_gdbus(self):
        with mock.patch.object(shutil, "which", return_value="/usr/bin/gdbus"):
            self.panel.setup_brightness()
        self.assertFalse(self.panel.brightness_slider.isEnabled())
        self.assertIn("No readable", self.panel.brightness_status.text())
        with mock.patch.object(shutil, "which", return_value=None):
            self.panel.setup_brightness()
        self.assertIn("gdbus", self.panel.brightness_status.text())

    def test_dashboard_distinguishes_unavailable_battery_and_character_state(self):
        self.panel.battery_info = lambda: {"percent": 100, "status": "No battery", "health": None}
        self.panel.show()
        self.assertEqual(self.panel.overview.text(), "Unavailable")
        self.assertEqual(self.panel.battery_health.text(), "Unavailable")
        self.assertTrue(self.panel.charge_bar.isHidden())
        self.assertTrue(self.panel.health_bar.isHidden())
        self.assertIn("unavailable", self.panel.mood_badge.text())
        self.assertIn("unavailable", self.panel.friendship.text())
        self.assertFalse(self.panel.care_controls.isEnabled())
        self.assertFalse(self.panel.wardrobe_buttons["explorer"].isEnabled())
        self.assertIn("X11/XWayland", self.panel.care_message.text())
        self.assertIn("X11/XWayland", self.panel.wardrobe_note.text())

    def test_trick_preview_is_opt_in_reduced_and_stops_on_navigation_and_close(self):
        self.panel.settings["reduced_motion"] = True
        self.panel.navigation.setCurrentRow(5)
        self.panel.show()
        self.assertEqual(self.panel.trick_list.count(), 9)
        self.assertFalse(self.panel.trick_preview.timer.isActive())
        self.panel.preview_trick_button.click()
        self.assertTrue(self.panel.trick_preview.timer.isActive())
        self.assertTrue(self.panel.trick_preview.gentle)
        QTest.qWait(80)
        self.assertGreater(self.panel.trick_preview.progress, 0)
        self.panel.navigation.setCurrentRow(0)
        self.assertFalse(self.panel.trick_preview.timer.isActive())
        self.panel.navigation.setCurrentRow(5)
        self.panel.preview_trick_button.click()
        self.panel.close()
        self.assertFalse(self.panel.trick_preview.timer.isActive())

    def test_trick_selection_emits_named_request_and_reports_unavailability(self):
        requested = mock.Mock()
        self.panel.trick_requested.connect(requested)
        self.panel.trick_availability = lambda name: "Needs room" if name == "skywriting" else ""
        self.panel.set_actions_enabled(True)
        self.panel.trick_list.setCurrentRow(4)
        self.assertFalse(self.panel.perform_trick_button.isEnabled())
        self.assertEqual(self.panel.trick_message.text(), "Needs room")
        self.panel.trick_list.setCurrentRow(5)
        self.panel.preview_trick_button.click()
        self.assertTrue(self.panel.trick_preview.timer.isActive())
        self.panel.perform_trick_button.click()
        self.assertFalse(self.panel.trick_preview.timer.isActive())
        requested.assert_called_once_with("juggle")
        self.panel.surprise_trick_button.click()
        requested.assert_called_with("")

    def test_native_trick_showcase_does_not_enable_desktop_playback(self):
        self.panel.navigation.setCurrentRow(5)
        self.assertFalse(self.panel.perform_trick_button.isEnabled())
        self.assertFalse(self.panel.surprise_trick_button.isEnabled())
        self.assertIn("X11/XWayland", self.panel.trick_message.text())
        self.assertTrue(self.panel.preview_trick_button.isEnabled())

    def test_trick_showcase_fits_a_narrow_dashboard(self):
        self.panel.resize(600, 680)
        self.panel.navigation.setCurrentRow(5)
        self.panel.show()
        app.processEvents()
        self.assertEqual(self.panel.tabs.widget(5).horizontalScrollBar().maximum(), 0)

    def test_wardrobe_displays_milestones_and_updates_selected_look(self):
        self.panel.set_actions_enabled(True)
        self.panel.update_wardrobe({"unlocks": []})
        self.assertFalse(self.panel.wardrobe_buttons["aviator"].isEnabled())
        self.assertIn("5 cuddles", self.panel.wardrobe_buttons["aviator"].text())
        self.panel.settings["outfit"] = "aviator"
        self.panel.update_wardrobe({"unlocks": ["aviator"]})
        self.assertTrue(self.panel.wardrobe_buttons["aviator"].isEnabled())
        self.assertTrue(self.panel.wardrobe_buttons["aviator"].isChecked())
        self.assertEqual(self.panel.wardrobe_selected.text(), "Aviator")
        self.assertIn("goggles", self.panel.wardrobe_story.text())
        self.assertEqual(self.panel.wardrobe_portrait.appearance[0], "aviator")
        for name in ("gardener", "artist", "dreamer"):
            self.assertTrue(self.panel.wardrobe_buttons[name].isEnabled())
            self.assertTrue(self.panel.wardrobe_buttons[name].toolTip())

    def test_wardrobe_can_be_operated_with_the_keyboard(self):
        self.panel.set_actions_enabled(True)
        self.panel.update_wardrobe({"unlocks": []})
        picked = mock.Mock()
        self.panel.outfit_requested.connect(picked)
        self.panel.navigation.setCurrentRow(6)
        self.panel.show()
        button = self.panel.wardrobe_buttons["explorer"]
        button.setFocus()
        QTest.keyClick(button, Qt.Key.Key_Space)
        picked.assert_called_once_with("explorer")

    def test_holiday_preview_updates_when_the_season_changes(self):
        self.panel.set_actions_enabled(True)
        with mock.patch.object(wardrobe, "date", wraps=date) as calendar, \
                mock.patch.object(widgets, "date", calendar):
            calendar.today.return_value = date(2026, 6, 1)
            self.panel.update_wardrobe({"unlocks": []})
            previous_icon = self.panel.wardrobe_buttons["auto"].icon().cacheKey()
            self.assertIsNone(self.panel.wardrobe_portrait.appearance[0])
            calendar.today.return_value = date(2026, 12, 25)
            self.panel.update_wardrobe({"unlocks": []})
            self.assertEqual(self.panel.wardrobe_portrait.appearance[0], "santa")
            self.assertNotEqual(self.panel.wardrobe_buttons["auto"].icon().cacheKey(), previous_icon)

    def test_battery_health_above_design_is_shown_without_overflowing_the_bar(self):
        self.panel.battery_info = lambda: {"percent": 55, "status": "Discharging", "health": 110}
        self.panel.show()
        self.assertEqual(self.panel.battery_health.text(), "110.0%")
        self.assertEqual(self.panel.health_bar.value(), 100)

    def test_overdue_reminder_is_kept_until_user_acts(self):
        reminder = self.store.add_reminder("Break", 1)
        with mock.patch.object(self.panel, "notify") as notify:
            self.panel.check_reminders()
            self.assertIsNotNone(self.panel.alert)
            self.assertTrue(self.panel.alert.isVisible())
            self.assertEqual(self.store.due_reminders()[0][0], reminder)
            snooze = next(button for button in self.panel.alert.buttons()
                          if button.text() == "Snooze 10 minutes")
            snooze.click()
            self.assertEqual(self.store.due_reminders(), [])
            self.assertEqual(len(self.store.reminders()), 1)
            path = self.store.db.execute("PRAGMA database_list").fetchone()[2]
            reopened = Store(path)
            try:
                self.assertEqual(reopened.due_reminders(), [])
                self.assertEqual(reopened.due_reminders(time.time() + 601)[0][0], reminder)
            finally:
                reopened.close()
            notify.assert_called_once_with("Break")

    def test_dismissed_reminder_remains_due_and_done_is_persistent(self):
        self.store.add_reminder("Break", 1)
        with mock.patch.object(self.panel, "notify"):
            self.panel.check_reminders()
            later = next(button for button in self.panel.alert.buttons() if button.text() == "Later")
            later.click()
            self.assertEqual(len(self.store.due_reminders()), 1)
            self.panel.check_reminders()
            done = next(button for button in self.panel.alert.buttons() if button.text() == "Done")
            done.click()
        reopened = Store(self.store.db.execute("PRAGMA database_list").fetchone()[2])
        try:
            self.assertEqual(reopened.due_reminders(), [])
        finally:
            reopened.close()

    def test_window_close_dismisses_reminder_without_consuming_it(self):
        self.store.add_reminder("Break", 1)
        with mock.patch.object(self.panel, "notify"):
            self.panel.check_reminders()
            self.assertTrue(self.panel.alert.close())
        self.assertIsNone(self.panel.alert)
        self.assertEqual(len(self.store.due_reminders()), 1)

    def test_paused_or_cleared_history_discards_in_flight_sample(self):
        values = dict(cpu=10, memory=20, memory_total=40, temperature=None, disk_free=30, disk_total=50,
                      network="Private",
                      received=4, sent=5, battery=55, connectivity="Interface up")
        old_sampler = self.panel.sampler
        self.panel.set_recording(False)
        self.panel.save_sample((old_sampler, values))
        self.assertEqual(self.store.samples(0), [])
        self.panel.set_recording(True)
        old_sampler = self.panel.sampler
        self.panel.save_sample((old_sampler, values))
        with mock.patch.object(battery, "HEALTH_LOG", Path(self.folder.name) / "health.csv"):
            battery.HEALTH_LOG.write_text("health")
            self.panel.clear_history()
            self.panel.save_sample((old_sampler, values))
            self.assertFalse(battery.HEALTH_LOG.exists())
        self.assertEqual(self.store.samples(0), [])

    def test_system_history_is_off_until_you_turn_it_on(self):
        self.panel.show()
        values = dict(cpu=10, memory=20, memory_total=40, temperature=None,
                      disk_free=30, disk_total=50, network="Private",
                      received=4, sent=5, battery=55, connectivity="Interface up")
        self.assertFalse(self.panel.recording.isChecked())
        self.assertIn("off", self.panel.history.text())
        with mock.patch.object(system.threading, "Thread") as thread:
            self.panel.sample()
            thread.assert_not_called()
            self.panel.save_sample((self.panel.sampler, values))
            self.assertEqual(self.store.samples(0), [])
            self.panel.recording.click()
            self.assertTrue(battery.load_settings()["record_history"])
            self.panel.sample()
            thread.assert_called_once()
        self.panel.save_sample((self.panel.sampler, values))
        self.assertEqual(len(self.store.samples(0)), 1)

    def test_capacity_data_does_not_change_persisted_sample_format(self):
        self.panel.settings["record_history"] = True
        values = dict(cpu=10, memory=20, memory_total=40, temperature=None,
                      disk_free=30, disk_total=50, network="Private",
                      received=4, sent=5, battery=55, connectivity="Interface up")
        self.panel.save_sample((self.panel.sampler, values))
        sample = self.store.samples(0)[0]
        self.assertEqual((sample[2], sample[4], sample[5]), (20, 30, "Private"))
        self.assertEqual((values["memory_total"], values["disk_total"]), (40, 50))

    def test_repeated_samples_in_five_minutes_share_one_bucket(self):
        self.panel.settings["record_history"] = True
        values = dict(cpu=10, memory=20, memory_total=40, temperature=None,
                      disk_free=30, disk_total=50, network="Home",
                      received=4, sent=5, battery=55, connectivity="Interface up")
        with mock.patch.object(time, "time", side_effect=[301, 599]):
            self.panel.save_sample((self.panel.sampler, values))
            self.panel.save_sample((self.panel.sampler, values))
        samples = self.store.samples(0)
        self.assertEqual(len(samples), 1)
        self.assertEqual((samples[0][0], samples[0][6], samples[0][7]), (300, 8, 10))

    def test_export_contains_network_history_and_is_private(self):
        self.store.save_sample(time.time(), 1, 2, None, 3, "Private name", 4, 5)
        path = Path(self.folder.name) / "history.csv"
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            self.panel.export_history()
        with path.open(newline="") as file:
            rows = list(csv.reader(file))
        self.assertEqual(rows[1][5], "Private name")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_reminder_database_failure_is_visible_even_when_panel_is_hidden(self):
        error = sqlite3.OperationalError("disk error")
        with mock.patch.object(self.store, "due_reminders", side_effect=error):
            self.panel.check_reminders()
        self.assertIsNotNone(self.panel.error_alert)
        self.assertTrue(self.panel.error_alert.isVisible())
        self.assertIn("disk error", self.panel.error_alert.text())
        self.panel.error_alert.close()

    def test_desktop_notifications_can_be_disabled(self):
        self.panel.set_reminder_notifications(False)
        with mock.patch.object(shutil, "which") as which:
            self.panel.notify("Break")
        which.assert_not_called()

    def test_disk_alert_is_opt_in_and_rate_limited(self):
        low_disk = SimpleNamespace(total=100 * 2**30, free=2 * 2**30)
        with mock.patch.object(shutil, "disk_usage", return_value=low_disk), \
                mock.patch.object(time, "monotonic") as clock:
            clock.return_value = 100
            self.panel.check_disk_alert()
            self.assertIsNone(self.panel.disk_alert)
            self.panel.set_disk_alerts(True)
            self.assertTrue(self.panel.disk_alert.isVisible())
            self.panel.disk_alert.close()
            clock.return_value = 3699
            self.panel.check_disk_alert()
            self.assertIsNone(self.panel.disk_alert)
            clock.return_value = 3700
            self.panel.check_disk_alert()
            self.assertTrue(self.panel.disk_alert.isVisible())
            self.panel.disk_alert.close()

    def test_disk_alert_ignores_healthy_unknown_and_locked_readings(self):
        self.panel.settings["disk_alerts"] = True
        healthy = SimpleNamespace(total=100 * 2**30, free=10 * 2**30)
        low = SimpleNamespace(total=100 * 2**30, free=2 * 2**30)
        with mock.patch.object(shutil, "disk_usage", return_value=healthy) as usage:
            self.panel.check_disk_alert()
            usage.return_value = low
            self.panel.locked = lambda: True
            self.panel.check_disk_alert()
            self.panel.locked = lambda: False
            usage.side_effect = OSError("unavailable")
            self.panel.check_disk_alert()
        self.assertIsNone(self.panel.disk_alert)

    def test_failed_notification_process_keeps_in_app_reminder(self):
        self.store.add_reminder("Break", 1)
        with mock.patch.object(shutil, "which", return_value="/bin/false"):
            self.panel.check_reminders()
            for _ in range(50):
                if not self.panel.notifications:
                    break
                QTest.qWait(20)
        self.assertFalse(self.panel.notifications)
        self.assertTrue(self.panel.alert.isVisible())
        self.assertIn("notification failed", self.panel.status.text())
        self.assertEqual(len(self.store.due_reminders()), 1)
        self.panel.alert.reject()


class NativeDashboardTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        path = Path(self.folder.name)
        self.patches = [
            mock.patch.object(battery, "DATA", path),
            mock.patch.object(battery, "SETTINGS", path / "settings.json"),
            mock.patch.object(battery, "read", return_value={"percent": 55, "status": "Discharging"}),
            mock.patch.object(native, "Senses"),
            mock.patch.object(QTimer, "singleShot"),
        ]
        for patch in self.patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.native = native.NativeDashboard()
        self.native.senses.temperature.return_value = None
        self.native.dashboard.notify = mock.Mock()
        self.addCleanup(self.native.dashboard.close)
        self.addCleanup(self.native.shutdown)

    def test_completed_focus_counts_once_and_interrupted_focus_does_not(self):
        self.native.start_focus()
        self.native.stop_focus()
        self.assertEqual(self.native.store.summary(0, 10**12)[0], 0)
        self.native.start_focus()
        self.native.session = ("work", "native-focus", time.monotonic() - 1)
        self.native.check_focus()
        self.native.check_focus()
        self.assertEqual(self.native.store.summary(0, 10**12)[0], 1)
        self.assertEqual(self.native.session[0], "break")
        self.assertFalse(self.native.dashboard.battery_button.isEnabled())
        self.assertFalse(self.native.dashboard.screen_sleep_start.isEnabled())

    def test_native_focus_countdown_ticks_in_minutes_and_seconds(self):
        with mock.patch.object(time, "monotonic", return_value=100):
            self.native.start_focus()
        with mock.patch.object(time, "monotonic", return_value=101):
            self.native.check_focus()
        self.assertEqual(self.native.dashboard.focus_countdown.current.text(), "24:59")

    def test_focus_waits_until_unlock_and_drops_inflight_history(self):
        self.native.start_focus()
        self.native.session = ("work", "locked-focus", time.monotonic() - 1)
        previous = self.native.dashboard.sampler
        self.native.set_locked(True)
        self.native.check_focus()
        self.assertEqual(self.native.store.summary(0, 10**12)[0], 0)
        self.assertIsNot(self.native.dashboard.sampler, previous)
        self.native.set_locked(False)
        self.native.check_focus()
        self.assertEqual(self.native.store.summary(0, 10**12)[0], 1)

    def test_native_pet_requires_capability_discovery(self):
        with mock.patch.object(shutil, "which", return_value=None):
            self.native.toggle_pet()
        self.assertIsNone(self.native.overlay)
        self.assertIn("wayland-info", self.native.dashboard.error_alert.text())
        self.native.dashboard.error_alert.close()

    def test_native_pet_probe_start_failure_is_reported(self):
        with mock.patch.object(shutil, "which",
                               return_value=str(Path(self.folder.name) / "missing-wayland-info")):
            self.native.toggle_pet()
            for _ in range(50):
                if self.native.dashboard.error_alert is not None:
                    break
                QTest.qWait(20)
        self.assertIn("Could not check Wayland support", self.native.dashboard.error_alert.text())
        self.assertFalse(self.native.probe_timer.isActive())
        self.assertTrue(self.native.dashboard.native_pet.isEnabled())
        self.native.dashboard.error_alert.close()

    def test_unsupported_compositor_does_not_start_native_pet(self):
        with mock.patch.object(self.native.probe, "readAllStandardOutput", return_value=QByteArray()):
            self.native.probe_finished(0, QProcess.ExitStatus.NormalExit)
        self.assertIsNone(self.native.overlay)
        self.assertIn("does not advertise", self.native.dashboard.error_alert.text())
        self.native.dashboard.error_alert.close()

    def test_native_pet_reports_probe_failure_and_timeout(self):
        with mock.patch.object(self.native.probe, "readAllStandardError",
                               return_value=QByteArray(b"connection failed")):
            self.native.probe_finished(1, QProcess.ExitStatus.NormalExit)
        self.assertIn("connection failed", self.native.dashboard.error_alert.text())
        self.native.dashboard.error_alert.close()
        with mock.patch.object(self.native.probe, "kill") as kill:
            self.native.probe_timeout()
            kill.assert_called_once()
        self.native.probe_finished(0, QProcess.ExitStatus.CrashExit)
        self.assertIn("timed out", self.native.dashboard.error_alert.text())
        self.assertTrue(self.native.dashboard.native_pet.isEnabled())
        self.native.dashboard.error_alert.close()

    def test_native_pet_reports_missing_optional_dependencies(self):
        output = QByteArray(b"interface: 'zwlr_layer_shell_v1', version: 5, name: 10\n")
        with mock.patch.object(self.native.probe, "readAllStandardOutput", return_value=output), \
                mock.patch.dict("sys.modules", {"volt_buddy.wayland.overlay": None}), \
                mock.patch.dict(os.environ, {"QSG_RENDER_LOOP": "basic"}):
            self.native.probe_finished(0, QProcess.ExitStatus.NormalExit)
        self.assertIsNone(self.native.overlay)
        self.assertIn("Could not start", self.native.dashboard.error_alert.text())
        self.native.dashboard.error_alert.close()

    def test_stopping_pet_reopens_hidden_dashboard(self):
        self.native.overlay = mock.Mock()
        self.native.dashboard.hide()
        self.native.pet_closed()
        self.assertIsNone(self.native.overlay)
        self.assertTrue(self.native.dashboard.isVisible())
        self.assertFalse(self.native.dashboard.native_hide.isEnabled())

    def test_shutdown_terminates_running_probe(self):
        with mock.patch.object(self.native.probe, "state", return_value=QProcess.ProcessState.Running), \
                mock.patch.object(self.native.probe, "kill") as kill, \
                mock.patch.object(self.native.probe, "waitForFinished") as wait:
            self.native.shutdown()
        kill.assert_called_once()
        wait.assert_called_once_with(1000)

    def test_native_pet_pauses_for_focus_and_lock(self):
        overlay = mock.Mock()
        self.native.overlay = overlay
        self.native.start_focus()
        overlay.set_paused.assert_called_with(True)
        self.native.stop_focus()
        overlay.set_paused.assert_called_with(False)
        self.native.set_locked(True)
        overlay.set_locked.assert_called_with(True)
        overlay.set_paused.assert_called_with(True)

    def test_native_pet_starts_only_after_supported_probe(self):
        module = SimpleNamespace(NativeOverlay=mock.Mock())
        output = QByteArray(b"interface: 'zwlr_layer_shell_v1', version: 5, name: 10\n")
        with mock.patch.object(self.native.probe, "readAllStandardOutput", return_value=output), \
                mock.patch.dict("sys.modules", {"volt_buddy.wayland.overlay": module}), \
                mock.patch.dict(os.environ, {"QSG_RENDER_LOOP": "basic"}):
            self.native.probe_finished(0, QProcess.ExitStatus.NormalExit)
        module.NativeOverlay.assert_called_once()
        self.assertTrue(self.native.dashboard.native_hide.isEnabled())
        self.assertIs(self.native.overlay, module.NativeOverlay.return_value)


class SamplerTest(unittest.TestCase):
    def test_memory_capacity_is_unavailable_without_proc_data(self):
        with tempfile.TemporaryDirectory() as folder:
            sampler = Sampler(proc=Path(folder))
            self.assertEqual(sampler.memory(), (None, None))
            (Path(folder) / "meminfo").write_text("MemTotal: 1000 kB\nMemAvailable: 400 kB\n")
            self.assertEqual(sampler.memory(), (600 * 1024, 1000 * 1024))

    def test_network_counters_reset_on_interface_change_and_counter_wrap(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            interface = root / "eth0"
            (interface / "statistics").mkdir(parents=True)
            (interface / "operstate").write_text("up")
            rx, tx = interface / "statistics/rx_bytes", interface / "statistics/tx_bytes"
            rx.write_text("100")
            tx.write_text("200")
            sampler = Sampler(network=root)
            with mock.patch.object(sampler, "connection_name", return_value="Home"):
                self.assertEqual(sampler.network_totals(), ("Home", "Interface up", None, None))
                rx.write_text("120")
                tx.write_text("240")
                self.assertEqual(sampler.network_totals(), ("Home", "Interface up", 20, 40))
                rx.write_text("1")
                self.assertEqual(sampler.network_totals(), ("Home", "Interface up", None, None))
                (root / "wlan0" / "statistics").mkdir(parents=True)
                (root / "wlan0" / "operstate").write_text("up")
                self.assertEqual(sampler.network_totals(),
                                 (None, "Multiple active interfaces", None, None))

    def test_network_gap_after_sleep_or_clock_change(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            interface = root / "eth0"
            (interface / "statistics").mkdir(parents=True)
            (interface / "operstate").write_text("up")
            (interface / "statistics/rx_bytes").write_text("100")
            (interface / "statistics/tx_bytes").write_text("200")
            sampler = Sampler(network=root)
            with mock.patch.object(sampler, "connection_name", return_value="Home"), \
                    mock.patch("volt_buddy.dashboard.metrics.time.monotonic", side_effect=[10, 20, 700]), \
                    mock.patch("volt_buddy.dashboard.metrics.time.time", side_effect=[100, 500, 1180]):
                self.assertEqual(sampler.network_totals()[2:], (None, None))
                self.assertEqual(sampler.network_totals()[2:], (None, None))
                self.assertEqual(sampler.network_totals()[2:], (None, None))
