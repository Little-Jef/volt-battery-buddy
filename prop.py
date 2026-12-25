"""Small objects that appear on the desktop for Volt to play with."""
import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QWidget


class Stick(QWidget):
    """A USB stick that drops in, bounces, and pops away when it's done."""

    WIDTH, HEIGHT = 70, 200

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus
                         | Qt.WindowType.WindowTransparentForInput)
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
