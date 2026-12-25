"""The window that opens when you click Volt: stats, charge limit, and trend chart."""
import re
import time
from pathlib import Path

from PyQt6.QtCore import (QEasingCurve, QPointF, QProcess, QRectF, Qt, QVariantAnimation,
                          pyqtSignal)
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QRegion
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QGridLayout, QHBoxLayout, QLabel,
                             QPushButton, QVBoxLayout, QWidget)

import battery

HELPER = Path(__file__).resolve().parent / "battery_limit.py"
LAUNCHER = HELPER.with_name("start.sh")
MARGIN = 24  # room around the panel for the pop to overshoot into
AUTOSTART = Path.home() / ".config/autostart/battery-buddy.desktop"
MODES = [("100", "100%"), ("80", "80%"), ("70", "70%"), ("auto", "Auto")]
RANGES = [("6h", 6 * 3600), ("24h", 24 * 3600), ("7d", 7 * 86400), ("Health", None)]

STYLE = """
#panel { background: #282a36; border: 1px solid #6272a4; border-radius: 12px; }
QLabel, QCheckBox { color: #f8f8f2; font-size: 13px; }
#title { font-size: 16px; font-weight: bold; }
#dim { color: #b6bfdb; font-size: 12px; }
#value { font-size: 20px; font-weight: bold; }
QPushButton { background: #44475a; color: #f8f8f2; border: 0; border-radius: 6px;
              padding: 7px 12px; font-size: 13px; }
QPushButton:hover { background: #565a73; }
QPushButton:checked { background: #bd93f9; color: #21222c; font-weight: bold; }
QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid #b6bfdb; border-radius: 4px; }
QCheckBox::indicator:checked { background: #bd93f9; border-color: #bd93f9; }
QPushButton:disabled { color: #8a8ea3; }
"""


