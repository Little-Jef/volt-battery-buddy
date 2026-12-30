"""The moving parts of the dashboard: portraits of Volt, the countdown and trick previews."""
import math
import time
from datetime import date

from PyQt6.QtCore import (
    QEasingCurve,
    QParallelAnimationGroup,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
)
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PyQt6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from volt_buddy.character import outfits
from volt_buddy.character.prop import paint_trick_effects
from volt_buddy.character.rig import FACE, Rig
from volt_buddy.character.tricks import TRICK_BY_NAME, juggling_frame, trick_frame


class HeroCard(QFrame):
    """A small, self-contained backdrop for Volt's portrait."""

    def __init__(self):
        super().__init__(objectName="hero")
        self.setMinimumHeight(185)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(bounds, 18, 18)
        painter.setClipPath(path)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor("#372b50"))
        gradient.setColorAt(0.55, QColor("#29233d"))
        gradient.setColorAt(1, QColor("#22243a"))
        painter.fillPath(path, gradient)
        glow = QRadialGradient(QPointF(self.width() * 0.81, self.height() * 0.48),
                               self.height() * 0.72)
        glow.setColorAt(0, QColor(172, 132, 235, 85))
        glow.setColorAt(1, QColor(172, 132, 235, 0))
        painter.fillRect(bounds, glow)
        painter.setPen(QPen(QColor(210, 192, 245, 35), 1))
        center = QPointF(self.width() * 0.81, self.height() * 0.57)
        for radius in (65, 92, 119):
            painter.drawEllipse(center, radius, radius)
        painter.setPen(QPen(QColor(230, 215, 255, 115), 1.4, cap=Qt.PenCapStyle.RoundCap))
        for x, y, size in ((0.60, 0.20, 4), (0.94, 0.24, 5), (0.56, 0.75, 3), (0.92, 0.77, 3)):
            px, py = self.width() * x, self.height() * y
            painter.drawLine(QPointF(px - size, py), QPointF(px + size, py))
            painter.drawLine(QPointF(px, py - size), QPointF(px, py + size))
        painter.setClipping(False)
        painter.setPen(QPen(QColor("#67557f"), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)


class Portrait(QWidget):
    def __init__(self, settings):
        super().__init__()
        self.setFixedSize(170, 155)
        self.rig = Rig()
        self.appearance = None
        self.sync(settings)

    def sync(self, settings, mood=None, asleep=False):
        chosen = settings.get("outfit", "auto")
        outfit = (outfits.for_today(date.today()) if chosen == "auto"
                  else None if chosen == "none" else chosen)
        appearance = (outfit, settings.get("show_cable", False), mood, asleep)
        if appearance == self.appearance:
            return
        self.appearance = appearance
        self.rig.configure({**settings, "show_sign": False})
        self.rig.wear(outfit)
        self.rig.asleep = asleep
        self.rig.mood("grumpy" if mood == "grumpy" else "asleep" if asleep else
                      mood if mood == "cheerful" else "drowsy" if mood == "sleepy" else "calm")
        for key in FACE:
            self.rig.value[key] = self.rig.target[key]
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(85, 133)
        painter.scale(0.78, 0.78)
        self.rig.paint(painter)
        painter.end()


class CountdownDisplay(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(190, 60)
        self.current = QLabel("25:00", self, objectName="countdownValue")
        self.previous = QLabel(self, objectName="countdownValue")
        for label in (self.current, self.previous):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setGeometry(self.rect())
        self.previous.hide()
        self.animation = None

    def set_seconds(self, seconds):
        minutes, seconds = divmod(max(0, int(seconds)), 60)
        self.set_value(f"{minutes:02d}:{seconds:02d}")

    def set_value(self, value):
        if self.current.text() == value:
            return
        if self.animation is not None:
            self.animation.stop()
            self.animation.deleteLater()
        self.previous.hide()
        self.current.move(0, 0)
        old_value = self.current.text()
        self.previous.setText(old_value)
        self.previous.setGeometry(self.rect())
        self.previous.move(0, 0)
        self.previous.show()
        self.current.setText(value)
        self.current.setGeometry(self.rect())
        self.current.move(0, -self.height())
        self.current.show()
        self.current.raise_()

        self.animation = QParallelAnimationGroup(self)
        for label, start, end in (
                (self.previous, QPoint(0, 0), QPoint(0, self.height())),
                (self.current, QPoint(0, -self.height()), QPoint(0, 0))):
            animation = QPropertyAnimation(label, b"pos", self.animation)
            animation.setDuration(260)
            animation.setStartValue(start)
            animation.setEndValue(end)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            self.animation.addAnimation(animation)
        self.animation.finished.connect(self.previous.hide)
        self.animation.start()


class TrickPreview(QWidget):
    """A self-contained, explicitly started preview of the shared choreography."""

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.rig = Rig()
        self.name = None
        self.progress = 0.0
        self.gentle = False
        self.timer = QTimer(self, timeout=self.advance)
        self.timer.setInterval(33)
        self.setMinimumSize(200, 160)
        self.setAccessibleName("Trick preview")
        self.reset_rig()

    def reset_rig(self):
        self.rig = Rig()
        self.rig.configure(self.settings)
        chosen = self.settings.get("outfit", "auto")
        self.rig.wear(outfits.for_today(date.today()) if chosen == "auto"
                      else None if chosen == "none" else chosen)
        self.rig.mood("happy")

    def start(self, name):
        self.timer.stop()
        self.reset_rig()
        self.name, self.progress = name, 0.0
        self.gentle = bool(self.settings.get("reduced_motion", False))
        self.started = self.last_frame = time.monotonic()
        self.timer.start()
        self.update()

    def stop(self):
        self.timer.stop()
        self.name, self.progress = None, 0.0
        self.reset_rig()
        self.update()

    def advance(self):
        now = time.monotonic()
        elapsed = now - self.started
        self.progress = min(elapsed / TRICK_BY_NAME[self.name].duration, 1.0)
        t, rig = self.progress, self.rig
        frame = trick_frame(self.name, t, self.gentle)
        rig.whirl, rig.toss, rig.stride = frame.whirl, frame.toss, frame.stride
        rig.trick_opacity = frame.opacity
        if frame.spin is not None:
            rig.value["spin"] = frame.spin
            rig.target["spin"] = frame.spin
        airborne = TRICK_BY_NAME[self.name].airborne
        targets = dict(spread=0.9 if airborne else 0.35, tuck=1 if airborne else 0)
        if self.name == "flip":
            targets.update(spread=0.25, tuck=1)
        elif self.name == "whirl":
            targets.update(spread=0.65, tilt=5 * math.sin(math.pi * t))
        elif self.name == "juggle":
            beat = t * math.tau * (1.3 if self.gentle else 2.2)
            targets.update(spread=0.6 + 0.2 * math.sin(beat), lean=5 * math.sin(beat),
                           tilt=7 * math.sin(beat), nod=-5)
            rig.juggle = beat
            x, _, _ = juggling_frame(t, self.gentle)[0]
            rig.look = QPointF(x / 55, -0.8)
        elif self.name == "wingdance":
            beat = t * math.tau * (2 if self.gentle else 4)
            strength = 0.45 if self.gentle else 1
            rig.wingdance = beat, strength
            targets.update(spread=0.5 + 0.3 * math.sin(beat),
                           lean=12 * strength * math.sin(beat),
                           tilt=-10 * strength * math.sin(beat))
        elif self.name == "vanish":
            targets.update(spread=0.55, point=0.6, nod=-5)
        elif self.name == "swoop":
            targets.update(spread=1, power=0.55,
                           lean=math.sin(math.tau * t) * (8 if self.gentle else 24))
        rig.aim(**targets)
        rig.step(min(now - self.last_frame, 0.1))
        self.last_frame = now
        if t >= 1:
            self.stop()
        else:
            self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        background = QLinearGradient(0, 0, self.width(), self.height())
        background.setColorAt(0, QColor("#302540"))
        background.setColorAt(1, QColor("#211e31"))
        painter.setPen(QPen(QColor("#4c3b5f"), 1))
        painter.setBrush(background)
        painter.drawRoundedRect(QRectF(self.rect()), 12, 12)
        painter.setPen(QColor("#cdb7e7"))
        font = painter.font()
        font.setPixelSize(11)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRectF(14, 8, self.width() - 28, 20),
                         "PREVIEW" if self.name else "PREVIEW ON REQUEST")
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(193, 157, 231, 30))
        painter.drawEllipse(QPointF(self.width() / 2, self.height() - 12), 46, 5)
        extents = {"skywriting": (160, 330), "loop": (200, 350), "swoop": (240, 310),
                   "flip": (150, 310), "juggle": (130, 245), "toss": (120, 210)}
        width, height = extents.get(self.name, (120, 160))
        scale = min(0.9, (self.width() - 24) / (2 * width), (self.height() - 30) / height)
        painter.translate(self.width() / 2, self.height() - 15)
        painter.scale(scale, scale)
        if self.name:
            frame = trick_frame(self.name, self.progress, self.gentle)
            painter.save()
            painter.translate(frame.x, frame.y)
            self.rig.paint(painter)
            painter.restore()
            paint_trick_effects(painter, self.name, self.progress, self.gentle)
        else:
            self.rig.paint(painter)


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
