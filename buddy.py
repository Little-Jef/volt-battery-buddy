#!/usr/bin/env python3
"""Volt: a little bat who lives on your desktop and holds up your battery status.

Run:  python3 buddy.py
Click Volt for the panel, double-click for a trick, right-click for the menu.
Drag or throw him, or stroke his head with the mouse. Minimized, he hides in
the corner: hover to see the battery, click to bring him back.

This file decides what Volt does. rig.py is how he looks and moves, desktop.py
is what he can sense about your windows, and panel.py is the pop-up.
"""
import math
import os
import random
import signal
import sys
import textwrap
import time
from collections import deque, namedtuple
from datetime import date, datetime

from PyQt6.QtCore import QLockFile, QPointF, QRect, QSocketNotifier, Qt, QTimer
from PyQt6.QtGui import QCursor, QPainter
from PyQt6.QtWidgets import QApplication, QWidget

import battery
import battery_limit
import night
import outfits
import remote
from desktop import FLOATING, Desktop, monitor_at, monitors
from menu import Item, Menu
from mind import Mind
from panel import OUTFITS, Panel
from prop import Bug, Stick
from rig import ANCHOR as FEET
from rig import CANVAS as SIZE
from rig import DIP, Rig, clamp
from senses import Senses

HEADROOM = 206             # space he needs above a window to stand on it
HALF = 62                  # half the width of his sign
SLEEP_AFTER = 180          # seconds without mouse or keyboard
GRAVITY = 2600
SLIP_SPEED = 2600          # how fast a window must be yanked to throw him off
BEDTIME, MORNING = 23, 6    # hours of the day (bedtime can be changed in the panel)
NAP_AT_NIGHT = 60          # he nods off sooner after bedtime
HOT, COOL = 82, 72         # Celsius: starts and stops feeling the heat
SURGE_EVERY, SURGE_TIME = 12, 2.6  # seconds between waves of charging sparks, and how long
SCALES = {"small": 0.8, "medium": 1.0, "large": 1.25}
# Energy: how long between fidgets, between walks, and before he gets bored (in seconds)
ENERGY = {"calm": (2.5, 3, math.inf), "normal": (1, 1, 600), "playful": (0.55, 0.5, 240)}
NOTE_TIME, NOTE_PAGE = 8, 3.5   # seconds a message stays up, and each part of a long one
WAYLAND_NOTE = ["You're using Wayland,", "so I can't see most windows", "or your mouse. Sorry!"]
NIGHT_ASK, NIGHT_WAIT, NIGHT_PAUSE = 6, 120, 5  # seconds: see mind_the_night
FOCUS = 25                 # minutes, unless you ask for something else
TRICKS = ("flip", "whirl", "toss", "loop")
BEAT = 1.9                 # dance moves a second. He can't hear the music, only that there is some
PET_DISTANCE = 170         # how much stroking counts as petting

# Things he does now and then while standing around, and how long they take.
FIDGETS = {"look_left": 1.7, "look_right": 1.7, "ear_flick": 0.5, "stretch": 2.0,
           "hop": 0.6, "read_sign": 1.8, "ruffle": 0.9, "hack": 4.6, "festive": 1.8, "huff": 2.2,
           "dance": 8.4}
# Which fidgets are likelier in each mood. The last four only happen when they make sense.
FAVOURITES = {"sleepy": ("stretch",) * 6, "cheerful": ("hop", "hop", "ruffle", "ruffle"),
              "grumpy": ("huff",) * 5, "content": ()}
FESTIVE = {"santa": ("Ho ho ho!", "snow"), "party": ("Woohoo!", "spark"), "witch": ("Boo!", "spark")}
HACKS = (("whoami", "volt"), ("sudo nap", "zzz... granted"), ("ping bugs", "3 tasty replies"),
         ("ls ~/snacks", "bugs/ more_bugs/"), ("cat fish.txt", "I'm a bat"),
         ("./volt --cute", "100% complete"), ("ssh the-moon", "connected"),
         ("nmap my-belly", "open for food"))

# window is None for the bottom of the screen; origin is the window's own left edge
Perch = namedtuple("Perch", "window left right y origin")


def distance_to(a, b):
    return math.hypot(a.x() - b.x(), a.y() - b.y())


# How much he cares about each event (higher goes first), and for how many seconds.
REACTIONS = {"usb": (5, 30), "gadget": (5, 30), "offline": (4, 30), "online": (4, 30), "belly": (3, 60),
             "hot": (3, 10), "bedtime": (2, 600), "ping": (1, 4), "music": (1, 20)}


