"""Planning reminders, and showing them when they're due."""
import shutil
import sqlite3
import time

from PyQt6.QtCore import QDateTime, QProcess, Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QDateTimeEdit,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from volt_buddy.power import battery


class RemindersPage:
    def reminder_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 4, 0)
        frame, content = self.card("Your reminders", "Volt alerts you while running. "
                                   "Reminders missed while he is closed appear when he starts again.")
        self.reminder_notifications = QCheckBox(
            "Also send desktop notifications", checked=self.settings.get("reminder_notifications", True))
        self.reminder_notifications.toggled.connect(self.set_reminder_notifications)
        content.addWidget(self.reminder_notifications)
        self.reminder_list = QListWidget(objectName="dataList")
        self.reminder_list.setMinimumHeight(160)
        self.reminder_list.currentItemChanged.connect(self.load_reminder)
        content.addWidget(self.reminder_list)
        self.reminder_text = QLineEdit(placeholderText="Reminder")
        self.reminder_text.setMaxLength(200)
        content.addWidget(self.reminder_text)
        self.reminder_time = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.reminder_time.setCalendarPopup(True)
        self.reminder_time.setDisplayFormat("yyyy-MM-dd HH:mm")
        content.addWidget(self.reminder_time)
        row = QHBoxLayout()
        for label, action in (("Add", self.add_reminder), ("Save edit", self.edit_reminder),
                              ("Delete", self.delete_reminder)):
            button = QPushButton(label)
            if label == "Add":
                button.setObjectName("primary")
            button.clicked.connect(action)
            row.addWidget(button)
        content.addLayout(row)
        box.addWidget(frame, 1)
        return page

    def load_reminder(self, current, _previous):
        if current:
            text, due = current.data(Qt.ItemDataRole.UserRole + 1)
            self.reminder_text.setText(text)
            self.reminder_time.setDateTime(QDateTime.fromSecsSinceEpoch(int(due)))

    def add_reminder(self):
        self.perform(lambda: self.store.add_reminder(
            self.reminder_text.text(), self.reminder_time.dateTime().toSecsSinceEpoch()))

    def edit_reminder(self):
        reminder = self.selected(self.reminder_list)
        if reminder is not None:
            self.perform(lambda: self.store.edit_reminder(
                reminder, self.reminder_text.text(), self.reminder_time.dateTime().toSecsSinceEpoch()))

    def delete_reminder(self):
        reminder = self.selected(self.reminder_list)
        if reminder is not None:
            self.perform(lambda: self.store.delete_reminder(reminder))

    def set_reminder_notifications(self, enabled):
        previous = self.settings.get("reminder_notifications", True)
        self.settings["reminder_notifications"] = enabled
        try:
            battery.save_settings(self.settings)
        except OSError as error:
            self.settings["reminder_notifications"] = previous
            self.reminder_notifications.blockSignals(True)
            self.reminder_notifications.setChecked(previous)
            self.reminder_notifications.blockSignals(False)
            self.status.setText(f"Could not save the notification setting: {error}")

    def check_reminders(self):
        if self.closing.is_set() or self.alert is not None or self.locked():
            return
        try:
            reminders = self.store.due_reminders()
        except sqlite3.Error as error:
            self.reminder_timer.stop()
            self.report_error(f"Reminders stopped: {error}")
            return
        if not reminders:
            return
        reminder, text, _due = reminders[0]
        self.notify(text)
        alert = QMessageBox(QMessageBox.Icon.Information, "Volt reminder", text, parent=self)
        done = alert.addButton("Done", QMessageBox.ButtonRole.AcceptRole)
        snooze = alert.addButton("Snooze 10 minutes", QMessageBox.ButtonRole.ActionRole)
        later = alert.addButton("Later", QMessageBox.ButtonRole.RejectRole)
        alert.setEscapeButton(later)
        self.alert = alert

        def finish(button):
            try:
                if button is done:
                    self.store.mark_delivered(reminder)
                elif button is snooze:
                    self.store.snooze(reminder, time.time() + 600)
                self.refresh()
            except sqlite3.Error as error:
                self.report_error(f"Could not update reminder: {error}")
            self.alert = None
            alert.deleteLater()

        alert.buttonClicked.connect(finish)
        def rejected():
            self.alert = None
            alert.deleteLater()

        alert.rejected.connect(rejected)
        alert.open()

    def notify(self, text, title="Reminder"):
        if not self.settings.get("reminder_notifications", True):
            return
        command = shutil.which("notify-send")
        if not command:
            self.status.setText("Desktop notifications are unavailable; check Volt's window.")
            return
        process = QProcess(self)
        self.notifications.add(process)

        def ended(code, _status):
            if code:
                self.status.setText("Desktop notification failed; see Volt's window.")
            self.notifications.discard(process)
            process.deleteLater()

        def failed(error):
            if error == QProcess.ProcessError.FailedToStart:
                self.status.setText("Could not start desktop notifications; see Volt's window.")
                self.notifications.discard(process)
                process.deleteLater()

        process.finished.connect(ended)
        process.errorOccurred.connect(failed)
        process.start(command, ["--app-name=Volt", "--", title, text])