class Chart(QWidget):
    """One line over time, with a hover readout."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(380, 170)
        self.setMouseTracking(True)
        self.segments, self.start, self.end = [], 0, 1
        self.limit = self.hover = None
        self.low = 0
        self.empty = ""

    def show_data(self, segments, start, end, limit=None, low=0, empty=""):
        self.segments, self.start, self.end = segments, start, end
        self.limit, self.low, self.empty = limit, low, empty
        self.hover = None
        self.update()

    def plot(self):
        return QRectF(38, 10, self.width() - 50, self.height() - 34)

    def spot(self, t, value):
        r = self.plot()
        return QPointF(r.left() + r.width() * (t - self.start) / max(self.end - self.start, 1),
                       r.bottom() - r.height() * (value - self.low) / (100 - self.low))

    def mouseMoveEvent(self, event):
        points = [p for s in self.segments for p in s]
        x = event.position().x()
        self.hover = min(points, key=lambda p: abs(self.spot(*p).x() - x)) if points else None
        self.update()

    def leaveEvent(self, _event):
        self.hover = None
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = p.font()
        font.setPixelSize(11)
        p.setFont(font)
        r, dim = self.plot(), QColor("#b6bfdb")
        for value in (self.low, (self.low + 100) // 2, 100):
            y = self.spot(self.start, value).y()
            p.setPen(QPen(QColor("#3b3e50"), 1))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(dim)
            p.drawText(QRectF(0, y - 8, 33, 16), Qt.AlignmentFlag.AlignRight, f"{value}%")
        span = self.end - self.start
        style = "%H:%M" if span <= 86400 else "%b %d"
        for i, align in enumerate((Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignHCenter,
                                   Qt.AlignmentFlag.AlignRight)):
            label = time.strftime(style, time.localtime(self.start + span * i / 2))
            p.drawText(QRectF(r.left(), r.bottom() + 7, r.width(), 16), align, label)
        if self.empty:
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.empty)
        if self.limit:
            y = self.spot(self.start, self.limit).y()
            p.setPen(QPen(dim, 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.drawText(QPointF(r.left() + 4, y - 4), f"Limit {self.limit}%")
        for segment in self.segments:
            path = QPainterPath(self.spot(*segment[0]))
            for point in segment[1:]:
                path.lineTo(self.spot(*point))
            p.setPen(QPen(QColor("#bd93f9"), 2, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            if len(segment) == 1:
                p.setBrush(QColor("#bd93f9"))
                p.drawEllipse(self.spot(*segment[0]), 3, 3)
        if self.hover:
            at = self.spot(*self.hover)
            p.setPen(QPen(dim, 1))
            p.drawLine(QPointF(at.x(), r.top()), QPointF(at.x(), r.bottom()))
            p.setPen(QPen(QColor("#282a36"), 2))
            p.setBrush(QColor("#bd93f9"))
            p.drawEllipse(at, 5, 5)
            text = time.strftime("%b %d", time.localtime(self.hover[0]))
            if span <= 7 * 86400:
                text += time.strftime(" %H:%M", time.localtime(self.hover[0]))
            text += f"   {self.hover[1]:.0f}%"
            box = QRectF(min(max(at.x() - 62, r.left()), r.right() - 124),
                         r.top() if at.y() > r.center().y() else r.bottom() - 26, 124, 22)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#44475a"))
            p.drawRoundedRect(box, 5, 5)
            p.setPen(QColor("#f8f8f2"))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


class Panel(QWidget):
    limit_changed = pyqtSignal(str)
    stay_changed = pyqtSignal(bool)
    quit_clicked = pyqtSignal()

    def __init__(self, settings):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)  # never steal typing
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Battery Buddy")
        self.settings = settings
        self.job = None
        frame = QWidget(self, objectName="panel")
        frame.setStyleSheet(STYLE)
        policy = frame.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        frame.setSizePolicy(policy)
        self.frame = frame
        self.picture = None  # a snapshot of the panel, drawn while it animates
        self.opened = False
        self.pop = QVariantAnimation(self)
        self.pop.valueChanged.connect(lambda _v: self.update())
        self.pop.finished.connect(self.pop_done)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        outer.addWidget(frame)
        box = QVBoxLayout(frame)
        box.setContentsMargins(16, 12, 16, 14)
        box.setSpacing(10)

        top = QHBoxLayout()
        top.addWidget(QLabel("Volt, your battery buddy", objectName="title"))
        top.addStretch()
        close = QPushButton("Close")
        close.clicked.connect(self.pop_close)
        top.addWidget(close)
        box.addLayout(top)

        grid = QGridLayout()
        self.values, self.names = {}, {}
        for column, (key, name) in enumerate([("percent", "Charge"), ("health", "Health"),
                                              ("watts", "Power"), ("hours", "Time left")]):
            self.names[key] = QLabel(name, objectName="dim")
            self.values[key] = QLabel("--", objectName="value")
            grid.addWidget(self.names[key], 0, column)
            grid.addWidget(self.values[key], 1, column)
        box.addLayout(grid)

        box.addWidget(QLabel("Stop charging at"))
        row = QHBoxLayout()
        self.mode_buttons = {}
        self.mode_group = QButtonGroup(self)
        for key, name in MODES:
            button = QPushButton(name, checkable=True)
            button.clicked.connect(lambda _on, k=key: self.run_helper(k))
            self.mode_group.addButton(button)
            self.mode_buttons[key] = button
            row.addWidget(button)
        self.check = QPushButton("Check now")
        self.check.clicked.connect(lambda: self.run_helper("status"))
        row.addWidget(self.check)
        box.addLayout(row)
        self.note = QLabel("", objectName="dim")
        self.note.setWordWrap(True)
        box.addWidget(self.note)

        row = QHBoxLayout()
        row.addWidget(QLabel("Battery trend"))
        row.addStretch()
        self.range_buttons = QButtonGroup(self)
        for i, (name, _seconds) in enumerate(RANGES):
            button = QPushButton(name, checkable=True, checked=(i == 0))
            self.range_buttons.addButton(button, i)
            row.addWidget(button)
        self.range_buttons.idClicked.connect(lambda _i: self.refresh_chart())
        box.addLayout(row)
        self.chart = Chart()
        box.addWidget(self.chart)

        row = QHBoxLayout()
        stay = QCheckBox("Stay where I put you", checked=settings.get("stay", False))
        stay.toggled.connect(self.stay_changed)
        if "autostart" not in settings:  # on by default, until you untick it
            self.set_autostart(True)
        login = QCheckBox("Start at login", checked=AUTOSTART.exists())
        login.toggled.connect(self.set_autostart)
        leave = QPushButton("Quit")
        leave.clicked.connect(self.quit_clicked)
        self.stay = stay
        row.addWidget(stay)
        row.addWidget(login)
        row.addStretch()
        row.addWidget(leave)
        box.addLayout(row)
        self.show_mode()

    # --- opening and closing --------------------------------------------
    def pop_open(self):
        """Pop up in the center of the screen."""
        if not self.isVisible():
            self.adjustSize()
            spot = self.rect()
            spot.moveCenter(QApplication.primaryScreen().availableGeometry().center())
            self.move(spot.topLeft())
        self.animate(True)

    def pop_close(self):
        if self.isVisible():
            self.animate(False)

    def animate(self, opening):
        # If it's already moving, turn around from wherever it got to.
        running = self.pop.state() == QVariantAnimation.State.Running
        begin = self.pop.currentValue() if running else (0.0 if opening else 1.0)
        self.pop.stop()
        self.opened = opening
        if not running:
            self.picture = self.frame.grab()
            self.frame.hide()
            self.clearMask()
        self.pop.setStartValue(float(begin))
        self.pop.setEndValue(1.0 if opening else 0.0)
        self.pop.setDuration(340 if opening else 180)
        self.pop.setEasingCurve(QEasingCurve.Type.OutBack if opening
                                else QEasingCurve.Type.InCubic)
        self.pop.start()
        self.show()

    def pop_done(self):
        self.picture = None
        if self.opened:
            self.frame.show()
            self.setMask(QRegion(self.frame.geometry()))  # clicks pass through the margin
        else:
            self.hide()
            self.frame.show()
        self.update()

    def paintEvent(self, _event):
        if self.picture is None:
            return
        amount = self.pop.currentValue()
        scale = 0.5 + 0.5 * amount
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setOpacity(min(max(amount * 1.5, 0), 1))
        p.translate(self.rect().center())
        p.scale(scale, scale)
        p.drawPixmap(QPointF(-self.frame.width() / 2, -self.frame.height() / 2), self.picture)

    def show_mode(self, message=None):
        mode = self.settings.get("limit")
        self.mode_group.setExclusive(False)
        for key, button in self.mode_buttons.items():
            button.setChecked(key == mode)
        self.mode_group.setExclusive(True)
        checked = self.settings.get("limit_checked")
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
        self.job.start("pkexec", ["/usr/bin/python3", "-I", str(HELPER), command])

    def set_busy(self, busy):
        for button in [*self.mode_buttons.values(), self.check]:
            button.setEnabled(not busy)

    def helper_failed(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.job = None
            self.set_busy(False)
            self.show_mode("Could not start pkexec, so nothing was changed.")

    def helper_done(self, code, _status):
        out = bytes(self.job.readAllStandardOutput()).decode()
        err = bytes(self.job.readAllStandardError()).decode().strip()
        self.job = None
        self.set_busy(False)
        found = re.search(r"Charge limit: (100|80|70|Auto)", out)
        if code == 0 and found:
            self.settings["limit"] = found[1].lower()
            self.settings["limit_checked"] = time.strftime("%b %d at %H:%M")
            battery.save_settings(self.settings)
            self.show_mode()
            self.refresh_chart()
            self.limit_changed.emit(self.settings["limit"])
        elif code in (126, 127):
            self.show_mode("Password window was cancelled, so nothing was changed.")
        else:
            last = err.splitlines()[-1] if err else "unknown error"
            self.show_mode(f"Problem: {last}. Press Check now to see the current limit.")

    def refresh(self, info):
        self.values["percent"].setText(f"{info['percent']}%")
        self.values["health"].setText(f"{info['health']}%")
        self.values["watts"].setText(f"{info['watts']:.1f} W")
        self.names["hours"].setText("Time to full" if info["plugged"] else "Time left")
        self.values["hours"].setText(battery.format_hours(info["hours"]))

    def refresh_chart(self):
        _name, seconds = RANGES[self.range_buttons.checkedId()]
        now = time.time()
        if seconds is None:
            points = battery.health_history()
            start = min([p[0] for p in points] + [now - 30 * 86400])
            self.chart.show_data([points] if points else [], start, now, low=50,
                                 empty="" if len(points) > 1 else "Saves one reading a day")
            return
        try:
            segments = battery.charge_history(seconds)
        except Exception:
            segments = []
        segments = [s for s in ([p for p in seg if p[0] >= now - seconds] for seg in segments) if s]
        limit = {"80": 80, "70": 70}.get(self.settings.get("limit"))
        self.chart.show_data(segments, now - seconds, now, limit,
                             empty="" if segments else "No history yet")

    def set_autostart(self, on):
        self.settings["autostart"] = on
        battery.save_settings(self.settings)
        if on:
            AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
            AUTOSTART.write_text(
                "[Desktop Entry]\nType=Application\nName=Battery Buddy\n"
                f'Exec="{LAUNCHER}"\n')
        else:
            AUTOSTART.unlink(missing_ok=True)
