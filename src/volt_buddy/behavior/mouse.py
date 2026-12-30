"""Clicks, strokes, drags and throws."""
import math
import random
import time

from PyQt6.QtCore import QPointF, Qt

from volt_buddy.behavior.shared import FIDGETS
from volt_buddy.character.rig import ANCHOR as FEET

PET_DISTANCE = 170         # how much stroking counts as petting


class Mouse:
    def contextMenuEvent(self, _event):
        self.show_menu()

    def enterEvent(self, _event):
        if self.state == "tucked":  # look up straight away
            self.timer.setInterval(16)

    def mouseDoubleClickEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self.attention()
        self.click_due = None
        self.held_by = None
        if self.dashboard.opened:
            self.dashboard.hide()
        if self.state in ("stand", "walk"):
            self.feel_event("trick")
        self.do_trick()

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self.held_by, self.dragged = event.globalPosition() - self.feet, False
        self.pressed_at = event.globalPosition()
        self.trail.clear()

    def mouseMoveEvent(self, event):
        spot = event.globalPosition()
        if self.held_by is None:
            self.feel(event.position())
            return
        if not self.dragged and (spot - self.pressed_at).manhattanLength() > 8:
            self.dragged = True
            self.attention()
            self.interrupt()
            self.route = None
            self.last_ride = None
            self.go("held")
            self.rig.kick(squash=2.5)
        if self.dragged:
            self.feet = spot - self.held_by
            self.trail.append((time.monotonic(), spot))

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self.held_by is None:
            return
        self.held_by = None
        if not self.dragged:
            self.clicked()
            return
        speed = self.throw_speed()
        if math.hypot(speed.x(), speed.y()) > 650:
            self.say("Wheee!" if self.feel_event("throw") == "throw" else "Too much!", 2)
            self.tumble(speed)
        elif self.settings.get("stay"):
            self.settle()
        else:
            self.fly_back()

    def throw_speed(self):
        now = time.monotonic()
        recent = [(t, s) for t, s in self.trail if now - t < 0.12]
        if len(recent) < 2 or recent[-1][0] - recent[0][0] < 0.005:
            return QPointF()
        return (recent[-1][1] - recent[0][1]) / (recent[-1][0] - recent[0][0])

    def feel(self, spot):
        """Stroking his head back and forth counts as petting. Passing by doesn't."""
        x, y = spot.x() / self.scale - FEET.x(), spot.y() / self.scale - FEET.y()
        if self.stroke_at is None or self.clock - self.stroke_at[1] > 0.4:
            self.stroke = 0.0
        elif abs(x) < 46 and -112 < y < -34:
            self.stroke += abs(x - self.stroke_at[0])
        self.stroke_at = (x, self.clock)
        if self.stroke > PET_DISTANCE and self.state in ("stand", "walk"):
            self.attention()
            if self.clock > self.petted_until:
                self.rig.kick(squash=-2)
                self.feel_event("pet")
            self.petted_until = self.clock + 1.1

    def leaveEvent(self, _event):
        self.stroke_at = None

    def clicked(self):
        self.last_push = self.clock
        self.attention()
        if self.state in ("sleep", "hang"):
            self.wake()
            return
        if self.state == "tucked":
            self.come_out()
            return
        self.rig.kick(squash=-6.5, swing=random.choice((-110, 110)))
        self.rig.burst("spark", 18)
        if self.state == "stand":
            self.do("clicked", 0.7)
        self.click_due = self.clock + 0.24

    def called(self):
        """The icon was opened while he's already here."""
        self.say("I'm right here!")
        self.last_push = self.clock
        self.rig.burst("spark", 18)
        if self.state == "tucked":
            self.come_out()
        elif self.state in ("sleep", "hang"):
            self.wake()
        elif self.state == "stand" and self.act in (None, *FIDGETS):
            self.do("wake", 1.2)
