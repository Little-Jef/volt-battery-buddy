"""What the computer is busy with right now."""
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QHBoxLayout, QLabel

from volt_buddy.computer.system import System
from volt_buddy.dashboard.readings import Apps, Gauge


class ComputerPage:
    def computer_page(self):
        page, box = self.controls_page()
        self.system = System()
        self.gauge_timer = QTimer(self, timeout=self.refresh_computer)
        row = QHBoxLayout()
        self.gauges = {
            "cpu": Gauge("Processor", lambda v: f"{v:.0f}%"),
            "heat": Gauge("Temperature", lambda v: f"{v:.0f}°"),
            "memory": Gauge("Memory", lambda v: f"{v:.1f} GB"),
        }
        for gauge in self.gauges.values():
            row.addWidget(gauge)
        box.addLayout(row)
        box.addSpacing(6)
        box.addWidget(QLabel("Working hardest right now"))
        self.apps = Apps()
        box.addWidget(self.apps)
        note = QLabel("Share of your whole processor. Busy apps usually drain the battery fastest. "
                      "The screen and Wi-Fi use power too, but don't show up here.",
                      objectName="dim")
        note.setWordWrap(True)
        box.addWidget(note)
        box.addStretch()
        return page

    def rewind_computer(self):
        for gauge in self.gauges.values():
            gauge.rewind()
        self.apps.show_apps([])

    def refresh_computer(self):
        self.gauge_timer.setInterval(2000)
        now, heat = self.system.read(), self.thermometer()
        self.gauges["cpu"].show_value(now["cpu"], now["cpu"] / 100)
        self.gauges["heat"].show_value(heat, (heat or 0) / 100,
                                       "" if heat is None else "Hot" if heat > 82
                                       else "Warm" if heat > 65 else "Cool")
        self.gauges["memory"].show_value(now["memory"], now["memory"] / now["memory_total"],
                                         f"of {now['memory_total']:.0f}")
        self.apps.show_apps(now["apps"])
