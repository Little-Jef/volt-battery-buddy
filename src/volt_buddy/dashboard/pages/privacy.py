"""What's recorded, and deleting or exporting it."""
import csv
import os
import sqlite3
import time

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QCheckBox, QFileDialog, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from volt_buddy.dashboard.data import RETENTION
from volt_buddy.power import battery


class PrivacyPage:
    def privacy_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 4, 0)
        frame, content = self.card(
            "Local history", "Everything stays on this computer. System history is off until you "
            "turn it on, includes the names of your networks, and is kept for up to 30 days. "
            "Battery health is one reading a day, kept until you delete it. "
            "Volt does not track apps or websites.")
        self.recording = QCheckBox("Record system and network history",
                                   checked=self.settings.get("record_history", False))
        self.recording.toggled.connect(self.set_recording)
        content.addWidget(self.recording)
        self.health_recording = QCheckBox("Record battery health once a day",
                                          checked=self.settings.get("record_health", True))
        self.health_recording.toggled.connect(self.set_health_recording)
        content.addWidget(self.health_recording)
        clear = QPushButton("Delete system and battery health history")
        clear.clicked.connect(self.confirm_clear)
        content.addWidget(clear, alignment=Qt.AlignmentFlag.AlignLeft)
        export = QPushButton("Export recorded system history as CSV")
        export.clicked.connect(self.export_history)
        content.addWidget(export, alignment=Qt.AlignmentFlag.AlignLeft)
        kept = QLabel("Tasks, reminders, settings, and character memories are kept.", objectName="muted")
        kept.setWordWrap(True)
        content.addWidget(kept)
        box.addWidget(frame)
        box.addStretch()
        return page

    def save_choice(self, name, tick, before, now):
        """Save a tick box, or put it back and return False if that didn't work."""
        self.settings[name] = now
        try:
            battery.save_settings(self.settings)
        except OSError as error:
            self.settings[name] = before
            tick.blockSignals(True)
            tick.setChecked(before)
            tick.blockSignals(False)
            self.status.setText(f"Could not save the history setting: {error}")
            return False
        return True

    def set_recording(self, enabled):
        before = self.settings.get("record_history", False)
        if self.save_choice("record_history", self.recording, before, enabled):
            self.reset_sampling()
            self.status.setText("System history is on." if enabled else "System history is off.")
            self.refresh_system()

    def set_health_recording(self, enabled):
        before = self.settings.get("record_health", True)
        if self.save_choice("record_health", self.health_recording, before, enabled):
            self.status.setText("Battery health recording is on." if enabled
                                else "Battery health recording is off.")

    def confirm_clear(self):
        if QMessageBox.question(self, "Delete history", "Delete Volt's system, network and battery "
                                "health history? Tasks and reminders will remain. UPower's system "
                                "history is managed separately.") == QMessageBox.StandardButton.Yes:
            self.perform(self.clear_history)

    def clear_history(self):
        self.reset_sampling()
        self.store.clear_history()
        battery.HEALTH_LOG.unlink(missing_ok=True)

    def export_history(self):
        path, _selected = QFileDialog.getSaveFileName(
            self, "Export system history (includes network names)", "volt-history.csv", "CSV files (*.csv)")
        if not path:
            return
        try:
            rows = self.store.samples(time.time() - RETENTION)
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            with os.fdopen(descriptor, "w", newline="", encoding="utf-8") as file:
                os.fchmod(file.fileno(), 0o600)
                writer = csv.writer(file)
                writer.writerow(("timestamp_utc_seconds", "cpu_percent", "memory_bytes", "temperature_c",
                                 "disk_free_bytes", "connection_name", "received_bytes",
                                 "sent_bytes", "battery_percent", "interface_status"))
                writer.writerows(rows)
        except (OSError, sqlite3.Error) as error:
            self.status.setText(f"Could not export history: {error}")
            return
        self.status.setText("History exported. The file may contain network names.")
