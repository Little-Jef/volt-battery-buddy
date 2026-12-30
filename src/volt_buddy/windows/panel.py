"""The window that opens when you click Volt, with Battery, Computer and Volt pages."""
import math
import re
import shutil
import sys
import sysconfig
import time
from pathlib import Path

from PyQt6.QtCore import (QEasingCurve, QPointF, QProcess, QRectF, Qt, QTimer, QVariantAnimation,
                          pyqtSignal)
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QRegion
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QHBoxLayout, QLabel,
                             QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from volt_buddy.computer.desktop import FLOATING, monitor_at
from volt_buddy.computer.system import System
from volt_buddy.power import battery, battery_limit

HERE = Path(__file__).resolve().parents[3]  # the project folder, unless pip installed him
LIMIT_SCRIPT = Path(battery_limit.__file__).resolve()
INSTALLED = Path("/usr/local/lib/volt/battery_limit.py")  # the startup service's own copy
AUTOSTART = Path.home() / ".config/autostart/battery-buddy.desktop"
MARGIN = 24  # room around the panel for the pop to overshoot into
LIMIT_NAMES = {"100": "100%", "80": "80%", "70": "70%", "auto": "Auto",
               "standard": "Standard", "long_life": "Long Life"}
RANGES = [(6 * 3600, "6h"), (24 * 3600, "24h"), (7 * 86400, "7d"), (None, "Health")]
SIZES = [("small", "Small"), ("medium", "Medium"), ("large", "Large")]
ENERGIES = [("calm", "Calm"), ("normal", "Normal"), ("playful", "Playful")]
BEDTIMES = [(21, "9 PM"), (22, "10 PM"), (23, "11 PM"), (0, "12 AM"), (None, "Never")]
PURPLE, INK, DIM, LINE = QColor("#bd93f9"), QColor("#f8f8f2"), QColor("#b6bfdb"), QColor("#3b3e50")
OUT = QEasingCurve.Type.OutCubic

STYLE = """
#panel { background: #282a36; border: 1px solid #6272a4; border-radius: 14px; }
QLabel, QCheckBox { color: #f8f8f2; font-size: 13px; }
#title { font-size: 16px; font-weight: bold; }
#dim { color: #b6bfdb; font-size: 12px; }
#value { font-size: 21px; font-weight: bold; }
QPushButton { background: #44475a; color: #f8f8f2; border: 0; border-radius: 7px;
              padding: 7px 11px; font-size: 13px; }
QPushButton:hover { background: #565a73; }
QPushButton:checked { background: #bd93f9; color: #21222c; font-weight: bold; }
QPushButton:disabled { color: #8a8ea3; }
#tab { background: transparent; border-radius: 0; border-bottom: 2px solid #44475a; }
#tab:hover { border-bottom-color: #8a90ad; }
#tab:checked { background: transparent; color: #f8f8f2; border-bottom-color: #bd93f9; }
QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid #b6bfdb; border-radius: 4px; }
QCheckBox::indicator:checked { background: #bd93f9; border-color: #bd93f9; }
"""


def launcher():
    """The restart wrapper in a source install, or the installed console command."""
    bundled = HERE / "start.sh"
    if bundled.is_file():
        return bundled
    running = Path(sys.argv[0]).resolve()
    if running.name == "volt-battery-buddy" and running.is_file():
        return running
    return Path(sysconfig.get_path("scripts")) / "volt-battery-buddy"


def system_python():
    """The Python to run as root: never a virtual environment's, which its owner could change."""
    return shutil.which("python3", path="/usr/bin:/usr/local/bin") or str(Path(sys.executable).resolve())


def animation(owner, changed, milliseconds, curve=OUT):
    a = QVariantAnimation(owner)
    a.setDuration(milliseconds)
    a.setEasingCurve(curve)
    a.valueChanged.connect(changed)
    return a


def glide(a, start, end):
    a.stop()
    a.setStartValue(float(start))
    a.setEndValue(float(end))
    a.start()


