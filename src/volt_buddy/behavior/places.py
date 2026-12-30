"""Where he can stand, on which window or monitor, and hiding in the corner."""
import math
from collections import namedtuple

from PyQt6.QtCore import QPointF

from volt_buddy.character.rig import ANCHOR as FEET
from volt_buddy.character.rig import CANVAS as SIZE
from volt_buddy.character.rig import DIP, clamp
from volt_buddy.computer.desktop import monitor_at, monitors
from volt_buddy.power import battery

HEADROOM = 206             # space he needs above a window to stand on it
HALF = 62                  # half the width of his sign
SLIP_SPEED = 2600          # how fast a window must be yanked to throw him off
SCALES = {"small": 0.8, "medium": 1.0, "large": 1.25}

# window is None for the bottom of the screen; origin is the window's own left edge
Perch = namedtuple("Perch", "window left right y origin")


class Places:
    def fit(self):
        """Match the canvas and clickable area to the chosen size."""
        self.scale = k = SCALES.get(self.settings.get("size"), 1.0)
        self.half, self.headroom = HALF * k, HEADROOM * k
        self.setFixedSize(math.ceil(SIZE * k), math.ceil(SIZE * k))
        self.rig.resize(k)
        self.clickable()

    def clickable(self):
        """Clicks land on Volt and, when enabled, his sign."""
        boxes = [(FEET.x() - 50, FEET.y() - 121, 100, 124)]  # Volt
        if self.rig.show_sign:
            boxes.insert(0, (FEET.x() - 64, FEET.y() - 181, 128, 60))
        if self.state == "tucked":
            boxes = [(FEET.x() - 54, FEET.y() - 121, 108, 121 - DIP)]
            if self.rig.show_sign and self.focus:
                boxes.insert(0, (FEET.x() - 64, FEET.y() - 181, 128, 60))
        self.desktop.catch_clicks_in(int(self.winId()),
                                     [[n * self.scale for n in box] for box in boxes])

    def above(self, height):
        """The spot this far above his feet, whatever his size."""
        return self.feet - QPointF(0, height * self.scale)

    def area(self, feet=None):
        """The monitor he's on, or would be on with his feet at this spot."""
        return monitor_at((self.feet if feet is None else feet) - QPointF(0, 75 * self.scale))

    def reach(self, feet):
        """How far left and right he can go from here, crossing onto monitors beside this one."""
        a = self.area(feet)
        left, right = a.left(), a.right()
        beside = [m for m in monitors()
                  if m.top() + 120 * self.scale <= feet.y() <= m.bottom() + 1]
        for m in sorted(beside, key=lambda m: m.left()):
            if m.left() <= right + 1:
                right = max(right, m.right())
        for m in sorted(beside, key=lambda m: m.right(), reverse=True):
            if m.right() >= left - 1:
                left = min(left, m.left())
        return left, right

    def floor(self, area=None):
        a = area or self.area()
        return Perch(None, a.left() + self.half, a.right() - self.half, a.bottom() + 1, 0)

    def on_screen(self, spot):
        a = self.area(spot)
        y = clamp(spot.y(), a.top() + self.headroom - 20, a.bottom() + 1)
        left, right = self.reach(QPointF(spot.x(), y))
        return QPointF(clamp(spot.x(), left + self.half, right - self.half), y)

    @staticmethod
    def monitor_of(window):
        """The monitor with the middle of this window's title bar."""
        return monitor_at(QPointF(window.x + window.width / 2, window.y + 20))

    def perch_on(self, window):
        """The top edge of a window, or None if Volt doesn't fit there."""
        a = self.monitor_of(window)
        left, right = self.reach(QPointF(window.x + window.width / 2, window.y))
        left = max(window.x, left) + self.half
        right = min(window.x + window.width, right) - self.half
        fits = (window.kind == "normal" and not window.maximized and not window.fullscreen
                and a.top() + self.headroom <= window.y <= a.bottom() - 20 and right - left >= 20)
        return Perch(window.id, left, right, window.y, window.x) if fits else None

    def landing_spot(self):
        return QPointF(clamp(self.fly_x, self.perch.left, self.perch.right), self.perch.y)

    def ceiling(self):
        """Where he hangs. He's upside down, so his toes are 120 pixels above his usual feet."""
        return self.floor()._replace(y=self.area().top() + 120 * self.scale)

    def place(self):
        """Move the canvas so Volt's feet land in the right spot."""
        x = round(self.feet.x() - FEET.x() * self.scale)
        y = max(round(self.feet.y() - FEET.y() * self.scale), self.area().top())
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    def ride(self, dt):
        """Stay on a window while it moves. Returns False if he comes off."""
        if self.perch.window is None or self.settings.get("stay"):
            return True
        window = self.desktop.window(self.perch.window)
        spot = self.perch_on(window) if window else None
        if spot is None:  # closed, minimized, maximized, or no room left
            self.perch = self.floor()
            self.rig.kick(squash=3, ear_l=-400, ear_r=400)
            self.interrupt()
            self.go("shock")
            return False
        now = (window.x, window.y)
        if self.last_ride:
            vx, vy = (now[0] - self.last_ride[0]) / dt, (now[1] - self.last_ride[1]) / dt
            if math.hypot(vx, vy) > SLIP_SPEED:
                self.last_ride = None
                self.say("Whoa!", 2)
                self.tumble(QPointF(vx * 0.35, -500))
                return False
        self.last_ride = now
        self.perch = spot
        self.feet = QPointF(clamp(spot.origin + self.offset, spot.left, spot.right), spot.y)
        return True

    def settle(self):
        """Stay exactly here, and remember it for next time."""
        self.feet = self.on_screen(self.feet)
        self.go("stand")
        self.settings["feet"] = [self.feet.x(), self.feet.y()]
        battery.save_settings(self.settings)

    def corner(self):
        """The nearest bottom corner."""
        floor = self.floor()
        middle = (floor.left + floor.right) / 2
        return QPointF(floor.right if self.feet.x() >= middle else floor.left, floor.y)

    def minimize(self):
        """Fly to the corner and duck down until only his eyes show."""
        self.cancel_game()
        self.interrupt()
        self.bug.hide()
        if self.dashboard.opened:
            self.dashboard.hide()
        self.perch = self.floor()
        self.launch(crouch=False, x=self.corner().x(), then=lambda: self.go("tucked"))

    def step_tucked(self, _dt):
        corner = self.corner()
        t = min((self.clock - self.since) / 0.45, 1)
        sink = t * t * (2.7 * t - 1.7)  # rises a little first, then ducks
        self.feet = corner + QPointF(0, DIP * self.scale * sink)

    def come_out(self):
        self.perch = self.floor()
        if self.settings.get("stay") and self.settings.get("feet"):
            spot = self.on_screen(QPointF(*self.settings["feet"]))
            self.perch = Perch(None, spot.x(), spot.x(), spot.y(), 0)
        self.say("I'm back!", 2.5)
        self.launch(crouch=False)
        self.rig.burst("spark", 14)

    def set_stay(self, stay):
        if stay and self.game is not None and self.game["kind"] == "fetch":
            self.cancel_game()
        self.settings["stay"] = stay
        spot = self.corner() if self.state == "tucked" else self.feet
        self.settings["feet"] = [spot.x(), spot.y()]
        battery.save_settings(self.settings)
        if self.state == "tucked":
            return
        if self.state == "wait":  # the menu is still open, so go when it closes
            self.relaunch = not stay
        elif not stay:
            self.perch = self.floor()
            self.launch()
