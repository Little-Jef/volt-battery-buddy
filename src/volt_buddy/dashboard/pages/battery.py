"""The battery's charge, health and history, and setting the charge limit."""
import re
import shutil
import sys
import time
from pathlib import Path

from PyQt6.QtCore import QProcess
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from volt_buddy.dashboard.chart import Chart
from volt_buddy.dashboard.readings import Number
from volt_buddy.dashboard.widgets import Choice
from volt_buddy.power import battery, battery_limit

LIMIT_SCRIPT = Path(battery_limit.__file__).resolve()
INSTALLED = Path("/usr/local/lib/volt/battery_limit.py")  # the startup service's own copy
LIMIT_NAMES = {"100": "100%", "80": "80%", "70": "70%", "auto": "Auto",
               "standard": "Standard", "long_life": "Long Life"}
RANGES = [(6 * 3600, "6h"), (24 * 3600, "24h"), (7 * 86400, "7d"), (None, "Health")]


def system_python():
    """The Python to run as root: never a virtual environment's, which its owner could change."""
    return shutil.which("python3", path="/usr/bin:/usr/local/bin") or str(Path(sys.executable).resolve())


class BatteryPage:
    def battery_page(self):
        page, box = self.controls_page()
        self.job = None    # the limit script, while it's running
        self.info = None
        self.past = False  # charging beyond the limit
        self.range = RANGES[0][0]
        row = QHBoxLayout()
        self.values, self.names = {}, {}
        for key, name, write in (("percent", "Charge", lambda v: f"{v:.0f}%"),
                                 ("health", "Health", lambda v: f"{v:.0f}%"),
                                 ("watts", "Power", lambda v: f"{v:.1f} W"),
                                 ("hours", "Time left", battery.format_hours)):
            column = QVBoxLayout()
            column.setSpacing(2)
            self.names[key] = QLabel(name, objectName="dim")
            self.values[key] = Number(write)
            column.addWidget(self.names[key])
            column.addWidget(self.values[key])
            row.addLayout(column, 1)
        box.addLayout(row)
        self.story = QLabel(" ", objectName="dim")
        self.story.setWordWrap(True)
        box.addWidget(self.story)

        limits = [(name, LIMIT_NAMES[name]) for name in battery_limit.options()]
        lenovo = battery_limit.method() == "lenovo"
        heading = QLabel("Charge mode" if lenovo else "Stop charging at")
        box.addWidget(heading)
        if lenovo:
            tip = ("Long Life uses a firmware-defined charging mode."
                   if "long_life" in battery_limit.options()
                   else "Only the Standard charge mode is available.")
        else:
            tip = "Plugged in a lot? Stopping at 80% helps your battery last longer."
        self.tip = QLabel(tip, objectName="dim")
        self.tip.setWordWrap(True)
        box.addWidget(self.tip)
        self.limits = Choice(self, limits, None, self.run_helper)
        self.mode_buttons = self.limits.buttons
        self.check = QPushButton("Check now")
        self.check.clicked.connect(lambda: self.run_helper("status"))
        self.limits.addWidget(self.check)
        box.addLayout(self.limits)
        self.note = QLabel("", objectName="dim")
        self.note.setWordWrap(True)
        box.addWidget(self.note)
        self.can_limit = bool(limits)
        heading.setVisible(self.can_limit)
        self.tip.setVisible(self.can_limit)
        self.check.setVisible(self.can_limit)

        row = QHBoxLayout()
        row.addWidget(QLabel("Battery trend"))
        row.addStretch()
        self.ranges = Choice(self, RANGES, self.range, self.pick_range)
        row.addLayout(self.ranges)
        box.addLayout(row)
        self.chart = Chart()
        box.addWidget(self.chart, 1)
        self.show_mode()
        return page

    def show_mode(self, message=None):
        self.limits.select(self.settings.get("limit"))
        checked = self.settings.get("limit_checked")
        if not self.can_limit:
            message = "This laptop doesn't offer a charge limit that Volt knows how to set."
        if self.past and not message:
            message = (f"Still charging above {self.settings.get('limit')}%, so the limit isn't "
                       "working. Press it again to set it.")
        self.note.setText(message or (f"Last confirmed {checked}." if checked else
                                      "Press Check now to read the current limit."))

    def run_helper(self, command):
        """Run the limit script as admin. The system shows its own password window."""
        if self.job:
            return
        self.show_mode("Waiting for your password...")
        self.set_busy(True)
        self.job = QProcess(self)
        self.job.finished.connect(self.helper_done)
        self.job.errorOccurred.connect(self.helper_failed)
        script = str(INSTALLED if INSTALLED.exists() else LIMIT_SCRIPT)
        line = ["pkexec", system_python(), "-I", script, command]
        if command == "status" and battery_limit.method() in ("standard", "lenovo"):
            line = [sys.executable, "-I", str(LIMIT_SCRIPT), command]
        self.job.start(line[0], line[1:])

    def set_busy(self, busy):
        for button in [*self.mode_buttons.values(), self.check]:
            button.setEnabled(not busy)

    def helper_failed(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.job = None
            self.set_busy(False)
            self.show_mode("Could not start pkexec, so nothing was changed.")
            self.helper_ended.emit(False)

    def helper_done(self, code, _status):
        out = bytes(self.job.readAllStandardOutput()).decode()
        err = bytes(self.job.readAllStandardError()).decode().strip()
        self.job = None
        self.set_busy(False)
        found = re.search(r"Charge limit: (\d+|Auto)", out)
        mode = re.search(r"Charge mode: ([A-Za-z_]+)", out)
        if code == 0 and (found or mode):
            self.settings["limit"] = found[1].lower() if found else mode[1].lower()
            self.settings["limit_checked"] = time.strftime("%b %d at %H:%M")
            battery.save_settings(self.settings)
            self.show_mode()
            if mode and self.settings["limit"] not in battery_limit.options():
                self.note.setText(f"Current firmware charge mode: {mode[1]}.")
            self.refresh_chart()
            if self.info:
                self.refresh_battery(self.info)
            self.limit_changed.emit(self.settings["limit"])
        elif code in (126, 127):
            self.show_mode("Password window was cancelled, so nothing was changed.")
        else:
            last = err.splitlines()[-1] if err else "unknown error"
            self.show_mode(f"Problem: {last}. Press Check now to see the current limit.")
        self.helper_ended.emit(bool(code == 0 and (found or mode)))

    def refresh_battery(self, info):
        changed = (self.info is None or (self.info["plugged"], self.info["status"])
                   != (info["plugged"], info["status"]))
        self.info = info
        past = battery.past_limit(info, self.settings.get("limit"))
        if past != self.past:
            self.past = past
            if not self.job:
                self.show_mode()
        goal, hours = battery.time_left(info, self.settings.get("limit"))
        self.names["hours"].setText(f"Time {goal}")
        for key, number in self.values.items():
            number.show_value(hours if key == "hours" else info[key])
        if changed and self.range is not None:
            self.story.setText(battery.story(info, self.settings.get("limit")))

    def pick_range(self, seconds):
        self.range = seconds
        self.refresh_chart()
        self.chart.replay()

    def refresh_chart(self):
        seconds, now = self.range, time.time()
        if seconds is None:
            points = battery.health_history()
            start = min([p[0] for p in points] + [now - 30 * 86400])
            self.chart.show_data([points] if points else [], start, now, low=50)
            self.story.setText(battery.health_story())
            return
        try:
            segments = battery.charge_history(seconds)
        except Exception:
            segments = []
        segments = [s for s in ([p for p in seg if p[0] >= now - seconds] for seg in segments) if s]
        limit = battery.goal(self.settings.get("limit"))
        self.chart.show_data(segments, now - seconds, now, limit,
                             empty="" if segments else "No history yet")
        if self.info:
            self.story.setText(battery.story(self.info, self.settings.get("limit")))
