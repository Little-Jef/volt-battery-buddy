#!/usr/bin/env python3
"""Volt: a little bat who lives on your desktop and holds up your battery status.

Run:  python3 buddy.py
Click Volt for the panel, drag or throw him, or stroke his head with the mouse.

This file decides what Volt does. rig.py is how he looks and moves, desktop.py
is what he can sense about your windows, and panel.py is the pop-up.
"""
import math
import os
import random
import signal
import sys
import time
from collections import deque, namedtuple

from PyQt6.QtCore import QLockFile, QPointF, QRect, Qt, QTimer
from PyQt6.QtGui import QCursor, QPainter
from PyQt6.QtWidgets import QApplication, QWidget

import battery
from desktop import Desktop
from panel import Panel
from rig import ANCHOR as FEET
from rig import CANVAS as SIZE
from rig import Rig, clamp

HEADROOM = 206             # space he needs above a window to stand on it
HALF = 62                  # half the width of his sign
SLEEP_AFTER = 180          # seconds without mouse or keyboard
GRAVITY = 2600
SLIP_SPEED = 2600          # how fast a window must be yanked to throw him off
PET_DISTANCE = 170         # how much stroking counts as petting

# Things he does now and then while standing around, and how long they take.
FIDGETS = {"look_left": 1.7, "look_right": 1.7, "ear_flick": 0.5, "stretch": 2.0,
           "hop": 0.6, "read_sign": 1.8, "ruffle": 0.9}

# window is None for the bottom of the screen; origin is the window's own left edge
Perch = namedtuple("Perch", "window left right y origin")