class Buddy(QWidget):
    def __init__(self):
        super().__init__(None, FLOATING)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Volt")
        self.setMouseTracking(True)

        self.desktop = Desktop()
        self.settings = battery.load_settings()
        self.info = battery.read()

        self.rig = Rig()
        self.rig.configure(self.settings)
        self.plugged_at = 0.0
        self.clock = 0.0
        self.state, self.since = "stand", 0.0
        self.fit()
        self.act, self.act_start, self.act_time, self.act_then = None, 0.0, 0.0, None
        self.message, self.message_until = ("", "", ""), 0.0
        self.notes = deque()       # messages from the volt command, still to be shown
        self.note, self.note_since, self.note_until = [], 0.0, 0.0  # the one on his sign, in parts
        self.focus = None          # the focus timer: "work" or "break", when it began, and its end
        self.nags, self.next_nag = 0, 0.0
        self.card = None           # the checklist for the night, while it's open
        self.plan = None           # what you chose on it, while the limit is being lowered
        self.closing = None        # {window: name} still to close, since when, and what's next
        self.good_night = None     # when to turn the screen off or sleep, and which
        self.queue = {}            # events waiting for a reaction: name -> (when, details)
        self.after_landing = None
        self.fly_x = 0.0
        self.to_ceiling = False
        self.stick, self.stick_offset, self.drive_name = Stick(), 0.0, ""
        self.bug = Bug()
        self.trick, self.trick_from = "", QPointF()
        self.last_attention = 0.0
        self.click_due = None      # a single click waits briefly, in case it's a double
        self.napping = False       # sent to bed from the menu, so only a click wakes him
        self.chase_until, self.chase_side, self.caught = 0.0, 1, None
        self.look_at = None        # a spot on the screen that caught his eye
        self.last_ping = -99.0
        self.mind = Mind(battery.DATA / "mind.json")
        self.mind.pass_time(time.time())
        fed = self.settings.get("bugs_eaten", 0)  # he was counting these before he had a memory
        self.mind.memory["treats"] = max(self.mind.memory["treats"], fed)
        self.feeling = "content"
        self.hack = HACKS[0]
        self.rig.wear(self.outfit_now())
        self.menu = None
        self.hovering = self.relaunch = False  # while the menu is open: in the air, off his perch
        self.peeking = False       # hidden, but holding up his sign
        self.heat, self.hot, self.next_fan, self.next_warm = None, False, 0.0, 0.0
        self.night = False
        self.senses = Senses()
        self.offline, self.lost_at = not self.senses.online, None
        self.senses.online_changed.connect(self.network_changed)
        self.senses.drive_added.connect(lambda name: self.react("usb", name))
        self.senses.drive_named.connect(self.drive_named)
        self.senses.drive_removed.connect(self.drive_removed)
        self.senses.gadget_added.connect(lambda kind: self.react("gadget", kind))
        self.senses.gadget_removed.connect(self.gadget_removed)
        self.senses.power_changed.connect(self.power_changed)
        self.senses.locked.connect(self.set_locked)
        self.senses.music_changed.connect(self.music_changed)
        self.music_stopped = -99.0
        if self.senses.music:
            self.music_changed(True)
        self.locked = self.frozen = False
        self.cursor, self.cursor_moved = QPointF(), -99.0
        self.next_act, self.next_walk = 3.0, 8.0
        self.next_watch = self.next_sense = self.next_lift = 0.0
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
        self.next_limit_warning = 0.0
        self.next_puff = self.next_log = 0.0
        self.cursor_distance = 1e9
        self.was_still = False
        self.last_push = 0.0       # when something last gave him a jolt
        self.away = 0.0            # seconds since you last touched the computer

        self.feet = QPointF(QApplication.primaryScreen().geometry().center())
        self.perch = self.floor()
        self.feet = QPointF(self.perch.right, self.perch.y)
        if self.settings.get("stay") and self.settings.get("feet"):
            self.feet = self.on_screen(QPointF(*self.settings["feet"]))
        if self.settings.get("minimized"):
            self.feet = self.corner() + QPointF(0, DIP * self.scale)
            self.state = "tucked"
            self.rig.value["away"] = 1.0
            self.clickable()
        self.before = QPointF(self.feet)
        self.place()

        self.panel = Panel(self.settings)
        self.panel.limit_changed.connect(self.limit_changed)
        self.panel.stay_changed.connect(self.set_stay)
        self.panel.setting_changed.connect(self.setting_changed)
        self.panel.thermometer = self.senses.temperature
        self.panel.origin = lambda: self.above(149)
        self.panel.quit_clicked.connect(self.leave)
        self.panel.helper_ended.connect(self.limit_lowered)

        self.panel.about = lambda: self.mind.about(self.hour(), self.settings.get("bedtime", BEDTIME),
                                                    self.today())
        self.say("Hi! I'm Volt")
        self.do("wake", 1.2)
        self.greet()
        self.last_tick = time.monotonic()
        self.timer = QTimer(self, timeout=self.tick)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.start(16)

    # --- size -----------------------------------------------------------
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
        if self.settings.get("show_sign", True):
            boxes.insert(0, (FEET.x() - 64, FEET.y() - 181, 128, 60))
        if self.state == "tucked":
            boxes = [(FEET.x() - 54, FEET.y() - 121, 108, 121 - DIP)]
        self.desktop.catch_clicks_in(int(self.winId()),
                                     [[n * self.scale for n in box] for box in boxes])

    def above(self, height):
        """The spot this far above his feet, whatever his size."""
        return self.feet - QPointF(0, height * self.scale)

    # --- places to stand ------------------------------------------------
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

    # --- changing what he's doing ---------------------------------------
    def go(self, state):
        if state not in ("walk", "sleep"):
            self.last_push = self.clock
        old, self.state, self.since = self.state, state, self.clock
        if "tucked" in (old, state) and old != state:
            self.settings["minimized"] = state == "tucked"
            battery.save_settings(self.settings)
            self.clickable()
        if state != "walk":
            self.rig.stride = None

    def do(self, act, seconds, then=None):
        """Perform something for a while, then optionally call the next step."""
        self.act, self.act_start, self.act_time, self.act_then = act, self.clock, seconds, then

    def say(self, text, seconds=4, small="", icon=""):
        self.message, self.message_until = (text, small, icon), self.clock + seconds

    def interrupt(self):
        """Drop whatever he was busy with."""
        self.rig.whirl = self.rig.toss = 0.0
        self.napping = False
        self.act = self.act_then = self.after_landing = self.look_at = None
        self.to_ceiling = False
        self.stick.leave()

    def launch(self, crouch=True, x=None, then=None, ceiling=False):
        if then is None:
            self.interrupt()
        self.act = self.act_then = None
        self.after_landing, self.to_ceiling = then, ceiling
        self.fly_x = self.feet.x() if x is None else x
        self.route = None
        self.go("crouch")
        if not crouch:
            self.take_off()

    def fly_back(self, crouch=False):
        """Return to his window, or land on whichever monitor he's ended up on."""
        if self.perch.window is None:
            self.perch = self.floor()
        self.launch(crouch=crouch)

    def take_off(self):
        gap = self.landing_spot() - self.feet
        distance = math.hypot(gap.x(), gap.y())
        self.route = (QPointF(self.feet), 40 + min(distance * 0.28, 170),
                      clamp(0.45 + distance / 900, 0.6, 2.1))
        self.go("fly")
        self.rig.kick(squash=3.2)
        self.rig.burst("dust", 5, y=-2)

    def land(self):
        self.route = None
        self.feet = self.landing_spot()
        self.offset = self.feet.x() - self.perch.origin
        self.last_ride = None
        if self.to_ceiling:
            self.go("hang")
            self.unwind()
            self.rig.kick(spin=90, swing=random.choice((-120, 120)))
            return
        self.go("stand")
        self.rig.kick(squash=-5.5, swing=random.choice((-90, 90)), nod=-60)
        self.rig.burst("dust", 8, y=-2)
        self.next_walk = self.clock + random.uniform(6, 18)
        self.next_act = self.clock + random.uniform(2, 5)
        then, self.after_landing = self.after_landing, None
        if then:
            then()

    def tumble(self, velocity):
        self.interrupt()
        self.go("tumble")
        self.velocity = QPointF(clamp(velocity.x(), -2600, 2600), clamp(velocity.y(), -2200, 2200))
        self.bounces = 0

    # --- noticing things ------------------------------------------------
    def sense(self):
        old, self.info = self.info, battery.read()
        if self.info["plugged"] != old["plugged"]:
            self.plugged_at = self.clock
            if self.state == "tucked":  # keep it subtle
                self.rig.kick(ear_l=-300, ear_r=300)
            elif self.info["plugged"]:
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
        full = self.info["status"] in ("Not charging", "Full", "Discharging") and self.info["plugged"]
        if full and old["status"] == "Charging":
            self.react("belly")
        low = self.info["percent"] <= 20 and not self.info["plugged"]
        if low and not self.warned_low:
            self.say("Feed me!", 10)
        self.warned_low = low
        limit = self.settings.get("limit")
        if battery.past_limit(self.info, limit) and self.clock >= self.next_limit_warning:
            self.next_limit_warning = self.clock + 900
            self.say(f"Past {limit}%!", 12, "Limit not working")
            if self.state in ("stand", "walk"):
                self.rig.kick(squash=3, ear_l=-400, ear_r=400)
        self.feel_heat()
        if self.clock >= self.next_log:
            self.next_log = self.clock + 600
            if self.info["health"]:
                battery.log_health(self.info["health"])
            self.mind.pass_time(time.time())
            self.mind.changed = True
            self.mind.save()
        if self.panel.opened:
            self.panel.refresh(self.info)

    def react(self, name, details=None):
        """Remember an event. He gets to it as soon as he's free."""
        self.queue[name] = (self.clock, details)
        if name == "usb" and self.state in ("sleep", "hang"):
            self.wake()

    def next_reaction(self):
        """Start on the most important event that's still fresh. False if there isn't one."""
        self.queue = {name: event for name, event in self.queue.items()
                      if self.clock - event[0] < REACTIONS[name][1]}
        if not self.queue:
            return False
        name = max(self.queue, key=lambda n: REACTIONS[n][0])
        _when, details = self.queue.pop(name)
        getattr(self, "react_" + name)(details)
        return True

    # --- the volt command -----------------------------------------------
    def listen(self):
        """Take requests from the volt command."""
        try:
            self.door = remote.listen()
        except OSError as problem:  # he's fine without it
            print("The volt command won't work:", problem, file=sys.stderr)
            return
        self.bell = QSocketNotifier(self.door.fileno(), QSocketNotifier.Type.Read, self)
        self.bell.activated.connect(lambda: remote.answer(self.door, self.told))

    def told(self, command, text=None, *_):
        """Do what the volt command asks. Returns whether he could, and what to print."""
        orders = {"say": self.told_say, "trick": self.told_trick, "outfit": self.told_outfit,
                  "hide": self.told_hide, "show": self.told_show, "status": self.told_status,
                  "focus": self.told_focus, "goodnight": self.told_goodnight}
        if command not in orders:
            return False, "Volt doesn't know that one. He may need a restart after an update."
        if command != "status":
            self.last_push = self.clock
            self.timer.setInterval(16)
        return orders[command](text)

    def told_say(self, text):
        text = " ".join("".join(c if c.isprintable() else " " for c in text or "").split())
        if not text:
            return False, "What should he say?"
        if len(self.notes) >= 20:
            return False, "Volt has 20 messages waiting already."
        if len(text) > 240:
            text = text[:237] + "..."
        self.notes.append(textwrap.wrap(text, 44))
        return True, ""

    def told_trick(self, name):
        if name is not None and name not in TRICKS:
            return False, f"He can do: {', '.join(TRICKS)}"
        if self.state in ("sleep", "hang"):
            self.wake()
        if self.state not in ("stand", "walk", "crouch", "fly") or self.to_ceiling:
            return False, ("Volt is hiding. Bring him back with: volt show" if self.state == "tucked"
                           else "Volt is busy. Try again in a moment.")
        if name == "loop" and self.state in ("stand", "walk") and not self.can_loop():
            return False, "He needs more room above him for a loop."
        self.when_landed(lambda: self.do_trick(None if name == "loop" and not self.can_loop() else name))
        return True, ""

    def told_outfit(self, name):
        names = [value for value, _label in OUTFITS]
        if name is None:
            return True, f"He has: {', '.join(names)}. Chosen: {self.settings.get('outfit', 'auto')}"
        if name not in names:
            return False, f"He has: {', '.join(names)}"
        self.panel.choices["outfit"].select(name)
        self.panel.set_option("outfit", name)
        return True, ""

    def told_hide(self, _text):
        if self.menu or self.held_by is not None:
            return False, "Volt is busy. Try again in a moment."
        if self.state != "tucked":
            self.minimize()
        return True, ""

    def told_show(self, _text):
        if self.state == "tucked":
            self.come_out()
        else:
            self.called()
        return True, ""

    def told_focus(self, text):
        if text == "stop":
            if not self.focus:
                return False, "The timer isn't running."
            self.stop_focus()
            return True, ""
        try:
            minutes = int(text or FOCUS)
        except ValueError:
            minutes = 0
        if not 1 <= minutes <= 180:
            return False, "Give him 1 to 180 minutes, or: volt focus stop"
        if self.menu or self.held_by is not None:
            return False, "Volt is busy. Try again in a moment."
        self.start_focus(minutes)
        return True, f"Focusing for {minutes} min. To stop early: volt focus stop"

    def told_goodnight(self, _text):
        if self.menu or self.closing or self.good_night:
            return False, "Volt is busy. Try again in a moment."
        self.prepare_night()
        return True, "Look at the list on your screen. Nothing closes until you say so."

    def told_status(self, _text):
        doing = {"sleep": "asleep", "hang": "asleep upside down", "tucked": "hiding in the corner",
                 "walk": "going for a walk", "fly": "flying", "chase": "chasing your mouse",
                 "hunt": "catching a bug", "dizzy": "dizzy"}.get(self.state, "here")
        if self.act == "dance":
            doing = "dancing"
        elif self.rig.headphones and doing == "here":
            doing = "listening to music"
        if self.focus:
            left, label = self.focus_page()[:2]
            doing += f", {label.lower()} timer has {left} left"
        return True, f"Volt: {doing}, feeling {self.feeling}"

    def hold_up(self):
        """Start the message on his sign from the beginning."""
        self.note_since = self.clock
        self.note_until = self.clock + max(NOTE_TIME, NOTE_PAGE * len(self.note))

    def show_notes(self):
        """Hold up each message until you've had time to read it, however long you're away."""
        if self.note and (self.away > 10 or not self.isVisible()):
            self.hold_up()
        elif self.clock >= self.note_until:
            self.note = []
        if self.notes and not self.note:
            self.note = self.notes.popleft()
            self.hold_up()
            self.last_push = self.clock
            self.rig.burst("spark", 18)
            self.rig.kick(squash=-3, ear_l=-260, ear_r=260)
            if self.state == "stand" and self.act in (None, *FIDGETS):
                self.do("tada", 1.1)

    def mention_wayland(self):
        """Explain once, after saying hello, why he doesn't chase the mouse or sit on windows."""
        if (self.clock > 7 and os.environ.get("WAYLAND_DISPLAY")
                and not self.settings.get("told_wayland")):
            self.settings["told_wayland"] = True
            battery.save_settings(self.settings)
            self.notes.append(list(WAYLAND_NOTE))

    # --- getting ready for the night ------------------------------------
    def prepare_night(self):
        """Show the checklist. Nothing is closed until you press its button."""
        if self.card or self.closing or self.good_night:
            return
        if self.panel.opened:
            self.panel.pop_close()
        can_lower = "70" in battery_limit.options() and self.settings.get("limit") != "70"
        self.card = night.NightCard(self.settings, self.desktop, can_lower)
        self.card.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.card.destroyed.connect(self.card_gone)
        self.card.chosen.connect(self.start_night)
        self.card.open_near(self.above(75))

    def card_gone(self):
        self.card = None

    def start_night(self, windows, lower, ending):
        """The limit goes first, as it needs you there to type a password."""
        if not lower:
            self.close_programs(windows, ending)
        elif self.panel.job:
            self.card.wait("Volt is still checking the limit. Try again in a moment.", False)
        else:
            self.plan = windows, ending
            self.card.wait("Waiting for your password...", True)
            self.panel.run_helper("70")

    def limit_lowered(self, worked):
        plan, self.plan = self.plan, None
        if plan is None:
            return
        if worked:
            self.close_programs(*plan)
        elif self.card:
            self.card.wait("The limit wasn't changed, so nothing was closed. Try again, "
                           "or untick the battery line.", False)

    def close_programs(self, windows, ending):
        if self.card:
            self.card.close()
        for window in windows:
            self.desktop.close(window)
        self.closing = dict(windows), self.clock, ending, False
        self.say("Tidying up", 4)

    def mind_the_night(self):
        """Wait for programs to close. If one stays open, leave the screen on so you can save."""
        if self.good_night and self.clock >= self.good_night[0]:
            ending, self.good_night = self.good_night[1], None
            if ending == "sleep":
                night.sleep_now()
            elif not self.desktop.turn_screen_off():
                self.notes.append(["I can't turn off", "the screen here"])
        if not self.closing:
            return
        windows, since, ending, asked = self.closing
        still = self.desktop.open_windows() & windows.keys()
        if not still:
            self.closing = None
            self.good_night = self.clock + NIGHT_PAUSE, ending
            self.say("Good night!", NIGHT_PAUSE)
            self.when_landed(self.nap)
        elif not asked and self.clock > since + NIGHT_ASK:
            self.closing = windows, since, ending, True
            self.notes.append([windows[min(still)], "is still open.", "Unsaved work?"])
        elif self.clock > since + NIGHT_WAIT:
            self.closing = None
            self.notes.append(["Some programs", "are still open, so", "I left it all on"])

    # --- the focus timer ------------------------------------------------
    @staticmethod
    def seconds():
        """Real time. His own clock stops while the screen is off."""
        return time.monotonic()

    @property
    def working(self):
        return self.focus is not None and self.focus[0] == "work"

    @property
    def hushed(self):
        """No wandering, chasing or dancing."""
        return self.working or bool(self.settings.get("quiet"))

    def start_focus(self, minutes=FOCUS):
        """Keep time, sitting quietly in the corner."""
        now = self.seconds()
        self.focus = ("work", now, now + minutes * 60)
        self.queue.pop("music", None)
        self.say("Let's focus!", 3)
        if self.state != "tucked" and not self.settings.get("stay"):
            self.bug.hide()
            self.perch = self.floor()
            self.launch(crouch=False, x=self.corner().x())
        elif self.state in ("sleep", "hang"):
            self.wake()

    def stop_focus(self):
        self.focus = None
        self.say("Timer stopped", 3)

    def focus_page(self):
        kind, _start, end = self.focus
        return (f"{max(math.ceil((end - self.seconds()) / 60), 1)} min",
                "Focus" if kind == "work" else "Break", "")

    def focus_done(self):
        """How far along the timer is, in percent."""
        _kind, start, end = self.focus
        return round(clamp((self.seconds() - start) / (end - start), 0, 1) * 100)

    def mind_the_timer(self):
        if not self.focus:
            return
        kind, start, end = self.focus
        now = self.seconds()
        if kind == "work" and now >= end:
            rest = clamp((end - start) / 5, 60, 900)  # 5 minutes after 25
            if now < end + rest:
                self.focus = ("break", end, end + rest)
                self.nags, self.next_nag = 0, now + 90
                self.notes.appendleft(["Time for a break!"])
            else:  # the computer was locked, so you've already had one
                self.focus = None
                self.notes.appendleft(["Focus time done!"])
            self.celebrate()
        elif kind == "break" and now >= end:
            self.focus = None
            self.notes.appendleft(["Break's over. Ready?"])
        elif (kind == "break" and now >= self.next_nag and self.nags < 3 and self.away < 20
                and self.state == "stand" and not self.hushed):
            self.nags, self.next_nag = self.nags + 1, now + 75
            self.say(("Go stretch!", "Look outside!", "Still here?!")[self.nags - 1], 5)
            self.interrupt()
            self.do("huff", FIDGETS["huff"])

    def celebrate(self):
        self.last_push = self.clock
        self.rig.burst("spark", 40, y=-100)
        if self.state in ("sleep", "hang"):
            self.wake()
        if self.state in ("stand", "walk", "crouch", "fly") and not self.to_ceiling:
            self.when_landed(lambda: self.do_trick("flip"))

    # --- feelings and clothes -------------------------------------------
    def feel_event(self, name):
        """Something nice or not so nice happened. Returns what he made of it."""
        now = time.time()
        self.mind.pass_time(now)
        was = self.feeling
        name = self.mind.feel(name, now)
        self.update_feeling()
        if was == "grumpy" and self.feeling != "grumpy":
            self.say("Okay, friends!", 3)
            self.rig.burst("heart", 4, y=-88)
        self.mind.save()
        return name

    def update_feeling(self):
        self.feeling = self.mind.mood(self.hour(), self.settings.get("bedtime", BEDTIME))

    def greet(self):
        """Say hello the first time he sees you each day."""
        away = self.mind.meet(self.today(), time.time())
        if away == 0:
            return
        self.mind.save()
        self.update_feeling()
        hello = outfits.greeting(self.today())
        if hello:
            self.say(hello, 6)
        elif away is not None:
            hour = self.hour()
            self.say("I missed you!" if away > 2 else "Good morning!" if hour < 12
                     else "Good afternoon!" if hour < 18 else "Good evening!", 5)
            if self.mind.memory["bond"] > 0.35:
                self.rig.burst("heart", 5, y=-88)

    @staticmethod
    def today():
        return date.today()

    def outfit_now(self):
        chosen = self.settings.get("outfit", "auto")
        if chosen == "auto":
            return outfits.for_today(self.today())
        return None if chosen == "none" else chosen

    def dress(self):
        """Change clothes if needed, with a twirl if he's free to do one."""
        outfit = self.outfit_now()
        if outfit == self.rig.outfit:
            return
        self.rig.wear(outfit)
        self.rig.burst("snow" if outfit == "santa" else "spark", 22,
                       color=outfits.NEON if outfit == "hacker" else None)
        if self.state in ("stand", "walk"):
            self.do_trick("whirl")
        if outfit == "hacker":
            self.say("I'm in.", 3)

    def next_outfit(self):
        order = ["santa", "hacker", "none"]
        worn = self.rig.outfit or "none"
        at = order.index(worn) if worn in order else -1
        value = order[(at + 1) % 3]
        self.panel.choices["outfit"].select(value)
        self.panel.set_option("outfit", value)

    # --- playing --------------------------------------------------------
    def attention(self):
        self.last_attention = self.clock

    def can_loop(self):
        return not self.settings.get("stay") and self.feet.y() - self.area().top() > 460 * self.scale

    def do_trick(self, name=None):
        """A flip, a pirouette, a sign toss, or a loop through the air."""
        if self.state in ("sleep", "hang"):
            self.wake()
            return
        if self.state not in ("stand", "walk"):
            return
        choices = [trick for trick in TRICKS if trick != "loop" or self.can_loop()]
        self.trick = name or random.choice([c for c in choices if c != self.trick])
        self.interrupt()
        self.trick_from = QPointF(self.feet)
        self.go("trick")
        self.rig.kick(squash=-4)

    def step_trick(self, _dt):
        seconds = {"flip": 0.95, "whirl": 1.1, "toss": 0.9, "loop": 1.7}[self.trick]
        t = (self.clock - self.since - 0.18) / seconds
        rig, start = self.rig, self.trick_from
        if t < 0:
            return
        if t >= 1:
            rig.whirl = rig.toss = 0.0
            self.unwind()
            self.feet = QPointF(start)
            self.go("stand")
            rig.kick(squash=-4.5)
            rig.burst("spark", 14)
            if self.trick in ("flip", "loop"):
                rig.burst("dust", 7, y=-2)
            self.do("tada", 1.1)
            return
        ease = t * t * (3 - 2 * t)
        if self.trick == "flip":
            self.feet = start - QPointF(0, 105 * self.scale * math.sin(math.pi * t))
            rig.value["spin"], rig.speed["spin"] = -360 * ease, 0
        elif self.trick == "whirl":
            rig.whirl = 3 * ease
        elif self.trick == "toss":
            rig.toss = t
        else:
            angle, radius = math.tau * ease, 115 * self.scale
            self.feet = start + QPointF(radius * math.sin(angle), radius * (math.cos(angle) - 1))
            rig.value["spin"], rig.speed["spin"] = -360 * ease, 0

    def steer(self, target, dt, limit=900):
        """Fly smoothly towards a moving spot, leaning into it."""
        pull = (target - self.feet) * 22 - self.velocity * 7.5
        speed = self.velocity + pull * min(dt, 0.04)
        fast = math.hypot(speed.x(), speed.y())
        if fast > limit:
            speed *= limit / fast
        self.feet += speed * dt

    def start_chase(self, seconds=9):
        """Follow the mouse around, always staying a polite distance from it."""
        if self.state in ("sleep", "hang"):
            self.wake()
            return
        if self.state not in ("stand", "walk") or self.settings.get("stay"):
            return
        self.interrupt()
        self.feel_event("play")
        self.caught = None
        self.chase_until = self.clock + seconds
        self.chase_side = 1 if self.feet.x() > self.cursor.x() else -1
        self.say("Gonna getcha!", 2.5)
        self.go("chase")
        self.rig.kick(squash=3)

    def step_chase(self, dt):
        if self.panel.opened or self.clock > self.chase_until:
            self.fly_back()
            return
        still = self.clock - self.cursor_moved
        if self.caught is None and still > 1.3 and self.clock - self.since > 2:
            self.caught = self.clock
            self.say("Got you!", 2.5)
            self.rig.burst("heart", 3, y=-95)
            self.chase_until = self.clock + 1.8
        gap = (84 if self.caught else 135) * self.scale
        area = monitor_at(self.cursor)
        if self.cursor.x() + self.chase_side * gap > area.right() - self.half:
            self.chase_side = -1
        elif self.cursor.x() + self.chase_side * gap < area.left() + self.half:
            self.chase_side = 1
        bob = 7 * math.sin(self.clock * 5)
        self.steer(self.on_screen(self.cursor + QPointF(self.chase_side * gap, 75 * self.scale + bob)), dt)

    def release_bug(self):
        """Let a firefly out. Feed it to him, or he'll catch it himself."""
        if self.state in ("sleep", "hang"):
            self.wake()
        area = self.area()
        way = 1 if self.feet.x() < area.center().x() else -1
        self.bug.appear(QPointF(self.feet.x() + way * random.uniform(230, 380),
                                max(self.feet.y() - random.uniform(150, 260), area.top() + 150)))
        self.say("Ooh, a snack!", 2.5)

    def mind_the_bug(self):
        if not self.bug.isVisible():
            return
        if self.state in ("stand", "walk", "hunt", "chase") and self.act != "munch":
            gap = self.bug.spot - self.above(62)
            if math.hypot(gap.x(), gap.y()) < (46 if self.state == "hunt" else 58) * self.scale:
                self.eat()
                return
        if self.state == "stand" and self.act in (None, *FIDGETS) and self.bug.alone > 7:
            if self.settings.get("stay"):
                self.bug.home = self.above(62)  # it wanders to him instead
            else:
                self.interrupt()
                self.go("hunt")
                self.rig.kick(squash=3)

    def step_hunt(self, dt):
        if not self.bug.isVisible() or self.bug.held or self.clock - self.since > 8:
            self.bug.alone = 0.0
            self.fly_back()
            return
        self.steer(self.bug.spot + QPointF(0, 62 * self.scale), dt, 700)

    def eat(self):
        self.bug.hide()
        self.attention()
        self.settings["bugs_eaten"] = self.settings.get("bugs_eaten", 0) + 1
        battery.save_settings(self.settings)
        self.feel_event("treat")
        count = self.settings["bugs_eaten"]
        self.say("Yum!", 4, f"{count} bug{'s' if count != 1 else ''} eaten")
        self.rig.kick(squash=-3)
        if self.state in ("hunt", "chase"):
            self.go("snack")
        else:
            self.go("stand")
        self.do("munch", 1.7)

    def step_snack(self, _dt):  # chewing in mid-air
        self.feet += QPointF(0, 0.5 * math.sin(self.clock * 7))
        if self.clock - self.since > 1.7:
            self.launch(crouch=False)

    def nap(self):
        if self.state in ("stand", "walk"):
            self.interrupt()
            self.napping = True
            self.mind.rest()
            self.go("sleep")

    @property
    def energy(self):
        if self.working:
            return ENERGY["calm"]
        return ENERGY.get(self.settings.get("energy"), ENERGY["normal"])

    def setting_changed(self, name):
        value = self.settings[name]
        if name in ("show_cable", "show_sign", "show_percent"):
            self.rig.configure(self.settings)
            if name == "show_sign":
                self.clickable()
        elif name == "outfit":
            self.dress()
        elif name == "dance":
            self.wear_headphones()
        elif name == "quiet":
            self.say("Shhh..." if value else "Playtime!", 3)
        elif name == "energy":
            self.say({"calm": "Taking it easy", "playful": "Let's play!"}.get(value, "Feeling good"), 3)
            self.next_act = self.next_walk = self.clock + 4
        elif name == "bedtime":
            self.say("No bedtime!" if value is None else "Good night plan", 3)
            self.check_time()
        elif name == "size":
            self.say({"small": "Eep, tiny!", "large": "ROAR!"}.get(value, "Just right"), 3)
            self.fit()
            if self.state == "tucked":
                return
            self.rig.kick(squash=5)
            if self.settings.get("stay"):
                self.settle()
            else:
                self.perch = self.floor()
                self.launch(crouch=False)

    def leave(self):
        if self.panel.job:  # don't disappear halfway through changing the charge limit
            self.say("One moment", 3, "Changing limit")
            return
        QApplication.quit()

    # --- the menu -------------------------------------------------------
    def show_menu(self):
        """Stop, take a bow, and open the menu beside him."""
        if self.menu or self.held_by is not None:
            return
        self.attention()
        self.click_due = None
        resting = self.state in ("sleep", "hang")
        hidden = self.state == "tucked"
        if resting:
            things = [Item("Wake up", "wake", self.wake)]
        elif hidden:
            things = [Item("Bring him back", "return", self.come_out)]
        else:
            things = [Item("Do a trick", "trick", lambda: self.when_landed(self.do_trick)),
                      Item("Release a bug", "bug", self.release_bug),
                      Item("Chase my mouse", "chase", lambda: self.when_landed(self.start_chase),
                           enabled=not self.settings.get("stay")),
                      Item("Take a nap", "nap", lambda: self.when_landed(self.nap))]
        switches = [Item("Quiet mode", "quiet", self.panel.quiet.setChecked,
                         bool(self.settings.get("quiet"))),
                    Item("Stay here", "stay", self.panel.stay.setChecked,
                         bool(self.settings.get("stay")))]
        if not hidden and not resting:
            things.append(Item("Change outfit", "outfit", lambda: self.when_landed(self.next_outfit)))
        rest = [Item("Stop the timer", "focus", self.stop_focus) if self.focus else
                Item(f"Focus for {FOCUS} minutes", "focus", self.start_focus),
                Item("Get ready for the night", "nap", self.prepare_night,
                     enabled=not (self.card or self.closing or self.good_night)),
                Item("Battery panel", "battery", self.toggle_panel)]
        if not hidden:
            rest.append(Item("Minimize to corner", "minimize", self.minimize))
        rest.append(Item("Quit Volt", "quit", self.leave))
        tail, hours = battery.time_left(self.info, self.settings.get("limit"))
        state = ("charging" if self.info["status"] == "Charging" else
                 "plugged in" if self.info["plugged"] else "on battery")
        note = f"{self.info['percent']}%, {state}"
        if hours is not None:
            note += f", {battery.format_hours(hours)} {tail}"
        self.menu = Menu("Volt", note, [things, switches, rest])
        self.menu.closed.connect(self.menu_closed)
        if resting or hidden:
            self.rig.kick(ear_l=-260, ear_r=260)
        else:
            self.stop_here()
        reach = 122 if self.state == "wait" and self.hovering else 78  # leave room for his wings
        self.menu.open_beside(self.above(85 if hidden else 75), reach * self.scale, self.area())
        self.menu_side = self.menu.right_side
        self.timer.setInterval(16)

    def stop_here(self):
        """Hold still until the menu closes, hovering if he was in the air."""
        if self.state == "trick" and (self.trick in ("whirl", "toss") or self.settings.get("stay")):
            self.feet = QPointF(self.trick_from)  # his feet never really left this spot
            self.state = "stand"
        self.relaunch = self.state not in ("stand", "walk")
        self.hovering = self.relaunch and self.state not in ("crouch", "dizzy")
        if self.state == "trick" or self.hovering:
            self.unwind()
        self.interrupt()
        self.petted_until = 0.0
        self.go("wait")
        self.rig.kick(squash=-4, swing=random.choice((-90, 90)))

    def step_wait(self, dt):
        if self.menu is None:
            self.menu_closed()
        elif not self.relaunch and not self.ride(dt):
            self.menu.fold()  # his window went away

    def menu_closed(self):
        self.menu = None
        if self.state != "wait":
            return
        if self.settings.get("stay"):
            self.settle()
        elif self.relaunch:
            self.launch(crouch=False)
        else:
            self.go("stand")
            self.next_walk = max(self.next_walk, self.clock + 4)

    def when_landed(self, action):
        """Do it now, or as soon as he's back on his feet."""
        if self.state in ("fly", "crouch"):
            self.after_landing = action
        else:
            action()

    def react_gadget(self, kind):
        self.react_usb("New USB!", kind)

    def gadget_removed(self, kind):
        self.queue.pop("gadget", None)
        self.stick.leave()
        self.say("Bye bye!", 3, kind, "usb")

    def react_usb(self, name, note="Found a drive"):
        """A stick drops in nearby. He spots it, flies over, and has a good look."""
        self.drive_name = name
        room_right, room_left = self.perch.right - self.feet.x(), self.feet.x() - self.perch.left
        way = 1 if room_right > room_left else -1
        room = max(room_right, room_left)
        far = room > 200 and not self.settings.get("stay")
        x = self.feet.x() + way * (min(room, 380) if far else 92 * self.scale)
        self.stick_offset = x - self.perch.origin
        self.stick.drop(QPointF(x, self.feet.y()))

        def inspect():
            self.say(self.drive_name, 6, note, "usb")
            self.do("inspect", 4.2, self.finish_inspecting)

        if far:
            self.do("spot", 1.1, lambda: self.launch(x=x - way * 88 * self.scale, then=inspect))
        else:
            self.do("spot", 1.1, inspect)

    def finish_inspecting(self):
        self.stick.leave()
        self.do("yum", 1.2)

    def drive_named(self, name):
        self.drive_name = name
        if self.act == "inspect":
            self.say(name, 5, "Found a drive", "usb")
        elif "usb" in self.queue:
            self.queue["usb"] = (self.queue["usb"][0], name)

    def drive_removed(self):
        self.queue.pop("usb", None)
        self.stick.leave()
        self.say("Bye bye!", 3, "Drive removed", "usb")

    def react_offline(self, _details):
        self.say("No signal", 5, "Looking...", "no-wifi")
        self.do("search", 3.2)
        self.rig.kick(ear_l=-300, ear_r=300)

    def react_online(self, _details):
        self.say("Online!", 4, "Signal is back", "wifi")
        self.rig.burst("spark", 20)
        self.do("yum", 1.8)

    def react_belly(self, _details):
        self.say("So full!", 5, f"Stopped at {self.info['percent']}%")
        self.do("belly", 4)

    def react_hot(self, _details):
        self.do("fan", 3.5)

    def react_bedtime(self, _details):
        self.say("Bedtime", 5, "So sleepy...", "moon")
        self.do("stretch", 2.4)

    def react_ping(self, spot):
        self.look_at = spot
        self.rig.kick(ear_l=260, ear_r=-260, squash=1.5)
        self.do("ping", 1.8)

    def power_changed(self):
        self.next_sense = 0.0  # look at the battery straight away

    def set_locked(self, locked):
        self.locked = locked
        if not locked:
            self.timer.setInterval(16)

    def network_changed(self, online):
        if online:
            self.lost_at = None
            if self.offline:
                self.offline = False
                self.react("online")
        else:
            self.lost_at = self.clock  # short drops while switching networks don't count

    def music_changed(self, playing):
        if not playing:
            self.music_stopped = self.clock
        elif self.clock - self.music_stopped > 10:  # not between two songs
            self.react("music")
        self.wear_headphones()

    def wear_headphones(self):
        """On while there's music, and off once it has been quiet for a moment."""
        music = self.senses.music or self.clock - self.music_stopped < 3
        wanted = bool(music and self.settings.get("dance", True))
        if wanted != self.rig.headphones:
            self.rig.listen(wanted)
            self.rig.kick(squash=-2, ear_l=-200, ear_r=200)
        if self.act == "dance" and not self.can_dance():
            self.act = None

    def can_dance(self):
        return (self.rig.headphones and not self.hushed and not self.hot
                and (self.info["percent"] > 20 or self.info["plugged"]))

    def react_music(self, _details):
        if self.can_dance():
            self.say("Ooh, music!", 3)
            self.do("dance", FIDGETS["dance"])

    def feel_heat(self):
        if self.clock < self.next_warm:
            return
        self.next_warm = self.clock + 5
        now = self.senses.temperature()
        if now is None:
            return
        # Averaged over about 20 seconds, since brief spikes are normal.
        self.heat = now if self.heat is None else self.heat + (now - self.heat) * 0.25
        self.hot = self.heat > (COOL if self.hot else HOT)
        if self.hot and self.clock > self.next_fan:
            self.next_fan = self.clock + 14
            self.react("hot")

    @staticmethod
    def hour():
        return datetime.now().hour

    def check_time(self):
        hour = self.hour()
        bedtime = self.settings.get("bedtime", BEDTIME)
        if bedtime is None:
            night = False
        elif bedtime < MORNING:  # midnight
            night = bedtime <= hour < MORNING
        else:
            night = hour >= bedtime or hour < MORNING
        if night and not self.night:
            self.react("bedtime")
        self.night = night
        self.update_feeling()
        self.dress()
        if (self.mind.memory["seen"] != self.today().isoformat() and hour >= MORNING
                and self.state == "stand" and self.away < 5):
            self.greet()

    def wake(self):
        self.napping = False
        if self.state == "hang":
            self.perch = self.floor()
            self.say("Huh?!", 2)
            self.rig.kick(ear_l=-300, ear_r=300)
            self.launch(crouch=False)
        elif self.state == "sleep":
            self.go("stand")
            self.do("stretch", FIDGETS["stretch"])

    def watch(self):
        """Follow the window you're using, and notice when you go away."""
        self.check_time()
        self.wear_headphones()
        self.mind_the_timer()
        popup = self.desktop.new_popup()
        if popup and not self.working and self.clock - self.last_ping > 6:
            self.last_ping = self.clock
            if self.state in ("sleep", "hang"):  # just an ear twitch
                self.rig.kick(ear_l=-260)
            else:
                self.react("ping", QPointF(*popup))
        if self.lost_at is not None and self.clock - self.lost_at > 3 and not self.offline:
            self.offline = True
            self.react("offline")
        window = self.desktop.active()
        if window:
            hide = window.fullscreen
            if hide == self.isVisible():
                self.setVisible(not hide)
                if hide:
                    self.stick.hide()
                    self.bug.hide()
        if (self.isVisible() and self.clock >= self.next_lift
                and self.desktop.is_buried(int(self.winId()))):
            self.next_lift = self.clock + 5  # some desktops may never allow it, so don't insist
            self.desktop.put_on_top(int(self.winId()))
        if self.settings.get("stay") and self.state in ("stand", "sleep"):
            self.feet = self.on_screen(self.feet)  # his monitor may have been unplugged
        self.away = self.desktop.idle_seconds()
        sleepy = self.away > (NAP_AT_NIGHT if self.night else SLEEP_AFTER)
        resting = self.state == "stand" and self.act in (None, *FIDGETS)
        if sleepy and resting and not self.panel.opened:
            self.interrupt()
            if self.night and not self.settings.get("stay") and not self.working:
                self.perch = self.ceiling()
                self.launch(ceiling=True)
            else:
                self.go("sleep")
        if (self.state not in ("stand", "walk") or self.settings.get("stay")
                or self.panel.opened or self.act not in (None, *FIDGETS)):
            return
        if window and window.kind == "other":  # a dialog or menu: stay put
            return
        if window and window.kind == "normal" and not self.working:
            wanted = self.perch_on(window) or self.floor(self.monitor_of(window))
        else:
            wanted = self.floor()
        if wanted == self.perch or wanted.window is not None and wanted.window == self.perch.window:
            return
        goal = wanted if wanted.window is None else wanted.window  # each monitor has its own floor
        if self.candidate != goal or self.candidate_since is None:
            self.candidate, self.candidate_since = goal, self.clock
        elif self.clock - self.candidate_since > 0.6:  # don't flit about during Alt+Tab
            self.candidate_since = None
            self.perch = wanted
            far = wanted.window is None and not wanted.left <= self.feet.x() <= wanted.right
            # On another monitor, come right in instead of stopping at its edge.
            self.launch(x=random.uniform(wanted.left, wanted.right) if far else None)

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

    # --- time -----------------------------------------------------------
    def tick(self):
        now = time.monotonic()
        dt, self.last_tick = min(now - self.last_tick, 0.25), now
        self.frozen = self.locked or self.desktop.screen_off()
        if self.frozen:  # nobody can see him, so do nothing at all
            self.timer.setInterval(1500)
            return
        self.step(max(dt, 0.001))
        pace = self.pace()
        if self.timer.interval() != pace:
            # Relaxed timing lets the processor group wake-ups together and rest longer.
            self.timer.setTimerType(Qt.TimerType.PreciseTimer if pace < 50
                                    else Qt.TimerType.CoarseTimer)
            self.timer.setInterval(pace)
        if self.isVisible():
            box = None
            still = self.state in ("stand", "walk", "tucked") or self.state == "wait" and not self.hovering
            if self.state == "sleep":
                box = QRect(-77, -195, 186, 204)
            elif self.state == "hang" and not self.rig.busy():
                box = QRect(-77, -122, 186, 186)
            elif still and self.rig.compact():
                box = QRect(-92, -205, 184, 214)
            if box and self.was_still:  # just Volt, not the empty space around him
                offset = self.feet - QPointF(self.pos())
                k = self.scale
                box = QRect(math.floor(box.x() * k), math.floor(box.y() * k),
                            math.ceil(box.width() * k) + 1, math.ceil(box.height() * k) + 1)
                self.update(box.translated(round(offset.x()), round(offset.y())))
            else:
                self.update()
            self.was_still = box is not None

    def pace(self):
        """Milliseconds between frames. Slower when little is moving, to save battery."""
        if not self.isVisible():
            return 500
        if self.stick.busy():
            return 16
        if self.bug.isVisible() and self.state in ("stand", "walk"):
            return 33
        saving = (self.settings.get("energy") == "calm"
                  or self.info["percent"] <= 20 and not self.info["plugged"])
        still = self.state in ("stand", "sleep", "hang", "tucked") or self.state == "wait" and not self.hovering
        travelling = not still or self.velocity.manhattanLength() > 5
        if travelling or self.held_by is not None:
            return 33 if saving or self.state in ("walk", "snack", "wait") else 16
        if self.clock - self.last_push < 0.7:  # just clicked, landed or startled
            return 16
        if self.state in ("sleep", "hang"):
            return 250
        if self.rig.busy() or self.act and self.state == "stand" or self.clock < self.petted_until:
            return 40
        if self.cursor_distance < 260 and self.clock - self.cursor_moved < 0.6:
            return 50
        if self.state == "tucked":
            return 250
        return 150 if self.away < 30 else 250

    def step(self, dt):
        self.clock += dt
        if self.clock >= self.next_sense:
            self.next_sense = self.clock + (1 if self.panel.opened else 5)
            self.sense()
        if self.clock >= self.next_watch:
            self.next_watch = self.clock + (1.0 if self.state in ("sleep", "hang") else 0.5)
            self.watch()
        self.mention_wayland()
        if self.closing or self.good_night:
            self.mind_the_night()
        if self.note or self.notes:
            self.show_notes()
        getattr(self, "step_" + self.state)(dt)
        self.stick.step(dt)
        self.bug.step(dt)
        self.mind_the_bug()
        if self.click_due is not None and self.clock >= self.click_due:
            self.click_due = None
            self.toggle_panel()
        if self.stick.isVisible():
            spot = QPointF(self.perch.origin + self.stick_offset, self.perch.y)
            if self.settings.get("stay"):
                spot.setY(self.feet.y())
            if spot != self.stick.spot:
                self.stick.follow(spot)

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
            then, self.act, self.act_then, self.look_at = self.act_then, None, None, None
            if then:
                then()
                return
            # Nobody watching? Then there's no need to show off.
            self.next_act = self.clock + random.uniform(7, 18) * self.energy[0] * (1 if self.away < 30 else 3)
        elif not self.act and not busy and self.next_reaction():
            return
        elif not self.act and not busy and self.clock > self.next_act:
            act = random.choice(self.ideas())
            self.do(act, FIDGETS[act])
            if act == "hack":
                self.hack = random.choice(HACKS)
            elif act == "festive":
                words, kind = FESTIVE[self.rig.outfit]
                self.say(words, 2.4)
                self.rig.burst(kind, 26, y=-120)
            elif act == "huff":
                self.say("Hmph!", 2.2)
            elif act == "ear_flick":
                self.rig.kick(**{random.choice(("ear_l", "ear_r")): random.choice((-420, 420))})
            elif act == "hop":
                self.rig.kick(squash=-3)
        if not busy and not self.act and self.bored():
            self.attention()
            self.start_chase(6)
            return
        if not busy and not self.act and not self.settings.get("stay") \
                and not self.hushed and self.clock > self.next_walk and self.perch.right - self.perch.left > 60:
            self.walk_to = clamp(self.feet.x() + random.choice((-1, 1)) * random.uniform(70, 280),
                                 self.perch.left, self.perch.right)
            self.go("walk")
            self.rig.stride = 0.0

    def ideas(self):
        """What he might do next, given his mood and what he's wearing."""
        if self.working:
            return ["look_left", "look_right", "ear_flick", "read_sign"]
        ideas = [act for act in FIDGETS if act not in ("hack", "festive", "huff", "dance")]
        ideas += FAVOURITES[self.feeling]
        if self.night:
            ideas += ["stretch"] * 12
        elif self.rig.outfit == "hacker":
            ideas += ["hack"] * 5
        elif self.rig.outfit in FESTIVE:
            ideas += ["festive"] * 2
        if self.can_dance():
            ideas += ["dance"] * 30
        return ideas

    def bored(self):
        """Only chase when you're around, moving the mouse, and he isn't tired or saving power."""
        return (self.clock - self.last_attention > self.energy[2] and not self.hushed
                and not self.settings.get("stay") and not self.night and not self.hot
                and not self.bug.isVisible() and self.clock - self.cursor_moved < 1
                and (self.info["percent"] > 30 or self.info["plugged"]))

    def step_walk(self, dt):
        if not self.ride(dt):
            return
        gap = self.walk_to - self.feet.x()
        ramp = min((self.clock - self.since) / 0.3, abs(gap) / 24, 1)
        pace = 78 * max(ramp, 0.2)
        if abs(gap) < 2 or self.queue or self.panel.opened or self.clock < self.petted_until:
            self.go("stand")
            self.next_walk = self.clock + random.uniform(15, 40) * self.energy[1] * (1 if self.away < 30 else 3)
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
        start, rise, duration = self.route
        t = min((self.clock - self.since) / duration, 1)
        ease = t * t * (3 - 2 * t)
        end = self.landing_spot()
        lift_start, lift_end = start - QPointF(0, rise), end - QPointF(0, rise * 0.9)
        if self.to_ceiling:
            lift_end = end + QPointF(0, 90)  # swoop up from below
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
        left, right = self.reach(self.feet)
        left, right, bottom = left + 45 * self.scale, right - 45 * self.scale, a.bottom() + 1
        if not left <= self.feet.x() <= right:
            self.feet.setX(clamp(self.feet.x(), left, right))
            v.setX(-v.x() * 0.55)
            self.rig.kick(squash=2)
            self.rig.burst("spark", 6, x=-40 if v.x() > 0 else 40)
        if self.feet.y() < a.top() + 130 * self.scale:
            self.feet.setY(a.top() + 130 * self.scale)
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
            self.fly_back()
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
                self.fly_back(crouch=True)

    def step_sleep(self, dt):
        if not self.ride(dt):
            return
        if self.clock >= self.next_puff:
            self.next_puff = self.clock + 1.6
            self.rig.burst("zzz", 1, x=58, y=-74)
        if not self.napping and not self.menu and self.desktop.idle_seconds() < 1:
            self.wake()

    def step_hang(self, _dt):
        if self.clock >= self.next_puff:
            self.next_puff = self.clock + 1.8
            self.rig.burst("zzz", 1, x=60, y=-62)
        if not self.menu and self.desktop.idle_seconds() < 1:
            self.wake()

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
        grounded = (self.state in ("stand", "walk", "sleep")
                    or self.state == "wait" and not self.hovering)
        low = info["percent"] <= 20 and not plugged
        rig.asleep, rig.dizzy = self.state in ("sleep", "hang"), self.state == "dizzy"
        droop = 14 if low else 0
        aim = dict(lean=0, spin=0, squash=0, hop=0, turn=0, nod=0, tilt=0, ear_l=-droop,
                   ear_r=droop, swing=0, spread=0, power=0, tuck=0,
                   pat=0, point=0, fan=0, hang=0, away=0,
                   glow=1 if plugged else 0,
                   plug=1 if plugged and grounded and self.settings.get("show_cable", True) else 0)
        mood = ("worried" if low or self.offline or self.hot else "drowsy" if self.night else
                {"sleepy": "drowsy", "content": "calm"}.get(self.feeling, self.feeling))
        rig.hacking = self.act == "hack" and self.state == "stand"
        rig.flap_rate = 3.0

        spot = QPointF(QCursor.pos())
        if spot != self.cursor:
            self.cursor, self.cursor_moved = spot, self.clock
        cursor = spot - self.above(75)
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
            if self.to_ceiling and (self.clock - self.since) / self.route[2] > 0.62:
                aim.update(spin=180, hang=1, turn=0)  # flip over on the way up
                mood = "drowsy"
        elif self.state in ("chase", "hunt", "snack"):
            aim.update(spread=1, tuck=0.8, turn=clamp(v.x() / 250, -1, 1), power=0.8,
                       spin=clamp(v.x() * 0.03, -24, 24))
            rig.flap_rate = 4.4
            mood = "happy" if self.state != "hunt" else "focused"
            if self.state == "chase":
                aim["turn"] = clamp(cursor.x() / 60, -1, 1)
                if self.caught:
                    mood = "bliss"
        elif self.state == "trick":
            airborne = self.trick in ("flip", "loop")
            aim.update(spread=0.9 if airborne else 0.35, tuck=1 if airborne else 0,
                       spin=rig.value["spin"], power=0.5 if self.trick == "loop" else 0)
            if self.clock - self.since < 0.18:
                aim.update(squash=-0.22, ear_l=-18, ear_r=18)
            if self.trick == "toss":
                rig.look = QPointF(0, -1)
            mood = "focused" if self.clock - self.since < 0.3 else "happy"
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
        elif self.state == "hang":
            aim.update(spin=180, hang=1, ear_l=-8, ear_r=8, turn=0)
            mood = "asleep"
        elif self.state == "wait":
            mood = self.pose_wait(aim)
        elif self.state == "tucked":
            alarmed = low or battery.past_limit(info, self.settings.get("limit"))
            low_now = alarmed and self.clock < self.message_until
            near = abs(cursor.x()) < 70 * self.scale and -110 * self.scale < cursor.y() < 40 * self.scale
            if near or low_now:
                self.peeking = self.clock
            # Stays up a moment longer, so the sign doesn't flicker at the edge of his head.
            peek = bool(self.note) or self.peeking is not False and self.clock - self.peeking < 0.5
            aim.update(away=0 if peek else 1, glow=0, plug=0, tilt=aim["turn"] * 5,
                       hop=7 if peek else 0)
            mood = "worried" if low else "happy" if peek else "drowsy" if self.night else "calm"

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
                mood = "worried" if low else "happy"
                if self.panel.chart.hover:
                    self.point_at_panel(aim)
            elif self.bug.isVisible() and self.act in (None, *FIDGETS):
                near = distance_to(self.bug.spot, self.above(62)) < 190 * self.scale
                aim.update(hop=9 * abs(math.sin(self.clock * 7)) if near else 0, ear_l=10,
                           ear_r=-10, spread=0.3 if near else 0)
                mood = "happy" if near else "curious"
            if self.hot and random.random() < dt * 1.3:
                rig.burst("sweat", x=random.choice((-34, 34)), y=-92)
        if self.bug.isVisible() and self.state in ("stand", "walk", "hunt"):
            gap = self.bug.spot - self.above(75)
            far = max(math.hypot(gap.x(), gap.y()), 1)
            rig.look = gap / far
            if self.state == "stand":
                aim["turn"] = clamp(gap.x() / 260, -0.9, 0.9)
        if self.state == "snack":
            mood = self.pose_act(aim, mood)
        # Power arrives in waves. In between he can rest, which costs far less than constant sparks.
        t = (self.clock - self.plugged_at) % SURGE_EVERY / SURGE_TIME
        charging = plugged and grounded and info["status"] == "Charging" and not rig.asleep
        rig.surge = math.sin(math.pi * t) if charging and t < 1 else 0.0
        if rig.surge and t < 0.7 and random.random() < dt * 5:
            rig.burst("charge")
        rig.aim(**aim)
        rig.mood(mood)
        if self.act == "dance" and self.state == "stand" and random.random() < dt * 1.5:
            rig.burst("note", x=random.choice((-52, 52)), y=-88)
        if self.act == "munch":  # chewing
            t = (self.clock - self.act_start) / self.act_time
            if t < 0.7:
                rig.aim(gape=0.9 * abs(math.sin(t * 22)), joy=0)
                if random.random() < dt * 9:
                    rig.burst("crumb", x=random.uniform(-6, 6), y=-58)
        big, small, icon = self.sign_text()
        timing = self.focus and (big, small, icon) == self.focus_page()
        rig.show(big, small, self.focus_done() if timing else info["percent"], icon)

    def pose_wait(self, aim):
        """The menu is open: a little flourish, then he shows it to you."""
        way = 1 if self.menu_side else -1
        t = (self.clock - self.since) / 0.55
        if t < 1:
            swell = math.sin(math.pi * t)
            aim.update(hop=16 * swell, spread=swell, tilt=-way * 8 * swell, ear_l=10, ear_r=-10)
        if t > 0.35:
            aim.update(point=way, turn=way * 0.6, swing=-way * 5)
        if self.hovering:
            aim.update(spread=1, tuck=0.8, power=0.7, hop=0)
            self.rig.flap_rate = 3.6
        return "happy"

    def point_at_panel(self, aim):
        way = 1 if self.panel.geometry().center().x() > self.feet.x() else -1
        aim.update(point=way, turn=way * 0.8, tilt=way * 4, swing=-way * 5)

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
        if act in ("spot", "inspect"):
            gap = self.stick.spot - self.above(75)
            way = math.copysign(1, gap.x())
            rig.look = QPointF(way * 0.9, 0.7)
            if act == "spot":
                aim.update(turn=way, ear_l=8, ear_r=-8, squash=0.05)
                return "surprised" if t < 0.6 else "curious"
            sniff = math.sin(t * math.tau * 5) * (1 if 0.25 < t < 0.6 else 0)
            aim.update(turn=way, lean=way * (9 * swell + 2 * sniff), tilt=way * 6 * math.sin(t * 9),
                       nod=-5 * swell, spread=0.25 * swell)
            return "curious" if t < 0.75 else "happy"
        if act == "search":  # turns this way and that, stretching up for a signal
            way = math.sin(t * math.tau * 1.5)
            aim.update(turn=way, tilt=way * 9, lean=way * 5, squash=0.08, ear_l=10, ear_r=-10)
            rig.look = QPointF(way, -0.9)
            return "worried"
        if act == "belly":
            aim.update(pat=1 if t < 0.88 else 0, swing=-5, squash=-0.04, tilt=-4)
            return "bliss"
        if act == "fan":
            aim.update(fan=1 if t < 0.88 else 0, tilt=5, ear_l=-10 + 6 * math.sin(self.clock * 15))
            return "worried"
        if act == "ping":
            if self.look_at is not None:
                gap = self.look_at - self.above(75)
                far = max(math.hypot(gap.x(), gap.y()), 1)
                rig.look = gap / far
                aim.update(turn=clamp(gap.x() / 300, -0.9, 0.9), nod=4)
            aim.update(ear_l=12, ear_r=-12, squash=0.05)
            return "curious"
        if act == "munch":
            aim.update(ear_l=-8, ear_r=8, tilt=5 * math.sin(self.clock * 11) * (1 - t))
            if t > 0.75 and random.random() < 0.08:
                rig.burst("heart", 1, x=random.choice((-46, 46)), y=-88)
            return "happy" if t < 0.7 else "bliss"
        if act == "present":
            if t < 0.85:
                self.point_at_panel(aim)
            aim["hop"] = 6 * abs(math.sin(t * math.tau)) * (t < 0.5)
            return "worried" if mood == "worried" else "happy"
        if act == "tada":
            aim.update(spread=swell, hop=5 * swell, tilt=6 * swell)
            return "bliss" if t > 0.25 else "happy"
        if act == "hack":  # types a command, then admires the answer
            command, answer = self.hack
            letters = int(clamp((t - 0.08) / 0.45, 0, 1) * len(command))
            self.message = (command[:letters], answer if t > 0.62 else "", "code")
            self.message_until = self.act_start + self.act_time + 1.2
            aim.update(nod=4 + 2 * math.sin(self.clock * 16) * (t < 0.55), hop=5 * swell * (t > 0.62))
            rig.look = QPointF(0, -1)
            return "focused" if t < 0.62 else "happy"
        if act == "dance":
            seconds = self.clock - self.act_start
            beat = math.pi * seconds * BEAT
            ease = clamp(min(seconds, self.act_time - seconds) / 0.5, 0, 1)
            side, up = math.sin(beat) * ease, abs(math.sin(beat)) * ease
            if int(seconds * BEAT / 4) % 2:  # four beats of swaying, then four of hopping
                aim.update(hop=13 * up, spread=0.5 * up, tilt=side * 6, turn=side * 0.6,
                           ear_l=-18 * up, ear_r=18 * up)
                return "happy"
            aim.update(tilt=side * 12, lean=-side * 5, swing=side * 6, turn=side * 0.35,
                       squash=-0.08 * (ease - up), ear_l=side * 12, ear_r=side * 12)
            return "bliss"
        if act == "festive":
            aim.update(hop=12 * abs(math.sin(t * math.pi * 3)), tilt=7 * math.sin(t * math.tau * 1.5),
                       spread=0.6 * swell)
            return "happy"
        if act == "huff":  # turns his back on you, more or less
            way = -1 if self.cursor.x() > self.feet.x() else 1
            aim.update(turn=way * 0.95, nod=-4, ear_l=-24, ear_r=24, squash=-0.05 * swell)
            rig.look = QPointF(way, -0.4)
            return "grumpy"
        if act == "clicked":
            aim.update(spread=0.8 * swell)
            return "happy"
        return mood

    def sign_text(self):
        if self.note:
            part = int((self.clock - self.note_since) / NOTE_PAGE) % len(self.note)
            return self.note[part], "", "note"
        if self.clock < self.message_until:
            return self.message
        if self.focus:
            return self.focus_page()
        info = self.info
        pages = [battery.describe(info, self.settings.get("limit"))]
        if info["health"]:
            pages.append(f"Health {info['health']}%" if self.settings.get("show_percent", True)
                         else "Healthy")
        tail, hours = battery.time_left(info, self.settings.get("limit"))
        if hours is not None:
            pages.append(f"{battery.format_hours(hours)} {tail}")
        if battery.goal(self.settings.get("limit")):
            pages.append(f"Limit {self.settings['limit']}%")
        elif self.settings.get("limit") == "long_life":
            pages.append("Long Life mode")
        if self.settings.get("show_percent", True):
            pages = [(f"{info['percent']}%", page, "") for page in pages]
        else:
            pages = [(page, "", "") for page in pages]
        if self.offline:
            pages.insert(1, ("No signal", "Looking...", "no-wifi"))
        if self.hot:
            pages.insert(1, (f"Hot! {self.heat:.0f}°", "Cooling down", "hot"))
        return pages[int(self.clock / 8) % len(pages)]

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Draw at the exact spot, not the nearest whole pixel, so slow moves look smooth.
        p.translate(self.feet - QPointF(self.pos()))
        p.scale(self.scale, self.scale)
        self.rig.paint(p)

    # --- mouse ----------------------------------------------------------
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
        if self.panel.opened:
            self.panel.pop_close()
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

    def toggle_panel(self):
        if self.panel.opened:
            self.panel.pop_close()
            return
        self.panel.refresh(self.info)
        self.panel.refresh_chart()
        self.panel.pop_open()
        if self.state == "stand":
            self.do("present", 2.4)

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

    # --- hiding in the corner -------------------------------------------
    def corner(self):
        """The nearest bottom corner."""
        floor = self.floor()
        middle = (floor.left + floor.right) / 2
        return QPointF(floor.right if self.feet.x() >= middle else floor.left, floor.y)

    def minimize(self):
        """Fly to the corner and duck down until only his eyes show."""
        self.interrupt()
        self.bug.hide()
        if self.panel.opened:
            self.panel.pop_close()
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

    # --- settings from the panel ----------------------------------------
    def limit_changed(self, mode):
        self.say("Auto limit" if mode == "auto" else f"Limit: {mode}%")
        self.do("yum", 1.4)

    def set_stay(self, stay):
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


def use_x11():
    """Wayland doesn't let programs place their own windows, so there he runs through XWayland."""
    chosen = os.environ.get("QT_QPA_PLATFORM", "")
    if os.environ.get("DISPLAY") and (not chosen or chosen.startswith("wayland")):
        os.environ["QT_QPA_PLATFORM"] = "xcb"


def main():
    use_x11()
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
    try:
        buddy = Buddy()
    except RuntimeError as problem:  # not something that trying again would fix
        print(problem, file=sys.stderr)
        sys.exit(3)
    app.aboutToQuit.connect(buddy.mind.save)
    signal.signal(signal.SIGUSR1, lambda *_: buddy.called())
    buddy.listen()
    app.aboutToQuit.connect(lambda: remote.address().unlink(missing_ok=True))
    buddy.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
