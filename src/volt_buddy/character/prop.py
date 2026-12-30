"""Small objects that appear on the desktop for Volt to play with."""
import math

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient, QRegion
from PyQt6.QtWidgets import QWidget

from volt_buddy.character.tricks import (SKYWRITING_TRAIL_HEIGHT, juggling_frame, skywriting_frame,
                                         smooth)
from volt_buddy.computer.desktop import FLOATING


def paint_trick_effects(painter, name, progress, gentle):
    """Paint the same temporary effects on the desktop or in a preview."""
    painter.save()
    if name == "skywriting":
        _, points = skywriting_frame(progress, gentle)
        if len(points) >= 2:
            painter.translate(0, -SKYWRITING_TRAIL_HEIGHT)
            path = QPainterPath(QPointF(*points[0]))
            for point in points[1:]:
                path.lineTo(QPointF(*point))
            painter.setOpacity(min(1.0, max(0.0, (1.0 - progress) / 0.14)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for width, color in ((10, QColor(172, 126, 255, 35)),
                                 (5, QColor(196, 159, 255, 100)),
                                 (2, QColor("#fff4d6"))):
                painter.setPen(QPen(color, width, cap=Qt.PenCapStyle.RoundCap,
                                    join=Qt.PenJoinStyle.RoundJoin))
                painter.drawPath(path)
    elif name == "juggle":
        painter.setPen(QPen(QColor("#f9eaff"), 1.2))
        for index, (x, y, opacity) in enumerate(juggling_frame(progress, gentle)):
            painter.setOpacity(opacity)
            center = QPointF(x, y)
            glow = QRadialGradient(center - QPointF(3, 3), 15)
            glow.setColorAt(0, QColor("#fffbe7"))
            glow.setColorAt(0.4, QColor(("#ffd496", "#e2c3ff", "#abe8eb")[index]))
            glow.setColorAt(1, QColor(170, 127, 220, 100))
            painter.setBrush(glow)
            painter.drawEllipse(center, 10, 10)
    elif name == "vanish":
        amount = min(progress / 0.25, 1, (1 - progress) / 0.25)
        painter.setOpacity(max(0.0, amount) * (0.45 if gentle else 0.8))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#e9d8ff"), 2.2, cap=Qt.PenCapStyle.RoundCap))
        painter.drawEllipse(QPointF(0, -70), 55, 60)
        for index in range(4):
            angle = math.tau * (index / 4 + progress * (0.25 if gentle else 0.6))
            center = QPointF(57 * math.cos(angle), -70 + 63 * math.sin(angle))
            painter.drawLine(center - QPointF(3, 0), center + QPointF(3, 0))
            painter.drawLine(center - QPointF(0, 3), center + QPointF(0, 3))
    painter.restore()


def paint_monitor(p, t, on, gentle=False):
    """A little screen in front of Volt's belly, relative to his feet, with t from 0 to 1.

    Switched on, it lights up with a sun and keeps glowing. Switched off, it shrinks to a dot
    like an old TV.
    """
    shown = min(t / 0.1, (1 - t) / 0.12, 1.0)
    if on:
        light = smooth((t - 0.28) / 0.14)
    else:
        light = 1 - smooth((t - 0.2) / 0.35)
    p.save()
    p.setOpacity(max(0.0, shown))
    p.translate(0, -36)
    if light > 0:  # light spilling out around it
        pulse = 1 if gentle or not on else 0.85 + 0.15 * math.sin(t * math.tau * 3)
        glow = QRadialGradient(QPointF(0, 0), 72)
        glow.setColorAt(0, QColor(255, 236, 160, round(170 * light * pulse)))
        glow.setColorAt(1, QColor(255, 236, 160, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(0, 0), 72, 72)
    p.setPen(QPen(QColor("#6272a4"), 1.5))
    p.setBrush(QColor("#44475a"))
    p.drawRect(QRectF(-4, 22, 8, 7))
    p.drawRoundedRect(QRectF(-15, 28, 30, 4), 2, 2)
    p.drawRoundedRect(QRectF(-36, -24, 72, 47), 5, 5)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#191a21"))
    glass = QRectF(-31, -19, 62, 37)
    p.drawRoundedRect(glass, 2, 2)
    p.setClipRect(glass)
    if light > 0:
        p.save()
        p.translate(0, -0.5)
        if gentle:
            p.setOpacity(p.opacity() * light)
        else:  # first a bright line, then the whole picture
            p.scale(min(light * 2, 1), max(light * 2 - 1, 0.05))
        p.setBrush(QColor("#8be9fd"))
        p.drawRect(QRectF(-31, -19, 62, 38))
        p.setBrush(QColor("#50fa7b"))
        p.drawEllipse(QRectF(-44, 9, 60, 30))
        p.drawEllipse(QRectF(-8, 11, 60, 30))
        p.setPen(QPen(QColor("#fff4b0"), 2, cap=Qt.PenCapStyle.RoundCap))
        turn = 0 if gentle else t * 1.5
        for ray in range(8):
            angle = turn + ray * math.tau / 8
            way = QPointF(math.cos(angle), math.sin(angle))
            p.drawLine(way * 10.5 + QPointF(0, -4), way * 14 + QPointF(0, -4))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#ffd866"))
        p.drawEllipse(QPointF(0, -4), 7.5, 7.5)
        p.restore()
    if light < 0.05:  # dark and dozing
        font = p.font()
        font.setBold(True)
        p.setPen(QColor("#6272a4"))
        for index, size in enumerate((8, 11, 14)):
            font.setPixelSize(size)
            p.setFont(font)
            p.drawText(QPointF(-16 + index * 11, 9 - index * 6), "z")
    p.restore()


class TrickEffects(QWidget):
    """Click-through drawing surface for temporary trick props and trails."""

    def __init__(self, parent):
        super().__init__(parent, FLOATING | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.name = None
        self.origin = QPointF()
        self.scale = 1.0
        self.progress = 0.0
        self.gentle = False

    def begin(self, name, origin, area, scale, gentle):
        self.name, self.origin, self.scale, self.gentle = name, QPointF(origin), scale, gentle
        bounds = QRect(round(origin.x() - 180 * scale), round(origin.y() - 330 * scale),
                       math.ceil(360 * scale), math.ceil(390 * scale)).intersected(area)
        self.setGeometry(bounds)
        self.progress = 0.0
        self.show()
        self.update()

    def advance(self, progress):
        self.progress = max(0.0, min(progress, 1.0))
        self.update()

    def clear(self):
        self.name = None
        self.hide()

    def paintEvent(self, _event):
        if self.name is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.origin - QPointF(self.pos()))
        painter.scale(self.scale, self.scale)
        paint_trick_effects(painter, self.name, self.progress, self.gentle)


class Stick(QWidget):
    """A USB stick that drops in, bounces, and pops away when it's done."""

    WIDTH, HEIGHT = 70, 200

    def __init__(self):
        super().__init__(None, FLOATING | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Volt's USB stick")
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.spot = QPointF()
        self.height = self.speed = 0.0
        self.age = 0.0
        self.leaving = None

    def drop(self, spot):
        self.spot = spot
        self.height, self.speed, self.age, self.leaving = 150.0, 0.0, 0.0, None
        self.follow(spot)
        self.show()

    def follow(self, spot):
        self.spot = spot
        self.move(round(spot.x() - self.WIDTH / 2), round(spot.y() - self.HEIGHT))

    def leave(self):
        if self.isVisible() and self.leaving is None:
            self.leaving = 0.0
            self.update()

    def step(self, dt):
        if not self.isVisible():
            return
        self.age += dt
        if self.leaving is not None:
            self.leaving += dt / 0.25
            if self.leaving >= 1:
                self.hide()
            self.update()
        elif self.height > 0 or self.speed:
            self.speed -= 1500 * dt
            self.height += self.speed * dt
            if self.height <= 0:
                self.height = 0
                self.speed = -self.speed * 0.45 if self.speed < -120 else 0
            self.update()

    def busy(self):
        return self.isVisible() and (self.leaving is not None or self.height > 0 or self.speed != 0)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.WIDTH / 2, self.HEIGHT - 2 - self.height)
        size = 1 - (self.leaving or 0)
        p.scale(size, size)
        p.rotate(10 * math.sin(self.height * 0.05) - 8)
        p.setPen(QPen(QColor("#8b90a8"), 1.2))
        p.setBrush(QColor("#d5d8e6"))
        p.drawRect(QRectF(-7, -44, 14, 14))
        p.setBrush(QColor("#6272a4"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRect(QRectF(-4.5, -40, 3, 4))
        p.drawRect(QRectF(1.5, -40, 3, 4))
        p.setBrush(QColor("#44475a"))
        p.drawRoundedRect(QRectF(-11, -31, 22, 31), 4, 4)
        p.setBrush(QColor("#50fa7b"))
        p.drawEllipse(QPointF(0, -8), 2.6, 2.6)
        p.setPen(QPen(QColor("#8be9fd"), 2))
        p.drawLine(QPointF(-5, -23), QPointF(5, -23))
        p.drawLine(QPointF(-5, -18), QPointF(5, -18))


class Bug(QWidget):
    """A firefly that hovers about. Drag it to Volt to feed him."""

    SIZE = 60

    def __init__(self):
        super().__init__(None, FLOATING)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Volt's bug")
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.home, self.spot = QPointF(), QPointF()
        self.age = self.alone = 0.0
        self.held = False
        self.kind = "bug"

    def appear(self, spot, kind="bug"):
        self.home, self.spot = QPointF(spot), QPointF(spot)
        self.kind = kind
        self.age = self.alone = 0.0
        self.held = False
        self.place()
        self.show()

    def place(self):
        self.move(round(self.spot.x() - self.SIZE / 2), round(self.spot.y() - self.SIZE / 2))

    def step(self, dt):
        if not self.isVisible():
            return
        self.age += dt
        if not self.held:
            self.alone += dt
            drift = QPointF(26 * math.sin(self.age * 1.7), 15 * math.sin(self.age * 2.9))
            self.spot += (self.home + drift - self.spot) * min(dt * 6, 1)
            self.place()
        self.update()

    def mousePressEvent(self, _event):
        self.held = True

    def mouseMoveEvent(self, event):
        if self.held:
            self.spot = self.home = event.globalPosition()
            self.place()

    def mouseReleaseEvent(self, _event):
        self.held, self.alone = False, 0.0

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.SIZE / 2, self.SIZE / 2)
        size = min(self.age * 5, 1)
        p.scale(size, size)
        if self.kind != "bug":
            p.setPen(QPen(QColor("#714d68"), 1.5))
            if self.kind == "berry":
                p.setBrush(QColor("#f18ab2"))
                p.drawEllipse(QPointF(0, 3), 12, 12)
                p.setBrush(QColor("#79d5a5"))
                p.drawEllipse(QRectF(-3, -15, 11, 7))
            else:
                p.setBrush(QColor("#f6d88c"))
                points = [QPointF(math.sin(i * math.pi / 5) * (15 if i % 2 == 0 else 7),
                                  -math.cos(i * math.pi / 5) * (15 if i % 2 == 0 else 7))
                          for i in range(10)]
                p.drawPolygon(QPolygonF(points))
            return
        glow = QRadialGradient(QPointF(0, 5), 27)
        shine = 120 + int(50 * math.sin(self.age * 5))
        glow.setColorAt(0, QColor(241, 250, 140, shine))
        glow.setColorAt(1, QColor(241, 250, 140, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(0, 5), 27, 27)
        beat = 25 * math.sin(self.age * 70)
        p.setBrush(QColor(230, 240, 255, 150))
        for side in (-1, 1):
            p.save()
            p.translate(side * 3, -3)
            p.rotate(side * (48 + beat))
            p.drawEllipse(QPointF(0, -8), 4, 9)
            p.restore()
        p.setBrush(QColor("#f1fa8c"))
        p.drawEllipse(QPointF(0, 6), 5.5, 7)
        p.setBrush(QColor("#44475a"))
        p.drawEllipse(QPointF(0, -3), 5, 4.5)
        p.setBrush(QColor("#f8f8f2"))
        p.drawEllipse(QPointF(-2, -4), 1.5, 1.7)
        p.drawEllipse(QPointF(2, -4), 1.5, 1.7)


class PlayToken(QWidget):
    clicked = pyqtSignal()
    dropped = pyqtSignal(QPointF)
    SIZE = 52

    def __init__(self, kind, area, parent=None):
        super().__init__(parent, FLOATING)
        self.kind, self.area = kind, area
        self.offset = None
        self.age = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setMask(QRegion(1, 1, self.SIZE - 2, self.SIZE - 2, QRegion.RegionType.Ellipse))
        self.setWindowTitle("Volt's " + ("toy" if kind == "fetch" else "bubble"))
        self.setCursor(Qt.CursorShape.OpenHandCursor if kind == "fetch"
                       else Qt.CursorShape.PointingHandCursor)
        if kind == "bubble":
            self.float_timer = QTimer(self)
            self.float_timer.timeout.connect(self.float_step)
            self.float_timer.start(50)

    def float_step(self):
        self.age += 0.05
        self.update()

    def place(self, spot):
        x = max(self.area.left(), min(round(spot.x() - self.SIZE / 2), self.area.right() - self.SIZE + 1))
        y = max(self.area.top(), min(round(spot.y() - self.SIZE / 2), self.area.bottom() - self.SIZE + 1))
        self.move(x, y)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.offset = event.globalPosition() - QPointF(self.pos())

    def mouseMoveEvent(self, event):
        if self.kind == "fetch" and self.offset is not None:
            self.place(event.globalPosition() - self.offset + QPointF(self.SIZE / 2, self.SIZE / 2))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.offset is not None:
            self.offset = None
            if self.kind == "fetch":
                self.dropped.emit(QPointF(self.geometry().center()))
            else:
                self.clicked.emit()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.kind == "bubble":
            y = 2 * math.sin(self.age * 2.2)
            painter.translate(0, y)
            glow = QRadialGradient(QPointF(26, 24), 23)
            glow.setColorAt(0, QColor(219, 196, 255, 230))
            glow.setColorAt(0.65, QColor(160, 120, 230, 190))
            glow.setColorAt(1, QColor(104, 78, 166, 120))
            painter.setPen(QPen(QColor("#eadcff"), 1.5))
            painter.setBrush(glow)
            painter.drawEllipse(QRectF(5, 5, self.SIZE - 10, self.SIZE - 10))
            painter.setPen(QPen(QColor("#ffffff"), 2, cap=Qt.PenCapStyle.RoundCap))
            painter.drawArc(QRectF(13, 12, 23, 23), 45 * 16, 115 * 16)
        else:
            painter.setPen(QPen(QColor("#f3d8a6"), 2))
            painter.setBrush(QColor("#ffcf83"))
            painter.drawEllipse(QRectF(7, 7, 38, 38))
            painter.setPen(QPen(QColor("#81603f"), 2, cap=Qt.PenCapStyle.RoundCap))
            painter.setBrush(QColor("#fff1c8"))
            painter.drawEllipse(QRectF(16, 17, 19, 16))
            painter.setBrush(QColor("#9f7057"))
            painter.drawEllipse(QRectF(27, 13, 5, 5))