class Buddy(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Volt")
        self.setFixedSize(SIZE, SIZE)
        self.setMouseTracking(True)

        self.desktop = Desktop()
        self.desktop.catch_clicks_in(int(self.winId()), [
            (FEET.x() - 64, FEET.y() - 181, 128, 60),   # the sign
            (FEET.x() - 50, FEET.y() - 121, 100, 124)])  # Volt
        self.settings = battery.load_settings()
        self.info = battery.read()

        self.rig = Rig()
        self.clock = 0.0
        self.state, self.since = "stand", 0.0
        self.act, self.act_start, self.act_time = None, 0.0, 0.0
        self.message, self.message_until = "", 0.0
        self.next_act, self.next_walk = 3.0, 8.0
        self.next_watch = self.next_sense = 0.0
        self.velocity = QPointF()
        self.offset = 0.0          # how far along the window he's standing
        self.walk_to = 0.0
        self.route = None          # start, height and duration of the current flight
        self.candidate, self.candidate_since = None, 0.0
        self.held_by, self.dragged, self.trail = None, False, deque(maxlen=8)
        self.stroke, self.petted_until, self.next_heart = 0.0, 0.0, 0.0
        self.stroke_at = None
        self.last_ride = None
        self.warned_low = False
        self.next_puff = self.next_log = 0.0
        self.cursor_distance = 1e9
        self.was_still = False
        self.last_push = 0.0       # when something last gave him a jolt
        self.away = 0.0            # seconds since you last touched the computer

        self.perch = self.floor()
        self.feet = QPointF(self.perch.right, self.perch.y)
        if self.settings.get("stay") and self.settings.get("feet"):
            self.feet = self.on_screen(QPointF(*self.settings["feet"]))
        self.before = QPointF(self.feet)
        self.place()

        self.panel = Panel(self.settings)
        self.panel.limit_changed.connect(self.limit_changed)
        self.panel.stay_changed.connect(self.set_stay)
        self.panel.quit_clicked.connect(QApplication.quit)

        self.say("Hi! I'm Volt")
        self.do("wake", 1.2)
        self.last_tick = time.monotonic()
        self.timer = QTimer(self, timeout=self.tick)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.start(16)

    # --- places to stand ------------------------------------------------
    def area(self):
        return QApplication.primaryScreen().availableGeometry()

    def floor(self):
        a = self.area()
        return Perch(None, a.left() + HALF, a.right() - HALF, a.bottom() + 1, 0)

    def on_screen(self, spot):
        a = self.area()
        return QPointF(clamp(spot.x(), a.left() + HALF, a.right() - HALF),
                       clamp(spot.y(), a.top() + HEADROOM - 20, a.bottom() + 1))

    def perch_on(self, window):
        """The top edge of a window, or None if Volt doesn't fit there."""
        a = self.area()
        left = max(window.x, a.left()) + HALF
        right = min(window.x + window.width, a.right()) - HALF
        fits = (window.kind == "normal" and not window.maximized and not window.fullscreen
                and a.top() + HEADROOM <= window.y <= a.bottom() - 20 and right - left >= 20)
        return Perch(window.id, left, right, window.y, window.x) if fits else None

    def landing_spot(self):
        return QPointF(clamp(self.feet.x() if self.route is None else self.route[3],
                             self.perch.left, self.perch.right), self.perch.y)

    def place(self):
        """Move the canvas so Volt's feet land in the right spot."""
        x = round(self.feet.x() - FEET.x())
        y = max(round(self.feet.y() - FEET.y()), self.area().top())
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    # --- changing what he's doing ---------------------------------------
    def go(self, state):
        if state not in ("walk", "sleep"):
            self.last_push = self.clock
        self.state, self.since = state, self.clock
        if state != "walk":
            self.rig.stride = None

    def do(self, act, seconds):
        self.act, self.act_start, self.act_time = act, self.clock, seconds

    def say(self, text, seconds=4):
        self.message, self.message_until = text, self.clock + seconds

    def launch(self, crouch=True):
        self.act = None
        self.route = None
        self.go("crouch")
        if not crouch:
            self.take_off()

    def take_off(self):
        gap = self.landing_spot() - self.feet
        distance = math.hypot(gap.x(), gap.y())
        self.route = (QPointF(self.feet), 40 + min(distance * 0.28, 170),
                      clamp(0.45 + distance / 900, 0.6, 2.1), self.feet.x())
        self.go("fly")
        self.rig.kick(squash=3.2)
        self.rig.burst("dust", 5, y=-2)

    def land(self):
        self.route = None
        self.feet = self.landing_spot()
        self.offset = self.feet.x() - self.perch.origin
        self.last_ride = None
        self.go("stand")
        self.rig.kick(squash=-5.5, swing=random.choice((-90, 90)), nod=-60)
        self.rig.burst("dust", 8, y=-2)
        self.next_walk = self.clock + random.uniform(6, 18)
        self.next_act = self.clock + random.uniform(2, 5)

    def tumble(self, velocity):
        self.act = None
        self.go("tumble")
        self.velocity = QPointF(clamp(velocity.x(), -2600, 2600), clamp(velocity.y(), -2200, 2200))
        self.bounces = 0

    # --- noticing things ------------------------------------------------
    def sense(self):
        old, self.info = self.info, battery.read()
        if self.info["plugged"] != old["plugged"]:
            if self.info["plugged"]:
                self.say("Yum, power!")
                self.last_push = self.clock
                self.do("zap", 0.6)
                self.rig.shake = 0.5
                self.rig.burst("spark", 22)
                self.rig.kick(squash=3, ear_l=-500, ear_r=500, spread=9)
            else:
                self.say("Unplugged!")
                self.do("unplugged", 1.6)
                self.rig.kick(squash=2, swing=120)
        if self.info["status"] == "Not charging" and old["status"] == "Charging":
            self.say("Charging paused")
            self.do("bliss", 2)
        low = self.info["percent"] <= 20 and not self.info["plugged"]
        if low and not self.warned_low:
            self.say("Feed me!", 10)
        self.warned_low = low
        if self.clock >= self.next_log:
            self.next_log = self.clock + 600
            battery.log_health(self.info["health"])
        if self.panel.opened:
            self.panel.refresh(self.info)

    def watch(self):
        """Follow the window you're using, and notice when you go away."""
        window = self.desktop.active()
        if window:
            hide = window.fullscreen
            if hide == self.isVisible():
                self.setVisible(not hide)
        self.away = self.desktop.idle_seconds()
        if self.away > SLEEP_AFTER and self.state == "stand" and not self.panel.opened:
            self.act = None
            self.go("sleep")
        if (self.state not in ("stand", "walk") or self.settings.get("stay")
                or self.panel.opened or self.act in ("zap", "unplugged")):
            return
        if window and window.kind == "other":  # a dialog or menu: stay put
            return
        wanted = (self.perch_on(window) if window and window.kind == "normal" else None)
        wanted = wanted or self.floor()
        if wanted.window == self.perch.window:
            if wanted.window is None and wanted != self.perch:  # the screen changed size
                self.perch = wanted
                self.launch()
            return
        if self.candidate != wanted.window or self.candidate_since is None:
            self.candidate, self.candidate_since = wanted.window, self.clock
        elif self.clock - self.candidate_since > 0.6:  # don't flit about during Alt+Tab
            self.candidate_since = None
            self.perch = wanted
            self.launch()

    def ride(self, dt):
        """Stay on a window while it moves. Returns False if he comes off."""
        if self.perch.window is None or self.settings.get("stay"):
            return True
        window = self.desktop.window(self.perch.window)
        spot = self.perch_on(window) if window else None
        if spot is None:  # closed, minimized, maximized, or no room left
            self.perch = self.floor()
            self.rig.kick(squash=3, ear_l=-400, ear_r=400)
            self.do("startled", 0.4)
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

    # --- time -----------------------------------------------------------
    def tick(self):
        now = time.monotonic()
        dt, self.last_tick = min(now - self.last_tick, 0.25), now
        self.step(max(dt, 0.001))
        pace = self.pace()
        if self.timer.interval() != pace:
            self.timer.setInterval(pace)
        if self.isVisible():
            still = self.state in ("stand", "sleep") and not self.rig.busy()
            if still and self.was_still:
                self.update(QRect(68, 10, 154, 204))  # just Volt, not the empty space around him
            else:
                self.update()
            self.was_still = still

    def pace(self):
        """Milliseconds between frames. Slower when little is moving, to save battery."""
        if not self.isVisible():
            return 500
        saving = self.info["percent"] <= 20 and not self.info["plugged"]
        travelling = self.state not in ("stand", "sleep") or self.velocity.manhattanLength() > 5
        if travelling or self.held_by is not None:
            return 33 if saving or self.state == "walk" else 16
        if self.clock - self.last_push < 0.7:  # just clicked, landed or startled
            return 16
        if self.state == "sleep":
            return 200
        if self.rig.busy() or self.act or self.clock < self.petted_until:
            return 33
        if self.cursor_distance < 260:
            return 50
        return 130 if self.away < 30 else 250

    def step(self, dt):
        self.clock += dt
        if self.clock >= self.next_sense:
            self.next_sense = self.clock + 1
            self.sense()
        if self.clock >= self.next_watch:
            self.next_watch = self.clock + (0.5 if self.state != "sleep" else 1.0)
            self.watch()
        getattr(self, "step_" + self.state)(dt)

        moved = (self.feet - self.before) / dt
        self.before = QPointF(self.feet)
        change = moved - self.velocity
        if self.state != "tumble":
            self.velocity = moved
        self.rig.moved(change.x(), change.y())
        self.pose(dt)
        self.rig.step(dt)
        self.place()

    def step_stand(self, dt):
        if not self.ride(dt):
            return
        busy = self.panel.opened or self.clock < self.petted_until
        if self.act and self.clock - self.act_start >= self.act_time:
            self.act = None
            # Nobody watching? Then there's no need to show off.
            self.next_act = self.clock + random.uniform(5, 13) * (1 if self.away < 30 else 3)
        elif not self.act and not busy and self.clock > self.next_act:
            act = random.choice(list(FIDGETS))
            self.do(act, FIDGETS[act])
            if act == "ear_flick":
                self.rig.kick(**{random.choice(("ear_l", "ear_r")): random.choice((-420, 420))})
            elif act == "hop":
                self.rig.kick(squash=-3)
        if not busy and not self.act and not self.settings.get("stay") \
                and self.clock > self.next_walk and self.perch.right - self.perch.left > 60:
            self.walk_to = clamp(self.feet.x() + random.choice((-1, 1)) * random.uniform(70, 280),
                                 self.perch.left, self.perch.right)
            self.go("walk")
            self.rig.stride = 0.0

    def step_walk(self, dt):
        if not self.ride(dt):
            return
        gap = self.walk_to - self.feet.x()
        ramp = min((self.clock - self.since) / 0.3, abs(gap) / 24, 1)
        pace = 78 * max(ramp, 0.2)
        if abs(gap) < 2 or self.panel.opened or self.clock < self.petted_until:
            self.go("stand")
            self.next_walk = self.clock + random.uniform(15, 40) * (1 if self.away < 30 else 3)
            return
        self.feet += QPointF(math.copysign(min(pace * dt, abs(gap)), gap), 0)
        self.offset = self.feet.x() - self.perch.origin
        self.rig.stride = (self.rig.stride + dt * pace / 36) % 1

    def step_crouch(self, _dt):
        if self.clock - self.since > 0.24:
            self.take_off()

    def step_shock(self, _dt):  # a cartoon pause in mid-air before he realizes
        if self.clock - self.since > 0.4:
            self.launch(crouch=False)

    def step_fly(self, _dt):
        if self.perch.window is not None:  # the window may move, or go, while he's on his way
            window = self.desktop.window(self.perch.window)
            self.perch = (self.perch_on(window) if window else None) or self.floor()
        start, rise, duration, _x = self.route
        t = min((self.clock - self.since) / duration, 1)
        ease = t * t * (3 - 2 * t)
        end = self.landing_spot()
        lift_start, lift_end = start - QPointF(0, rise), end - QPointF(0, rise * 0.9)
        u = 1 - ease
        self.feet = (start * u ** 3 + lift_start * (3 * u * u * ease)
                     + lift_end * (3 * u * ease * ease) + end * ease ** 3)
        if t >= 1:
            self.land()

    def step_held(self, _dt):
        pass  # the mouse is in charge

    def step_tumble(self, dt):
        a = self.area()
        v = self.velocity
        v.setY(v.y() + GRAVITY * dt)
        v *= math.exp(-0.35 * dt)
        self.feet += v * dt
        left, right, bottom = a.left() + 45, a.right() - 45, a.bottom() + 1
        if not left <= self.feet.x() <= right:
            self.feet.setX(clamp(self.feet.x(), left, right))
            v.setX(-v.x() * 0.55)
            self.rig.kick(squash=2)
            self.rig.burst("spark", 6, x=-40 if v.x() > 0 else 40)
        if self.feet.y() < a.top() + 130:
            self.feet.setY(a.top() + 130)
            v.setY(abs(v.y()) * 0.4)
        age = self.clock - self.since
        if self.feet.y() >= bottom:
            self.feet.setY(bottom)
            hard = v.y()
            self.rig.kick(squash=-clamp(hard / 170, 2, 7))
            self.rig.burst("dust", 9, y=-2)
            v.setY(-hard * 0.42)
            v.setX(v.x() * 0.6)
            self.bounces += 1
            if hard < 420 or self.bounces >= 3:
                self.velocity = QPointF()
                self.go("dizzy")
                self.unwind()
                return
        elif age > 0.75 and self.bounces == 0 and bottom - self.feet.y() > 260:
            self.unwind()  # high enough to catch himself
            self.rig.kick(spread=10, squash=2)
            self.launch(crouch=False)
            return
        self.velocity = v

    def unwind(self):
        """Forget full turns, so he straightens up the short way round."""
        self.rig.value["spin"] = (self.rig.value["spin"] + 180) % 360 - 180

    def step_dizzy(self, _dt):
        if self.clock - self.since > 2.0:
            self.rig.kick(tilt=300)
            if self.settings.get("stay"):
                self.settle()
            else:
                self.launch()

    def step_sleep(self, dt):
        if not self.ride(dt):
            return
        if self.clock >= self.next_puff:
            self.next_puff = self.clock + 1.6
            self.rig.burst("zzz", 1, x=58, y=-74)
        if self.desktop.idle_seconds() < 1:
            self.go("stand")
            self.do("stretch", FIDGETS["stretch"])

    def settle(self):
        """Stay exactly here, and remember it for next time."""
        self.feet = self.on_screen(self.feet)
        self.go("stand")
        self.settings["feet"] = [self.feet.x(), self.feet.y()]
        battery.save_settings(self.settings)

    # --- body language --------------------------------------------------
    def pose(self, dt):
        """Pick a mood and joint targets for whatever is going on."""
        rig, info = self.rig, self.info
        plugged = info["plugged"]
        grounded = self.state in ("stand", "walk", "sleep")
        low = info["percent"] <= 20 and not plugged
        rig.asleep, rig.dizzy = self.state == "sleep", self.state == "dizzy"
        droop = 14 if low else 0
        aim = dict(lean=0, spin=0, squash=0, hop=0, turn=0, nod=0, tilt=0, ear_l=-droop,
                   ear_r=droop, swing=0, spread=0, power=0, tuck=0,
                   glow=1 if plugged else 0, plug=1 if plugged and grounded else 0)
        mood = "worried" if low else "calm"
        rig.flap_rate = 3.0

        cursor = QPointF(QCursor.pos()) - (self.feet - QPointF(0, 75))
        distance = max(math.hypot(cursor.x(), cursor.y()), 1)
        self.cursor_distance = distance
        rig.look = cursor / distance * min(distance / 90, 1)
        if distance < 420:
            aim["turn"] = clamp(cursor.x() / 260, -0.6, 0.6)

        v = self.velocity
        if self.state == "walk":
            way = math.copysign(1, self.walk_to - self.feet.x())
            aim.update(turn=way, lean=way * 4, hop=2.5 * abs(math.sin(math.tau * rig.stride)),
                       tilt=3 * math.sin(math.tau * rig.stride))
            rig.look = QPointF(way * 0.8, 0.1)
        elif self.state == "crouch":
            aim.update(squash=-0.26, spread=0.7, ear_l=-22, ear_r=22, nod=-3)
            mood = "focused"
            rig.look = QPointF(clamp((self.perch.left - self.feet.x()) / 300, -1, 1), -0.5)
        elif self.state == "fly":
            braking = (self.clock - self.since) / self.route[2] > 0.8
            climbing = clamp(-v.y() / 500, 0, 1)
            aim.update(spread=1, tuck=0 if braking else 1, turn=clamp(v.x() / 350, -1, 1),
                       spin=0 if braking else clamp(v.x() * 0.032, -26, 26),
                       power=1 if braking else 0.55 + 0.45 * climbing,
                       squash=clamp(math.hypot(v.x(), v.y()) / 9000, 0, 0.08))
            rig.flap_rate = 5.2 if braking else 3.4 + 1.8 * climbing
            rig.look = QPointF(clamp(v.x() / 400, -1, 1), clamp(v.y() / 500, -1, 1))
            mood = "focused" if not braking else "happy"
        elif self.state == "held":
            fast = min(math.hypot(v.x(), v.y()) / 1200, 1)
            aim.update(spin=clamp(-v.x() * 0.03, -38, 38), tuck=0.3, spread=0.35 + 0.65 * fast,
                       power=0.25 + 0.6 * fast)
            rig.flap_rate = 3 + 4 * fast
            mood = "surprised" if fast > 0.35 else "curious"
        elif self.state == "tumble":
            rig.value["spin"] += clamp(v.x() * 0.55, -620, 620) * dt
            rig.speed["spin"] = 0
            aim.update(spin=rig.value["spin"], spread=0.9, power=0.7, tuck=0.4)
            rig.flap_rate = 7
            mood = "surprised"
        elif self.state == "dizzy":
            sway = math.sin((self.clock - self.since) * 5)
            aim.update(lean=7 * sway, tilt=-9 * sway, ear_l=-20, ear_r=20, spread=0.2)
            mood = "dizzy"
        elif self.state == "shock":
            aim.update(spread=0.9, squash=0.1, ear_l=-10, ear_r=10)
            rig.look = QPointF(0, 1)
            mood = "surprised"
        elif self.state == "sleep":
            aim.update(squash=-0.07, nod=-6, ear_l=-28, ear_r=28, tilt=5)
            mood = "asleep"

        if self.state == "stand":
            if self.perch.window is not None:  # surf the window he's standing on
                aim["lean"] = clamp(v.x() * 0.012, -16, 16)
                fast = min(math.hypot(v.x(), v.y()) / 1100, 1)
                if fast > 0.15:
                    aim.update(spread=fast, squash=-0.1 * fast)
                    mood = "surprised" if fast > 0.6 else "happy"
            if self.act:
                mood = self.pose_act(aim, mood)
            if self.clock < self.petted_until:
                side = clamp(cursor.x() / 40, -1, 1)
                aim.update(tilt=side * 11, ear_l=-30, ear_r=30, nod=2, turn=side * 0.3)
                mood = "bliss"
                if self.clock > self.next_heart:
                    self.next_heart = self.clock + 0.35
                    rig.burst("heart", 1, x=random.choice((-46, 46)), y=-88)
            elif self.panel.opened and not self.act:
                mood = "happy"
        if plugged and grounded and info["status"] == "Charging" and random.random() < dt * 2.2:
            rig.burst("charge")
        rig.aim(**aim)
        rig.mood(mood)
        rig.show(*self.sign_text(), info["percent"])

    def pose_act(self, aim, mood):
        t = (self.clock - self.act_start) / self.act_time
        swell = math.sin(math.pi * clamp(t, 0, 1))
        act, rig = self.act, self.rig
        if act in ("look_left", "look_right"):
            way = -1 if act == "look_left" else 1
            aim.update(turn=way * 0.95, tilt=way * 7)
            rig.look = QPointF(way, -0.15)
            return "curious"
        if act == "stretch":
            aim.update(spread=1.05 * swell, squash=0.13 * swell, nod=4 * swell,
                       ear_l=-26 * swell, ear_r=26 * swell)
            return "yawn" if 0.15 < t < 0.8 else mood
        if act == "hop":
            aim.update(hop=26 * swell, spread=0.7 * swell, tuck=swell)
            return "happy"
        if act == "read_sign":
            aim.update(nod=5, tilt=-5)
            rig.look = QPointF(0.1, -1)
            return "worried" if self.info["percent"] <= 30 else "curious"
        if act == "ruffle":
            aim.update(spread=0.45, power=0.35)
            rig.flap_rate = 7
            return "bliss"
        if act == "wake":
            aim.update(spread=swell, hop=12 * swell, power=0.4 * swell)
            return "happy"
        if act == "zap":
            aim.update(spread=0.9, squash=0.12, ear_l=-6, ear_r=6)
            if t > 0.9:
                self.do("yum", 1.8)
            return "surprised"
        if act == "yum":
            aim.update(hop=14 * abs(math.sin(t * math.pi * 3)) * (1 - t), spread=0.6 * swell,
                       tilt=8 * math.sin(t * math.pi * 6) * (1 - t))
            return "bliss" if t > 0.45 else "happy"
        if act == "unplugged":
            aim.update(turn=-0.9, tilt=-6, ear_l=-20, ear_r=20)
            rig.look = QPointF(-1, 0.8)
            return "surprised" if t < 0.35 else "worried"
        if act == "clicked":
            aim.update(spread=0.8 * swell)
            return "happy"
        if act == "startled":
            return "surprised"
        return act if act == "bliss" else mood

    def sign_text(self):
        if self.clock < self.message_until:
            return self.message, ""
        info = self.info
        pages = [{"Discharging": "On battery", "Not charging": "Plugged in"}.get(
            info["status"], info["status"]), f"Health {info['health']}%"]
        if info["hours"] is not None:
            tail = "left" if not info["plugged"] else "to full"
            pages.append(f"{battery.format_hours(info['hours'])} {tail}")
        if self.settings.get("limit") in ("80", "70"):
            pages.append(f"Limit {self.settings['limit']}%")
        return f"{info['percent']}%", pages[int(self.clock / 8) % len(pages)]

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Draw at the exact spot, not the nearest whole pixel, so slow moves look smooth.
        p.translate(self.feet - QPointF(self.pos()))
        self.rig.paint(p)

    # --- mouse ----------------------------------------------------------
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
            self.act = None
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
            self.say("Wheee!", 2)
            self.tumble(speed)
        elif self.settings.get("stay"):
            self.settle()
        else:
            self.launch(crouch=False)

    def throw_speed(self):
        now = time.monotonic()
        recent = [(t, s) for t, s in self.trail if now - t < 0.12]
        if len(recent) < 2 or recent[-1][0] - recent[0][0] < 0.005:
            return QPointF()
        return (recent[-1][1] - recent[0][1]) / (recent[-1][0] - recent[0][0])

    def feel(self, spot):
        """Stroking his head back and forth counts as petting. Passing by doesn't."""
        x, y = spot.x() - FEET.x(), spot.y() - FEET.y()
        if self.stroke_at is None or self.clock - self.stroke_at[1] > 0.4:
            self.stroke = 0.0
        elif abs(x) < 46 and -112 < y < -34:
            self.stroke += abs(x - self.stroke_at[0])
        self.stroke_at = (x, self.clock)
        if self.stroke > PET_DISTANCE and self.state in ("stand", "walk"):
            if self.clock > self.petted_until:
                self.rig.kick(squash=-2)
            self.petted_until = self.clock + 1.1

    def leaveEvent(self, _event):
        self.stroke_at = None

    def clicked(self):
        self.last_push = self.clock
        self.rig.kick(squash=-6.5, swing=random.choice((-110, 110)))
        self.rig.burst("spark", 18)
        if self.state == "stand":
            self.do("clicked", 0.7)
        if self.panel.opened:
            self.panel.pop_close()
            return
        self.panel.refresh(self.info)
        self.panel.refresh_chart()
        self.panel.pop_open()

    def called(self):
        """The icon was opened while he's already here."""
        self.say("I'm right here!")
        self.last_push = self.clock
        self.rig.burst("spark", 18)
        if self.state in ("stand", "sleep"):
            self.go("stand")
            self.do("wake", 1.2)

    # --- settings from the panel ----------------------------------------
    def limit_changed(self, mode):
        self.say("Auto limit" if mode == "auto" else f"Limit: {mode}%")
        self.do("yum", 1.4)

    def set_stay(self, stay):
        self.settings["stay"] = stay
        self.settings["feet"] = [self.feet.x(), self.feet.y()]
        battery.save_settings(self.settings)
        if not stay:
            self.perch = self.floor()
            self.launch()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("battery-buddy")
    app.setQuitOnLastWindowClosed(False)
    battery.DATA.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(battery.DATA / "buddy.lock"))
    if not lock.tryLock(100):
        print("Volt is already running.")
        found, pid, _host, _name = lock.getLockInfo()
        if found:
            os.kill(pid, signal.SIGUSR1)  # ask him to show himself
        return
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    buddy = Buddy()
    signal.signal(signal.SIGUSR1, lambda *_: buddy.called())
    buddy.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
