"""Numbers, gauges and bars that move to their new values."""
from PyQt6.QtCore import QEasingCurve, QRectF, Qt, QVariantAnimation
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QLabel, QWidget

PURPLE, INK, DIM, LINE = QColor("#bd93f9"), QColor("#f8f8f2"), QColor("#b6bfdb"), QColor("#3b3e50")
OUT = QEasingCurve.Type.OutCubic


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
        """Back to zero, ready to count up when the page has opened."""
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
