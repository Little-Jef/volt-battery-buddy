"""What's recorded, and deleting or exporting it."""
import csv
import os
import sqlite3
import time

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QFileDialog, QLabel, QMessageBox, QPushButton, QVBoxLayout,
                             QWidget)

from volt_buddy.dashboard.data import RETENTION
from volt_buddy.power import battery


class PrivacyPage:
    def privacy_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 4, 0)
        frame, content = self.card(
            "Local history", "System and network history stays on this computer and is pruned "
            "after 30 days while Volt runs. It can include connection names. Battery health "
            "readings are stored separately and do not expire automatically. "
            "Volt does not track apps or websites.")
        self.recording = QCheckBox("Record system and network history",
                                   checked=self.settings.get("record_history", True))
        self.recording.toggled.connect(self.set_recording)
        content.addWidget(self.recording)
        clear = QPushButton("Delete system and network history")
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

    def set_recording(self, enabled):
        previous = self.settings.get("record_history", True)
        self.settings["record_history"] = enabled
        try:
            battery.save_settings(self.settings)
        except OSError as error:
            self.settings["record_history"] = previous
            self.recording.blockSignals(True)
            self.recording.setChecked(previous)
            self.recording.blockSignals(False)
            self.status.setText(f"Could not save the history setting: {error}")
            return
        self.reset_sampling()
        self.status.setText("History recording is on." if enabled else "History recording is paused.")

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