class Number(QLabel):
    """A value that counts to its new amount."""

    def __init__(self, write):
        super().__init__("--", objectName="value")
        self.write, self.shown, self.goal = write, 0.0, None
        self.motion = animation(self, self.draw, 650)

    def draw(self, value):
        self.shown = value
        self.setText(self.write(value))

    def rewind(self):
        """Back to zero, ready to count up when the panel has opened."""
        self.motion.stop()
        self.goal = None
        self.draw(0.0)

    def show_value(self, value):
        if value is None:
            self.motion.stop()
            self.goal = None
            self.setText("--")
        elif value != self.goal:
            self.goal = value
            glide(self.motion, self.shown, value)


class Gauge(QWidget):
    """An arc that sweeps to its value."""

    def __init__(self, name, write):
        super().__init__()
        self.setFixedSize(118, 116)
        self.name, self.write = name, write
        self.part = 0.0
        self.value, self.note = None, ""
        self.motion = animation(self, self.draw, 700)

    def draw(self, part):
        self.part = part
        self.update()

    def rewind(self):
        self.motion.stop()
        self.value, self.note = None, ""
        self.draw(0.0)

    def show_value(self, value, part, note=""):
        self.value, self.note = value, note
        glide(self.motion, self.part, min(max(part, 0), 1))

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ring = QRectF(15, 8, 88, 88)
        cap = Qt.PenCapStyle.RoundCap
        p.setPen(QPen(QColor("#44475a"), 8, cap=cap))
        p.drawArc(ring, 225 * 16, -270 * 16)
        if self.part > 0.005:
            p.setPen(QPen(PURPLE, 8, cap=cap))
            p.drawArc(ring, 225 * 16, round(-270 * 16 * self.part))
        font = p.font()
        font.setPixelSize(19)
        font.setBold(True)
        p.setFont(font)
        p.setPen(INK)
        middle = Qt.AlignmentFlag.AlignCenter
        p.drawText(ring.translated(0, -4), middle, "--" if self.value is None
                   else self.write(self.value))
        font.setPixelSize(11)
        font.setBold(False)
        p.setFont(font)
        p.setPen(DIM)
        p.drawText(ring.translated(0, 15), middle, self.note)
        font.setPixelSize(12)
        p.setFont(font)
        p.drawText(QRectF(0, 96, 118, 18), middle, self.name)


class Apps(QWidget):
    """The busiest apps, as bars."""

    ROW = 27

    def __init__(self):
        super().__init__()
        self.setFixedHeight(self.ROW * 4)
        self.apps, self.widths = [], {}
        self.motion = animation(self, self.draw, 500)

    def draw(self, t):
        self.widths = {name: self.start.get(name, 0) + (value - self.start.get(name, 0)) * t
                       for name, value in self.apps}
        self.update()

    def show_apps(self, apps):
        self.apps, self.start = apps, dict(self.widths)
        glide(self.motion, 0, 1)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = p.font()
        font.setPixelSize(12)
        p.setFont(font)
        left, room = 128, self.width() - 128 - 50
        middle = Qt.AlignmentFlag.AlignVCenter
        if not self.apps:
            p.setPen(DIM)
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Taking a look...")
        biggest = max([value for _name, value in self.apps] + [10])
        for i, (name, value) in enumerate(self.apps):
            y = i * self.ROW
            p.setPen(INK)
            name = p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, left - 10)
            p.drawText(QRectF(0, y, left, self.ROW), middle, name)
            p.setPen(DIM)
            amount = f"{value:.0f}%" if value >= 1 else "<1%"
            p.drawText(QRectF(self.width() - 44, y, 44, self.ROW),
                       middle | Qt.AlignmentFlag.AlignRight, amount)
            width = max(room * self.widths.get(self.apps[i][0], 0) / biggest, 3)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(PURPLE)
            p.drawRoundedRect(QRectF(left, y + 9, width, 9), 4, 4)


