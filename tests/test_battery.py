"""The battery on his sign and panel, and charging past the limit."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtTest import QTest
from support import VoltCase  # first, as it finds Volt's code

from volt_buddy import buddy
from volt_buddy.dashboard.chart import Chart
from volt_buddy.dashboard.pages import settings
from volt_buddy.dashboard.pages.battery import system_python
from volt_buddy.power import battery


class ChartTest(unittest.TestCase):
    def test_health_line_includes_values_outside_the_default_range(self):
        chart = Chart()
        chart.resize(400, 180)
        points = [(0, 110), (50, 40), (100, 105)]
        chart.show_data([points], 0, 100, low=50)
        self.assertEqual((chart.low, chart.high), (40, 110))
        image = QImage(chart.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        chart.paint_line(painter, chart.plot())
        painter.end()
        for point in points:
            with self.subTest(point=point):
                position = chart.spot(*point)
                self.assertTrue(chart.plot().contains(position))
                self.assertGreater(image.pixelColor(round(position.x()), round(position.y())).alpha(), 0)

    def test_line_preserves_gaps_and_clips_at_the_plot_boundary(self):
        chart = Chart()
        chart.resize(400, 180)
        chart.show_data([[(-10, 70), (25, 70)], [(75, 70), (110, 70)]], 0, 100)
        self.assertEqual((chart.low, chart.high), (0, 100))
        image = QImage(chart.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        chart.paint_line(painter, chart.plot())
        painter.end()
        y = round(chart.spot(0, 70).y())
        self.assertGreater(image.pixelColor(round(chart.spot(10, 70).x()), y).alpha(), 0)
        self.assertEqual(image.pixelColor(round(chart.spot(50, 70).x()), y).alpha(), 0)
        self.assertGreater(image.pixelColor(round(chart.spot(90, 70).x()), y).alpha(), 0)
        self.assertEqual(image.pixelColor(round(chart.plot().left()) - 6, y).alpha(), 0)
        self.assertEqual(image.pixelColor(round(chart.plot().right()) + 6, y).alpha(), 0)

    def test_recorded_history_fills_plot_for_different_time_spans_and_widths(self):
        for width, start, end in ((400, 20, 80), (900, 49.9, 50.1)):
            with self.subTest(width=width, start=start, end=end):
                chart = Chart()
                chart.resize(width, 180)
                chart.show_data([[(start, 70), (end, 70)]], 0, 100)
                self.assertAlmostEqual(chart.spot(start, 70).x(), chart.plot().left())
                self.assertAlmostEqual(chart.spot(end, 70).x(), chart.plot().right())
                image = QImage(chart.size(), QImage.Format.Format_ARGB32_Premultiplied)
                image.fill(Qt.GlobalColor.transparent)
                painter = QPainter(image)
                chart.paint_line(painter, chart.plot())
                painter.end()
                y = round(chart.spot(start, 70).y())
                self.assertGreater(image.pixelColor(round(chart.plot().left()), y).alpha(), 0)
                self.assertGreater(image.pixelColor(round(chart.plot().center().x()), y).alpha(), 0)
                self.assertGreater(image.pixelColor(round(chart.plot().right()), y).alpha(), 0)

    def test_animation_reveals_the_fitted_line_from_left_to_right(self):
        chart = Chart()
        chart.resize(400, 180)
        chart.show_data([[(20, 70), (80, 70)]], 0, 100)
        chart.drawn = 0.5
        image = QImage(chart.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        chart.paint_line(painter, chart.plot())
        painter.end()
        y = round(chart.spot(20, 70).y())
        self.assertGreater(image.pixelColor(round(chart.spot(35, 70).x()), y).alpha(), 0)
        self.assertEqual(image.pixelColor(round(chart.spot(65, 70).x()), y).alpha(), 0)

    def test_smooth_line_does_not_overshoot_recorded_values(self):
        spots = [QPointF(0, 70), QPointF(20, 90), QPointF(50, 20),
                 QPointF(55, 80), QPointF(100, 70)]
        path = Chart.smooth_path(spots)
        for i in range(1001):
            point = path.pointAtPercent(i / 1000)
            for left, right in zip(spots, spots[1:]):
                if left.x() <= point.x() <= right.x():
                    self.assertGreaterEqual(point.y(), min(left.y(), right.y()) - 0.001)
                    self.assertLessEqual(point.y(), max(left.y(), right.y()) + 0.001)
                    break
            else:
                self.fail(f"Point outside recorded time range: {point}")

    def test_gap_is_shaded_and_does_not_show_a_nearest_reading(self):
        chart = Chart()
        chart.resize(400, 180)
        chart.show_data([[(0, 70), (25, 70)], [(75, 70), (100, 70)]], 0, 100)
        image = QImage(chart.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        chart.paint_gaps(painter, chart.plot())
        painter.end()
        y = round(chart.plot().center().y())
        self.assertEqual(image.pixelColor(round(chart.spot(10, 70).x()), y).alpha(), 0)
        self.assertGreater(image.pixelColor(round(chart.spot(50, 70).x()), y).alpha(), 0)
        self.assertEqual(image.pixelColor(round(chart.spot(90, 70).x()), y).alpha(), 0)
        chart.mouseMoveEvent(mock.Mock(position=lambda: chart.spot(50, 70)))
        self.assertIsNone(chart.hover)
        chart.mouseMoveEvent(mock.Mock(position=lambda: chart.spot(25, 70)))
        self.assertEqual(chart.hover, (25, 70))

    def test_only_isolated_readings_have_permanent_markers(self):
        chart = Chart()
        chart.resize(400, 180)
        chart.show_data([[(0, 70), (25, 70)], [(75, 70)]], 0, 100)
        image = QImage(chart.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        chart.paint_line(painter, chart.plot())
        painter.end()
        y = round(chart.spot(0, 70).y())
        self.assertEqual(image.pixelColor(round(chart.spot(25, 70).x()), y - 2).alpha(), 0)
        self.assertGreater(image.pixelColor(round(chart.spot(75, 70).x()), y - 2).alpha(), 0)

    def test_empty_and_single_point_history(self):
        chart = Chart()
        chart.resize(400, 180)
        chart.show_data([[]], 0, 100)
        self.assertEqual((chart.segments, chart.start, chart.end), ([], 0, 100))
        chart.show_data([[(50, 70)]], 0, 100)
        self.assertEqual(chart.spot(50, 70).x(), chart.plot().left())
        image = QImage(chart.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        chart.paint_line(painter, chart.plot())
        painter.end()
        self.assertGreater(image.pixelColor(round(chart.plot().left()),
                                            round(chart.spot(50, 70).y())).alpha(), 0)


class BatteryTest(VoltCase):
    def test_installed_package_uses_its_console_launcher(self):
        folder = Path(tempfile.mkdtemp())
        with mock.patch.object(settings, "HERE", folder), \
                mock.patch.object(settings.sysconfig, "get_path", return_value=str(folder / "bin")), \
                mock.patch.object(sys, "argv", [str(folder / "bin/volt-desktop-buddy")]):
            launcher = folder / "bin/volt-desktop-buddy"
            launcher.parent.mkdir()
            launcher.touch()
            self.assertEqual(settings.launcher(), launcher)

    def test_an_old_login_entry_is_repaired_but_a_good_one_is_left_alone(self):
        here = settings.launcher()
        other = settings.AUTOSTART.with_name("another copy")
        other.touch()
        for name, command, old in (("Battery Buddy", here, True),
                                   ("Volt Desktop Buddy", "/gone/start.sh", True),
                                   ("Volt Desktop Buddy", other, False)):
            with self.subTest(name=name, command=command):
                settings.AUTOSTART.write_text(f'[Desktop Entry]\nName={name}\nExec="{command}"\n')
                self.assertEqual(settings.login_entry_is_old(), old)
                self.volt.dashboard.settings_page()
                self.assertIn(f'Exec="{here if old else command}"', settings.AUTOSTART.read_text())
                self.assertIn("Name=Volt Desktop Buddy", settings.AUTOSTART.read_text())
        settings.AUTOSTART.unlink()
        self.assertFalse(settings.login_entry_is_old())  # it's off, and stays off

    def test_the_admin_helper_never_runs_a_virtual_environments_python(self):
        with mock.patch.object(sys, "executable", "/home/someone/venv/bin/python3"):
            self.assertNotIn("venv", system_python())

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

    def test_appearance_switches_hide_cable_sign_and_percentage(self):
        self.volt.message_until = 0
        self.volt.dashboard.show_cable.setChecked(False)
        self.volt.dashboard.show_sign.setChecked(False)
        self.volt.dashboard.show_percent.setChecked(False)
        self.assertFalse(self.volt.rig.show_cable)
        self.assertFalse(self.volt.rig.show_sign)
        self.assertFalse(self.volt.rig.show_percent)
        self.assertNotIn("60%", self.volt.sign_text())
        self.assertFalse(self.volt.rig.show_sign)

        self.volt.dashboard.show_cable.setChecked(True)
        self.volt.dashboard.show_sign.setChecked(True)
        self.volt.dashboard.show_percent.setChecked(True)
        self.assertTrue(self.volt.rig.show_cable)
        self.assertTrue(self.volt.rig.show_sign)
        self.assertTrue(self.volt.rig.show_percent)
        self.assertIn("60%", self.volt.sign_text())

    def test_battery_visuals_are_off_by_default_and_can_be_enabled(self):
        self.assertEqual(self.default_battery_visuals, (False,) * 6)
        self.assertEqual((self.volt.settings["show_sign"], self.volt.settings["show_percent"],
                          self.volt.settings["show_cable"]), (True,) * 3)

    def test_belly_pat_when_the_limit_is_reached(self):
        self.battery.update(plugged=True, status="Charging", percent=79)
        self.run_for(5)
        self.battery.update(status="Not charging", percent=80)
        self.assertTrue({"So full!", "belly"} <= self.signs_during(6))

    def test_panel_opens_counts_up_and_only_works_while_open(self):
        self.run_for(2)
        p = self.volt.dashboard
        self.volt.toggle_dashboard()
        self.assertTrue(self.volt.dashboard.isVisible())
        p.show_page("Battery")
        for _ in range(50):  # it counts up in real time, which takes longer on a busy computer
            if p.values["percent"].text() == "60%" and p.values["hours"].text() == "3h 00m":
                break
            QTest.qWait(100)
        self.assertEqual(p.values["percent"].text(), "60%")
        self.assertEqual(p.values["hours"].text(), "3h 00m")
        self.assertFalse(p.gauge_timer.isActive())
        p.show_page("Computer")
        QTest.qWait(900)
        self.assertTrue(p.gauge_timer.isActive())
        self.assertIsNotNone(p.gauges["cpu"].value)
        p.hide()
        QTest.qWait(400)
        self.assertFalse(p.gauge_timer.isActive() or self.volt.dashboard.isVisible())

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
        self.volt.dashboard.refresh_battery(self.volt.info)
        self.assertIn("isn't working", self.volt.dashboard.note.text())
        self.volt.message_until = 0
        self.run_for(30)
        self.assertLess(self.volt.message_until, self.volt.clock)  # doesn't nag
        self.battery.update(status="Not charging")
        self.run_for(6)
        self.volt.dashboard.refresh_battery(self.volt.info)
        self.assertNotIn("isn't working", self.volt.dashboard.note.text())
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
        volt.toggle_dashboard()
        QTest.qWait(700)
        self.assertEqual(volt.dashboard.values["health"].text(), "--")
        self.assertIn("doesn't offer", volt.dashboard.note.text())
        self.assertTrue(volt.dashboard.tip.isHidden())
        self.assertFalse(self.volt.dashboard.tip.isHidden())
        self.assertEqual(volt.dashboard.mode_buttons, {})
        self.assertNotIn("belly", volt.queue)

    def test_battery_health_is_recorded_separately_from_system_history(self):
        self.assertFalse(self.volt.settings.get("record_history", False))
        for wanted in (True, False):
            with self.subTest(wanted=wanted), mock.patch.object(battery, "log_health") as log:
                self.volt.dashboard.health_recording.setChecked(wanted)
                self.volt.next_log = 0
                self.volt.sense()
                self.assertEqual(log.called, wanted)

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

    def test_wont_quit_while_changing_the_limit(self):
        self.volt.dashboard.job = object()
        self.volt.leave()
        self.assertEqual(self.volt.message[0], "One moment")
        self.volt.dashboard.job = None


if __name__ == "__main__":
    unittest.main()
