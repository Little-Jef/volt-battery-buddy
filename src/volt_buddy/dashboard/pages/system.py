"""Brightness, the screen sleep timer, disk space and recording system history."""
import logging
import math
import os
import shutil
import sqlite3
import threading
import time
from pathlib import Path

from PyQt6.QtCore import QProcess, Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from volt_buddy.dashboard.data import SAMPLE_PERIOD
from volt_buddy.dashboard.metrics import Sampler
from volt_buddy.power import battery

BACKLIGHTS = Path("/sys/class/backlight")


class SystemPage:
    def system_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 4, 0)
        box.setSpacing(14)
        current_card, current_box = self.card("Right now", "Live readings from this computer.")
        self.current = QLabel("Reading local system information…")
        self.current.setWordWrap(True)
        current_box.addWidget(self.current)
        box.addWidget(current_card)
        brightness_card, brightness_box = self.card(
            "Screen brightness", "Adjust the built-in display backlight.")
        self.brightness_slider = QSlider(Qt.Orientation.Horizontal)
        self.brightness_slider.setRange(1, 100)
        self.brightness_slider.setAccessibleName("Screen brightness")
        self.brightness_slider.setEnabled(False)
        self.brightness_slider.valueChanged.connect(self.queue_brightness)
        brightness_box.addWidget(self.brightness_slider)
        self.brightness_status = QLabel("Screen brightness is unavailable.")
        self.brightness_status.setWordWrap(True)
        brightness_box.addWidget(self.brightness_status)
        box.addWidget(brightness_card)
        sleep_card, sleep_box = self.card(
            "Screen sleep", "Turn off the screen once after a countdown, even if you're active. "
            "Volt must keep running; your computer and programs stay on.")
        self.screen_sleep_minutes = QSpinBox()
        self.screen_sleep_minutes.setRange(1, 720)
        self.screen_sleep_minutes.setValue(30)
        self.screen_sleep_minutes.setSuffix(" minutes")
        self.screen_sleep_minutes.setAccessibleName("Screen sleep countdown in minutes")
        sleep_box.addWidget(self.screen_sleep_minutes)
        self.screen_sleep_status = QLabel("Screen sleep is unavailable on this desktop.")
        self.screen_sleep_status.setWordWrap(True)
        sleep_box.addWidget(self.screen_sleep_status)
        row = QHBoxLayout()
        self.screen_sleep_start = QPushButton("Start screen sleep timer")
        self.screen_sleep_start.setEnabled(False)
        self.screen_sleep_start.clicked.connect(self.start_screen_sleep)
        row.addWidget(self.screen_sleep_start)
        self.screen_sleep_cancel = QPushButton("Cancel screen sleep timer")
        self.screen_sleep_cancel.setEnabled(False)
        self.screen_sleep_cancel.clicked.connect(self.cancel_screen_sleep)
        row.addWidget(self.screen_sleep_cancel)
        sleep_box.addLayout(row)
        box.addWidget(sleep_card)
        history_card, history_box = self.card("Recent history", "A summary of locally recorded samples.")
        self.history = QLabel()
        self.history.setWordWrap(True)
        history_box.addWidget(self.history)
        box.addWidget(history_card)
        self.disk_alerts = QCheckBox(
            "Warn about critically low home disk space",
            checked=self.settings.get("disk_alerts", False))
        self.disk_alerts.toggled.connect(self.set_disk_alerts)
        box.addWidget(self.disk_alerts)
        box.addStretch()
        return page

    def setup_brightness(self):
        self.brightness_command = shutil.which("gdbus")
        if not self.brightness_command:
            self.brightness_status.setText("Screen brightness needs gdbus and systemd-logind.")
            return
        for device in sorted(BACKLIGHTS.glob("*")):
            try:
                maximum = int((device / "max_brightness").read_text().strip())
                current = int((device / "brightness").read_text().strip())
                if maximum <= 0 or not 0 <= current <= maximum:
                    continue
            except (OSError, ValueError):
                continue
            self.backlight, self.backlight_max = device, maximum
            self.brightness_slider.setEnabled(True)
            self.refresh_brightness()
            return
        self.brightness_status.setText("No readable built-in display backlight was found.")

    def refresh_brightness(self):
        if (self.backlight is None or self.brightness_pending is not None
                or self.brightness_timer.isActive()
                or self.brightness_process.state() != QProcess.ProcessState.NotRunning
                or self.brightness_slider.isSliderDown()):
            return
        try:
            current = int((self.backlight / "brightness").read_text().strip())
            if not 0 <= current <= self.backlight_max:
                raise ValueError("invalid brightness reading")
        except (OSError, ValueError) as error:
            self.brightness_slider.setEnabled(False)
            self.brightness_status.setText(f"Could not read screen brightness: {error}")
            return
        self.brightness_slider.blockSignals(True)
        self.brightness_slider.setValue(max(1, round(current * 100 / self.backlight_max)))
        self.brightness_slider.blockSignals(False)
        self.brightness_slider.setEnabled(True)
        self.brightness_status.setText(f"Brightness: {round(current * 100 / self.backlight_max)}%")

    def queue_brightness(self, value):
        self.brightness_pending = value
        self.brightness_status.setText(f"Brightness: {value}% (applying)")
        self.brightness_timer.start(150)

    def apply_brightness(self):
        if (self.brightness_pending is None or self.backlight is None
                or self.brightness_process.state() != QProcess.ProcessState.NotRunning):
            return
        self.brightness_timer.stop()
        value, self.brightness_pending = self.brightness_pending, None
        raw = max(1, round(value * self.backlight_max / 100))
        self.brightness_timeout.start(5000)
        self.brightness_process.start(self.brightness_command, [
            "call", "--system", "--dest", "org.freedesktop.login1",
            "--object-path", "/org/freedesktop/login1/session/self",
            "--method", "org.freedesktop.login1.Session.SetBrightness",
            "backlight", self.backlight.name, f"uint32 {raw}"])

    def brightness_finished(self, code, status):
        self.brightness_timeout.stop()
        if self.closing.is_set():
            return
        if code or status != QProcess.ExitStatus.NormalExit:
            detail = bytes(self.brightness_process.readAllStandardError()).decode(errors="replace").strip()
            self.brightness_pending = None
            self.brightness_timer.stop()
            self.refresh_brightness()
            self.report_error("Could not change screen brightness: "
                              f"{detail or 'request failed or timed out'}")
            return
        if self.brightness_pending is not None:
            self.apply_brightness()
        else:
            self.refresh_brightness()

    def brightness_process_error(self, error):
        if not self.closing.is_set() and error == QProcess.ProcessError.FailedToStart:
            self.brightness_timeout.stop()
            self.brightness_pending = None
            self.brightness_timer.stop()
            self.refresh_brightness()
            self.report_error(f"Could not start brightness control: {self.brightness_process.errorString()}")

    def set_screen_sleep_action(self, action):
        self.screen_sleep_action = action
        self.screen_sleep_start.setEnabled(action is not None)
        self.screen_sleep_status.setText(
            "Screen sleep timer: stopped" if action is not None
            else "Screen sleep is unavailable on this desktop; use your desktop's power settings.")

    def start_screen_sleep(self):
        if self.screen_sleep_action is None:
            return
        self.screen_sleep_deadline = time.monotonic() + self.screen_sleep_minutes.value() * 60
        self.screen_sleep_cancel.setEnabled(True)
        self.screen_sleep_timer.start(1000)
        self.update_screen_sleep()

    def cancel_screen_sleep(self):
        self.screen_sleep_timer.stop()
        self.screen_sleep_deadline = None
        self.screen_sleep_cancel.setEnabled(False)
        self.screen_sleep_status.setText("Screen sleep timer: stopped")

    def update_screen_sleep(self):
        if self.screen_sleep_deadline is None:
            return
        remaining = math.ceil(self.screen_sleep_deadline - time.monotonic())
        if remaining > 0:
            minutes, seconds = divmod(remaining, 60)
            self.screen_sleep_status.setText(f"Screen sleeps in {minutes}:{seconds:02d}")
            return
        self.screen_sleep_timer.stop()
        self.screen_sleep_deadline = None
        self.screen_sleep_cancel.setEnabled(False)
        if self.screen_sleep_action():
            self.screen_sleep_status.setText("Screen sleep timer: complete")
        else:
            self.screen_sleep_status.setText("Screen sleep failed.")
            self.report_error("Volt could not turn off the screen on this desktop.")

    def set_disk_alerts(self, enabled):
        previous = self.settings.get("disk_alerts", False)
        self.settings["disk_alerts"] = enabled
        try:
            battery.save_settings(self.settings)
        except OSError as error:
            self.settings["disk_alerts"] = previous
            self.disk_alerts.blockSignals(True)
            self.disk_alerts.setChecked(previous)
            self.disk_alerts.blockSignals(False)
            self.status.setText(f"Could not save the disk alert setting: {error}")
            return
        if enabled:
            self.check_disk_alert()

    def check_disk_alert(self):
        if (self.closing.is_set() or not self.settings.get("disk_alerts", False)
                or self.settings.get("quiet", False) or self.locked() or self.disk_alert is not None):
            return
        now = time.monotonic()
        if self.last_disk_alert is not None and now - self.last_disk_alert < 3600:
            return
        try:
            disk = shutil.disk_usage(os.path.expanduser("~"))
        except OSError as error:
            logging.warning("Could not check home disk space: %s", error)
            return
        if disk.total <= 0 or disk.free > 5 * 2**30 or disk.free / disk.total >= 0.05:
            return
        self.last_disk_alert = now
        alert = QMessageBox(QMessageBox.Icon.Warning, "Volt disk space warning",
                            f"Your home filesystem has {self.value(disk.free, ' GiB', 2**30)} "
                            "free (less than 5%). Consider freeing space.")
        self.disk_alert = alert

        def closed(_result):
            self.disk_alert = None
            alert.deleteLater()

        alert.finished.connect(closed)
        alert.open()

    def reset_sampling(self):
        self.sampler = Sampler()

    def sample(self):
        if self.closing.is_set():
            return
        try:
            self.store.prune()
        except sqlite3.Error as error:
            self.sample_timer.stop()
            self.report_error(f"System history cleanup stopped: {error}")
            return
        if not self.settings.get("record_history", False) or self.locked():
            self.sampler = Sampler()
            return
        if self.sampling:
            return
        self.sampling = True
        sampler, info = self.sampler, dict(self.battery_info())

        def read():
            try:
                values = sampler.read(self.thermometer, info)
            except (OSError, ValueError) as error:
                values = error
            if not self.closing.is_set():
                try:
                    self.sample_ready.emit((sampler, values))
                except RuntimeError as error:
                    logging.warning("Could not deliver a system sample: %s", error)

        threading.Thread(target=read, daemon=True).start()

    def save_sample(self, result):
        self.sampling = False
        if self.closing.is_set():
            return
        sampler, values = result
        if sampler is not self.sampler or not self.settings.get("record_history", False) or self.locked():
            return
        if isinstance(values, (OSError, ValueError)):
            self.sample_timer.stop()
            self.report_error(f"System history stopped: {values}")
            return
        try:
            values = dict(values)
            values.pop("memory_total")
            values.pop("disk_total")
            timestamp = int(time.time() // SAMPLE_PERIOD) * SAMPLE_PERIOD
            self.store.save_sample(timestamp, **values)
        except sqlite3.Error as error:
            self.sample_timer.stop()
            self.report_error(f"System history stopped: {error}")
