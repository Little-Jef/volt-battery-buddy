"""The battery chart."""
import math
import time

from PyQt6.QtCore import QEasingCurve, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget

from volt_buddy.dashboard.readings import DIM, INK, LINE, PURPLE, animation, glide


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