class Chart(QWidget):
    """One line over time that draws itself in, with a hover readout."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(380, 170)
        self.setMouseTracking(True)
        self.setToolTip("Shaded areas indicate gaps in recorded history.")
        self.segments, self.start, self.end = [], 0, 1
        self.limit = self.hover = None
        self.low, self.high = 0, 100
        self.empty = ""
        self.drawn = 1.0
        self.motion = animation(self, self.reveal, 900, QEasingCurve.Type.InOutCubic)

    def reveal(self, part):
        self.drawn = part
        self.update()

    def show_data(self, segments, start, end, limit=None, low=0, empty=""):
        self.segments = [segment for segment in segments if segment]
        times = [t for segment in self.segments for t, _value in segment]
        if times:
            start, end = min(times), max(times)
            if start == end:
                end = start + 1
        self.start, self.end = start, end
        values = [value for segment in segments for _time, value in segment]
        self.low = min(low, math.floor(min(values, default=low) / 10) * 10)
        self.high = max(100, math.ceil(max(values, default=100) / 10) * 10)
        self.limit, self.empty = limit, empty
        self.hover = None
        self.update()

    def replay(self):
        glide(self.motion, 0, 1)

    def plot(self):
        return QRectF(38, 10, self.width() - 50, self.height() - 34)

    def spot(self, t, value):
        r = self.plot()
        span = self.end - self.start
        return QPointF(r.left() + r.width() * (t - self.start) / (span if span > 0 else 1),
                       r.bottom() - r.height() * (value - self.low) / (self.high - self.low))

    def mouseMoveEvent(self, event):
        points = [p for s in self.segments for p in s]
        x = event.position().x()
        in_gap = any(self.spot(*left[-1]).x() < x < self.spot(*right[0]).x()
                     for left, right in zip(self.segments, self.segments[1:]))
        self.hover = (min(points, key=lambda p: abs(self.spot(*p).x() - x))
                      if points and not in_gap else None)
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
        r = self.plot()
        for value in (self.low, (self.low + self.high) // 2, self.high):
            y = self.spot(self.start, value).y()
            p.setPen(QPen(LINE, 1))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(DIM)
            p.drawText(QRectF(0, y - 8, 33, 16), Qt.AlignmentFlag.AlignRight, f"{value}%")
        span = self.end - self.start
        style = "%H:%M" if span <= 86400 else "%b %d"
        for i, align in enumerate((Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignHCenter,
                                   Qt.AlignmentFlag.AlignRight)):
            label = time.strftime(style, time.localtime(self.start + span * i / 2))
            p.drawText(QRectF(r.left(), r.bottom() + 7, r.width(), 16), align, label)
        self.paint_gaps(p, r)
        if self.empty:
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.empty)
        if self.limit:
            y = self.spot(self.start, self.limit).y()
            p.setPen(QPen(DIM, 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.drawText(QPointF(r.left() + 4, y - 4), f"Limit {self.limit}%")
        self.paint_line(p, r)
        if self.hover and self.drawn >= 1:
            self.paint_hover(p, r, span)

    def paint_gaps(self, p, r):
        shade = QColor(DIM)
        shade.setAlpha(25)
        for left, right in zip(self.segments, self.segments[1:]):
            start = max(r.left(), self.spot(*left[-1]).x())
            end = min(r.right(), self.spot(*right[0]).x())
            if end > start:
                p.fillRect(QRectF(start, r.top(), end - start, r.height()), shade)

    @staticmethod
    def smooth_path(spots):
        path = QPainterPath(spots[0])
        widths = [b.x() - a.x() for a, b in zip(spots, spots[1:])]
        slopes = [(b.y() - a.y()) / width if width > 0 else None
                  for a, b, width in zip(spots, spots[1:], widths)]
        if not slopes:
            return path
        tangents = [slopes[0] or 0]
        for i in range(1, len(spots) - 1):
            before, after = slopes[i - 1], slopes[i]
            if before is None or after is None or before * after <= 0:
                tangents.append(0)
            else:
                # The weighted harmonic mean prevents overshooting neighboring readings.
                w1 = 2 * widths[i] + widths[i - 1]
                w2 = widths[i] + 2 * widths[i - 1]
                tangents.append((w1 + w2) / (w1 / before + w2 / after))
        tangents.append(slopes[-1] or 0)
        for i, (a, b, width) in enumerate(zip(spots, spots[1:], widths)):
            if width <= 0:
                path.lineTo(b)
            else:
                step = width / 3
                path.cubicTo(QPointF(a.x() + step, a.y() + tangents[i] * step),
                             QPointF(b.x() - step, b.y() - tangents[i + 1] * step), b)
        return path

    def paint_line(self, p, r):
        if not self.segments:
            return
        edge = r.left() + r.width() * self.drawn
        p.save()
        p.setClipRect(r.adjusted(-4, -4, 4, 4))
        if self.drawn < 1:
            p.setClipRect(QRectF(0, 0, edge, self.height()), Qt.ClipOperation.IntersectClip)
        tip = None
        for segment in self.segments:
            spots = [self.spot(*point) for point in segment]
            path = self.smooth_path(spots)
            pen = QPen(PURPLE, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                       Qt.PenJoinStyle.RoundJoin)
            pen.setWidthF(2.5)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            if len(spots) == 1:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(PURPLE)
                p.drawEllipse(spots[0], 2.5, 2.5)
            elif self.drawn < 1 and spots[0].x() <= edge <= spots[-1].x():
                lo, hi = 0.0, 1.0
                for _ in range(20):
                    mid = (lo + hi) / 2
                    if path.pointAtPercent(mid).x() < edge:
                        lo = mid
                    else:
                        hi = mid
                tip = path.pointAtPercent((lo + hi) / 2)
        p.restore()
        if tip and self.drawn < 1 and r.contains(tip):
            glow = QColor(PURPLE)
            glow.setAlpha(70)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(tip, 9, 9)
            p.setBrush(INK)
            p.drawEllipse(tip, 3.5, 3.5)

    def paint_hover(self, p, r, span):
        at = self.spot(*self.hover)
        p.setPen(QPen(DIM, 1))
        p.drawLine(QPointF(at.x(), r.top()), QPointF(at.x(), r.bottom()))
        p.setPen(QPen(QColor("#282a36"), 2))
        p.setBrush(PURPLE)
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
        p.setPen(INK)
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


class Choice(QHBoxLayout):
    """A row of buttons where one is chosen."""

    def __init__(self, owner, options, chosen, picked):
        super().__init__()
        self.group = QButtonGroup(owner)
        self.buttons = {}
        for value, name in options:
            button = QPushButton(name, checkable=True, checked=(value == chosen))
            button.clicked.connect(lambda _on, v=value: picked(v))
            self.group.addButton(button)
            self.buttons[value] = button
            self.addWidget(button)

    def select(self, value):
        self.group.setExclusive(False)
        for key, button in self.buttons.items():
            button.setChecked(key == value)
        self.group.setExclusive(True)


class Panel(QWidget):
    limit_changed = pyqtSignal(str)
    helper_ended = pyqtSignal(bool)  # whether the limit script worked
    stay_changed = pyqtSignal(bool)
    setting_changed = pyqtSignal(str)
    quit_clicked = pyqtSignal()
    companion_clicked = pyqtSignal()
    wardrobe_clicked = pyqtSignal()

    def __init__(self, settings):
        super().__init__(None, FLOATING)  # never steal typing
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Volt")
        self.settings = settings
        self.job = None
        self.info = None
        self.past = False                # charging beyond the limit
        self.thermometer = lambda: None  # Volt lends his
        self.about = lambda: ()          # how he feels, and what he remembers
        self.origin = lambda: None       # where the panel unfolds from
        self.system = System()
        self.range = RANGES[0][0]
        self.companion_window = None
        self.companion_pages = []

        frame = QWidget(self, objectName="panel")
        frame.setStyleSheet(STYLE)
        frame.setFixedWidth(428)
        policy = frame.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        frame.setSizePolicy(policy)
        self.frame = frame
        self.picture = None  # a snapshot of the panel, drawn while it animates
        self.opened = False
        self.shift = QPointF()
        self.pop = QVariantAnimation(self)
        self.pop.valueChanged.connect(self.unfold)
        self.pop.finished.connect(self.pop_done)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        outer.addWidget(frame)
        box = QVBoxLayout(frame)
        box.setContentsMargins(16, 12, 16, 14)
        box.setSpacing(12)

        top = QHBoxLayout()
        top.addWidget(QLabel("Volt, your desktop companion", objectName="title"))
        top.addStretch()
        companion = QPushButton("Tools")
        companion.clicked.connect(self.companion_clicked)
        top.addWidget(companion)
        close = QPushButton("Close")
        close.clicked.connect(self.pop_close)
        top.addWidget(close)
        box.addLayout(top)

        tabs = QHBoxLayout()
        tabs.setSpacing(0)
        self.tabs = QButtonGroup(self)
        self.pages = QStackedWidget()
        for i, (name, page) in enumerate((("Battery", self.battery_page()),
                                          ("Computer", self.computer_page()),
                                          ("Volt", self.volt_page()))):
            tab = QPushButton(name, objectName="tab", checkable=True, checked=(i == 0))
            self.tabs.addButton(tab, i)
            tabs.addWidget(tab)
            self.pages.addWidget(page)
        self.tabs.idClicked.connect(self.turn_to)
        box.addLayout(tabs)
        box.addWidget(self.pages)

        self.gauge_timer = QTimer(self, timeout=self.refresh_computer)
        self.show_mode()

    # --- pages ----------------------------------------------------------
    @staticmethod
    def blank_page():
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        return page, box

    def battery_page(self):
        page, box = self.blank_page()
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
        return page

    def computer_page(self):
        page, box = self.blank_page()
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

    def volt_page(self):
        page, box = self.blank_page()
        self.choices = {}
        wardrobe = QPushButton("Open Volt's wardrobe")
        wardrobe.clicked.connect(self.wardrobe_clicked)
        box.addWidget(wardrobe)
        for name, key, options, usual in (("Size", "size", SIZES, "medium"),
                                          ("Energy", "energy", ENERGIES, "normal"),
                                          ("Bedtime", "bedtime", BEDTIMES, 23)):
            self.choices[key] = Choice(self, options, self.settings.get(key, usual),
                                       lambda value, k=key: self.set_option(k, value))
            row = QHBoxLayout()
            label = QLabel(name)
            label.setFixedWidth(62)
            row.addWidget(label)
            row.addLayout(self.choices[key], 1)
            box.addLayout(row)
        note = QLabel("Holiday auto dresses him up for holidays. Calm moves the least and uses "
                      "the least power.", objectName="dim")
        note.setWordWrap(True)
        box.addWidget(note)
        box.addSpacing(4)
        self.quiet = QCheckBox("Quiet mode: no wandering, chasing or dancing",
                               checked=self.settings.get("quiet", False))
        self.quiet.toggled.connect(lambda on: self.set_option("quiet", on))
        self.dance = QCheckBox("Dance when music is playing",
                               checked=self.settings.get("dance", True))
        self.dance.toggled.connect(lambda on: self.set_option("dance", on))
        self.stay = QCheckBox("Stay where I put you", checked=self.settings.get("stay", False))
        self.stay.toggled.connect(self.stay_changed)
        self.keep_awake = QCheckBox("Keep the screen on",
                                    checked=self.settings.get("keep_awake", False))
        self.keep_awake.setToolTip("Stop the screen turning off or locking by itself while Volt is running.")
        self.keep_awake.toggled.connect(lambda on: self.set_option("keep_awake", on))
        self.show_cable = QCheckBox("Show charging cable",
                                    checked=self.settings.get("show_cable", False))
        self.show_cable.toggled.connect(lambda on: self.set_option("show_cable", on))
        self.show_sign = QCheckBox("Show battery sign",
                                   checked=self.settings.get("show_sign", False))
        self.show_sign.toggled.connect(lambda on: self.set_option("show_sign", on))
        self.show_percent = QCheckBox("Show battery percentage",
                                      checked=self.settings.get("show_percent", False))
        self.show_percent.toggled.connect(lambda on: self.set_option("show_percent", on))
        self.reduced_motion = QCheckBox("Gentler trick animations",
                                        checked=self.settings.get("reduced_motion", False))
        self.reduced_motion.setToolTip("Reduce movement, rotation and effects during Volt's tricks.")
        self.reduced_motion.toggled.connect(lambda on: self.set_option("reduced_motion", on))
        if "autostart" not in self.settings:  # on by default, until you untick it
            self.set_autostart(True)
        login = QCheckBox("Start at login", checked=AUTOSTART.exists())
        login.toggled.connect(self.set_autostart)
        for tick in (self.quiet, self.dance, self.stay, self.keep_awake, self.show_cable,
                     self.show_sign, self.show_percent, self.reduced_motion, login):
            box.addWidget(tick)
        box.addStretch()
        row = QHBoxLayout()
        self.memories = QLabel("", objectName="dim")
        row.addWidget(self.memories)
        row.addStretch()
        leave = QPushButton("Quit Volt")
        leave.clicked.connect(self.quit_clicked)
        row.addWidget(leave)
        box.addLayout(row)
        return page

    def turn_to(self, page):
        if self.companion_window is not None:
            target = self.companion_pages[page]
            if self.companion_window.tabs.currentIndex() != target:
                self.companion_window.navigation.setCurrentRow(target)
                return
        else:
            self.pages.setCurrentIndex(page)
        self.gauge_timer.stop()
        if page == 0:
            self.chart.replay()
        elif page == 1:
            self.rewind_computer()
            self.system.reset()
            self.gauge_timer.start(700)  # a quick first look, then every 2 seconds
        else:
            self.memories.setText("\n".join(self.about()))

    def attach_companion(self, companion):
        self.companion_window = companion
        for title, description in (
                ("Battery", "Charge, health and battery controls."),
                ("Computer", "See what your computer is working on."),
                ("Volt settings", "Make your companion feel at home.")):
            page = self.pages.widget(0)
            self.pages.removeWidget(page)
            page.setObjectName("legacyPage")
            page.layout().setContentsMargins(18, 18, 18, 18)
            self.companion_pages.append(companion.add_page(title, description, page))
        companion.tabs.currentChanged.connect(self.companion_page_changed)
        companion.visibility_changed.connect(self.companion_visibility_changed)

    def companion_page_changed(self, index):
        if index in self.companion_pages:
            self.turn_to(self.companion_pages.index(index))
        else:
            self.gauge_timer.stop()

    def companion_visibility_changed(self, visible):
        self.opened = visible
        if visible:
            if self.info:
                self.refresh(self.info)
            self.companion_page_changed(self.companion_window.tabs.currentIndex())
        else:
            self.gauge_timer.stop()

    def set_option(self, name, value):
        self.settings[name] = value
        battery.save_settings(self.settings)
        self.setting_changed.emit(name)

    # --- opening and closing --------------------------------------------
    def pop_open(self):
        """Unfold from Volt's sign to the center of the monitor he's on."""
        if self.companion_window is not None:
            if not self.companion_window.isVisible():
                area = monitor_at(self.origin() or QApplication.primaryScreen().geometry().center())
                window = self.companion_window
                window.resize(min(window.width(), area.width()), min(window.height(), area.height()))
                window.move(area.center() - window.rect().center())
                self.refresh_chart()
            self.companion_window.show()
            self.companion_window.raise_()
            self.companion_window.activateWindow()
            return
        if not self.isVisible():
            self.area = monitor_at(self.origin() or QApplication.primaryScreen().geometry().center())
            self.adjustSize()
            for number in self.values.values():
                number.rewind()
            self.rewind_computer()
            self.chart.motion.stop()
            self.chart.drawn = 0.0
        self.animate(True)

    def pop_close(self):
        if self.companion_window is not None:
            self.companion_window.hide()
            return
        if self.isVisible():
            self.animate(False)

    def animate(self, opening):
        # If it's already moving, turn around from wherever it got to.
        running = self.pop.state() == QVariantAnimation.State.Running
        begin = self.pop.currentValue() if running else (0.0 if opening else 1.0)
        self.pop.stop()
        self.opened = opening
        self.gauge_timer.stop()
        if not running:
            self.picture = self.grab(self.frame.geometry())  # keeps the round corners clear
            self.frame.hide()
            self.clearMask()
        self.pop.setStartValue(float(begin))
        self.pop.setEndValue(1.0 if opening else 0.0)
        self.pop.setDuration(430 if opening else 240)
        self.pop.setEasingCurve(QEasingCurve.Type.OutBack if opening
                                else QEasingCurve.Type.InCubic)
        self.unfold(begin)
        self.pop.start()
        self.show()

    def unfold(self, amount):
        """Slide the window along its path. Keeps to where the top panel allows."""
        center = QPointF(self.area.center())
        start = self.origin() or center
        middle = start + (center - start) * min(amount, 1)
        corner = middle - QPointF(self.width() / 2, self.height() / 2)
        x, y = round(corner.x()), max(round(corner.y()), self.area.top())
        self.shift = QPointF(0, corner.y() - y)
        self.move(x, y)
        self.update()

    def pop_done(self):
        self.picture = None
        if self.opened:
            self.frame.show()
            self.setMask(QRegion(self.frame.geometry()))  # clicks pass through the margin
            if self.info:
                self.refresh(self.info)
            self.turn_to(self.pages.currentIndex())
        else:
            self.hide()
            self.frame.show()
        self.update()

    def paintEvent(self, _event):
        if self.picture is None:
            return
        amount = self.pop.currentValue()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setOpacity(min(max(amount * 2.5, 0), 1))
        p.translate(QPointF(self.width() / 2, self.height() / 2) + self.shift)
        p.scale(0.24 + 0.76 * amount, 0.1 + 0.9 * amount)  # starts out the shape of his sign
        p.drawPixmap(QPointF(-self.frame.width() / 2, -self.frame.height() / 2), self.picture)

    # --- the charge limit -----------------------------------------------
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
                self.refresh(self.info)
            self.limit_changed.emit(self.settings["limit"])
        elif code in (126, 127):
            self.show_mode("Password window was cancelled, so nothing was changed.")
        else:
            last = err.splitlines()[-1] if err else "unknown error"
            self.show_mode(f"Problem: {last}. Press Check now to see the current limit.")
        self.helper_ended.emit(bool(code == 0 and (found or mode)))

    # --- fresh numbers --------------------------------------------------
    def refresh(self, info):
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
        if self.picture is None:  # not while it's still unfolding
            for key, number in self.values.items():
                number.show_value(hours if key == "hours" else info[key])
        if changed and self.range is not None:
            self.story.setText(battery.story(info, self.settings.get("limit")))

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

    def set_autostart(self, on):
        self.settings["autostart"] = on
        battery.save_settings(self.settings)
        if on:
            AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
            AUTOSTART.write_text(
                "[Desktop Entry]\nType=Application\nName=Battery Buddy\n"
                f'Exec="{launcher()}"\n')
        else:
            AUTOSTART.unlink(missing_ok=True)
