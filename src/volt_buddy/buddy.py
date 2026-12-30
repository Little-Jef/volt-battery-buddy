"""Volt: a little bat who lives on your desktop and holds up your battery status.

Run:  sh start.sh
Click Volt for the dashboard, double-click for a trick, right-click for the menu.
Drag or throw him, or stroke his head with the mouse. Minimized, he hides in
the corner: hover to see the battery, click to bring him back.

This file keeps him going, and behavior/ is what he does. character/ is how he looks and moves,
computer/ is what he can sense, and windows/ and dashboard/ are what opens when you click him.
"""
import math
import os
import random
import signal
import sqlite3
import sys
import time
from collections import deque

from PyQt6.QtCore import QLockFile, QPointF, QRect, Qt, QTimer
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QApplication, QMessageBox, QWidget

from volt_buddy import remote
from volt_buddy.behavior.bedtime import Bedtime
from volt_buddy.behavior.feelings import Feelings
from volt_buddy.behavior.focusing import Focusing
from volt_buddy.behavior.menus import Menus
from volt_buddy.behavior.messages import Messages
from volt_buddy.behavior.mouse import Mouse
from volt_buddy.behavior.moving import Moving
from volt_buddy.behavior.noticing import Noticing
from volt_buddy.behavior.performing import Performing
from volt_buddy.behavior.places import Places
from volt_buddy.behavior.playing import Playing
from volt_buddy.behavior.posing import Posing
from volt_buddy.behavior.shared import FIDGETS
from volt_buddy.character.mind import Mind
from volt_buddy.character.prop import Bug, Stick, TrickEffects, paint_monitor
from volt_buddy.character.rig import DIP, Rig, clamp
from volt_buddy.computer.awake import Awake
from volt_buddy.computer.desktop import FLOATING, Desktop
from volt_buddy.computer.senses import Senses
from volt_buddy.dashboard.data import Store
from volt_buddy.dashboard.window import Dashboard
from volt_buddy.power import battery

# Energy: how long between fidgets, between walks, and before he gets bored (in seconds)
ENERGY = {"calm": (2.5, 3, math.inf), "normal": (1, 1, 600), "playful": (0.55, 0.5, 240)}

# Which fidgets are likelier in each mood. The last four only happen when they make sense.
FAVOURITES = {"sleepy": ("stretch",) * 6, "cheerful": ("hop", "hop", "ruffle", "ruffle"),
              "grumpy": ("huff",) * 5, "content": ()}
FESTIVE = {"santa": ("Ho ho ho!", "snow"), "party": ("Woohoo!", "spark"), "witch": ("Boo!", "spark")}
HACKS = (("whoami", "volt"), ("sudo nap", "zzz... granted"), ("ping bugs", "3 tasty replies"),
         ("ls ~/snacks", "bugs/ more_bugs/"), ("cat fish.txt", "I'm a bat"),
         ("./volt --cute", "100% complete"), ("ssh the-moon", "connected"),
         ("nmap my-belly", "open for food"))


class Buddy(Places, Moving, Noticing, Messages, Bedtime, Focusing, Feelings, Performing, Playing,
            Menus, Posing, Mouse, QWidget):
    """The parts of his behavior put together, and what keeps them going. See behavior/."""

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
        self.message_matters = False
        self.notes = deque()       # messages from the volt command, still to be shown
        self.note, self.note_since, self.note_until = [], 0.0, 0.0  # the one on his sign, in parts
        self.focus = None          # the focus timer: "work" or "break", when it began, and its end
        self.focus_id = None
        self.focus_displayed = None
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
        self.game = None
        self.game_timer = QTimer(self, singleShot=True, timeout=self.cancel_game)
        self.trick, self.trick_from = "", QPointF()
        self.trick_area = None
        self.trick_gentle = False
        self.trick_progress = 0.0
        self.trick_effects = TrickEffects(self)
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

        self.awake = Awake(self.desktop)
        if self.settings.get("keep_awake"):  # the lock screen may start later, and is asked then
            self.awake.keep(True)
        self.storage_error = None
        self.recent_interaction = ""
        self.last_shown_mood = None
        self.dashboard = self.make_dashboard()
        self.dashboard.origin = lambda: self.above(149)
        self.dashboard.character_info = self.character_state
        self.dashboard.trick_availability = self.dashboard_trick_unavailable
        if not os.environ.get("WAYLAND_DISPLAY") and os.environ.get("XDG_SESSION_TYPE") != "wayland":
            self.dashboard.set_screen_sleep_action(self.desktop.turn_screen_off)
        for signal_, action in ((self.dashboard.limit_changed, self.limit_changed),
                                (self.dashboard.helper_ended, self.limit_lowered),
                                (self.dashboard.stay_changed, self.set_stay),
                                (self.dashboard.setting_changed, self.setting_changed),
                                (self.dashboard.quit_clicked, self.leave),
                                (self.dashboard.start_focus, self.start_focus),
                                (self.dashboard.stop_focus, self.stop_focus),
                                (self.dashboard.care_requested, self.dashboard_care),
                                (self.dashboard.cancel_treat_requested, self.cancel_treat),
                                (self.dashboard.play_requested, self.dashboard_play),
                                (self.dashboard.trick_requested, self.dashboard_trick),
                                (self.dashboard.cancel_play_requested, self.cancel_game),
                                (self.dashboard.pop_bubble_requested, self.pop_bubble),
                                (self.dashboard.outfit_requested, self.dashboard_outfit)):
            signal_.connect(action)
        self.dashboard.set_actions_enabled(True)

        self.say("Hi! I'm Volt")
        self.do("wake", 1.2)
        self.greet()
        self.update_unlocks()
        self.save_mind()
        self.last_tick = time.monotonic()
        self.timer = QTimer(self, timeout=self.tick)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.start(16)

    def make_dashboard(self):
        """Open the saved tasks and history, or carry on without them if that fails."""
        def build(**options):
            return Dashboard(self.store, self.settings, self.senses.temperature, lambda: self.info,
                             lambda: self.locked or self.frozen, controls=True, **options)

        self.store = None
        try:
            self.store = Store(battery.DATA / "companion.sqlite3")
            self.store.prune()
            return build()
        except (sqlite3.Error, OSError) as error:
            if self.store is not None:
                self.store.close()
            self.storage_error = f"Could not open Volt's saved data: {error}"
            QTimer.singleShot(0, self.show_storage_error)
        self.store = Store(None)
        dashboard = build(saves=False)
        dashboard.status.setText(self.storage_error)
        return dashboard

    def go(self, state):
        if state not in ("walk", "sleep"):
            self.last_push = self.clock
        old, self.state, self.since = self.state, state, self.clock
        if old == "trick" and state != "trick":
            self.trick_effects.clear()
            self.rig.whirl = self.rig.toss = 0.0
            self.rig.juggle = None
            self.rig.wingdance = None
            self.rig.trick_opacity = 1.0
            self.unwind()
        if "tucked" in (old, state) and old != state:
            self.settings["minimized"] = state == "tucked"
            battery.save_settings(self.settings)
            self.clickable()
        if state != "walk":
            self.rig.stride = None

    def do(self, act, seconds, then=None):
        """Perform something for a while, then optionally call the next step."""
        self.act, self.act_start, self.act_time, self.act_then = act, self.clock, seconds, then

    def say(self, text, seconds=4, small="", icon="", matters=False):
        """Put something on his sign. If it matters, he brings the sign out even when it's turned off."""
        self.message, self.message_until = (text, small, icon), self.clock + seconds
        self.message_matters = matters

    def interrupt(self):
        """Drop whatever he was busy with."""
        self.rig.whirl = self.rig.toss = 0.0
        self.rig.juggle = None
        self.rig.wingdance = None
        self.rig.trick_opacity = 1.0
        self.trick_effects.clear()
        if self.state == "trick":
            self.unwind()
        self.napping = False
        self.act = self.act_then = self.after_landing = self.look_at = None
        self.to_ceiling = False
        self.stick.leave()

    def attention(self):
        self.last_attention = self.clock

    @property
    def energy(self):
        if self.working:
            return ENERGY["calm"]
        return ENERGY.get(self.settings.get("energy"), ENERGY["normal"])

    def setting_changed(self, name):
        value = self.settings[name]
        if name == "reduced_motion" and self.state == "trick":
            self.cancel_trick()
            self.say("Motion setting updated", 3)
        if name == "quiet" and value:
            self.cancel_game()
        if name in ("show_cable", "show_sign", "show_percent"):
            self.update_sign_visibility()
        elif name == "outfit":
            self.dress()
        elif name == "dance":
            self.wear_headphones()
        elif name == "quiet":
            self.say("Shhh..." if value else "Playtime!", 3)
        elif name == "keep_awake":
            self.keep_screen_on(value)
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
        if self.dashboard.job:  # don't disappear halfway through changing the charge limit
            self.say("One moment", 3, "Changing limit")
            return
        QApplication.quit()

    def tick(self):
        now = time.monotonic()
        elapsed, self.last_tick = max(now - self.last_tick, 0.0), now
        dt = min(elapsed, 0.25)
        was_frozen = self.frozen or self.locked
        self.frozen = self.locked or self.desktop.screen_off()
        if not (was_frozen or self.frozen):
            self.mind.advance_care(elapsed)
        if self.frozen:  # nobody can see him, so do nothing at all
            self.cancel_game()
            self.cancel_trick()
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
        still = (self.state in ("stand", "sleep", "hang", "tucked")
                 or self.state == "wait" and not self.hovering)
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
            self.next_sense = self.clock + (1 if self.dashboard.opened else 5)
            self.sense()
        if self.clock >= self.next_watch:
            self.next_watch = self.clock + (1.0 if self.state in ("sleep", "hang") else 0.5)
            self.watch()
        self.mention_wayland()
        if self.closing or self.good_night:
            self.mind_the_night()
        if self.note or self.notes:
            self.show_notes()
        if self.rig.show_sign != self.wants_sign:
            self.update_sign_visibility()
        getattr(self, "step_" + self.state)(dt)
        self.stick.step(dt)
        self.bug.step(dt)
        self.mind_the_bug()
        if self.click_due is not None and self.clock >= self.click_due:
            self.click_due = None
            self.toggle_dashboard()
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
        busy = self.dashboard.opened or self.clock < self.petted_until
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
                and not self.hushed and self.clock > self.next_walk \
                and self.perch.right - self.perch.left > 60:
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

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Draw at the exact spot, not the nearest whole pixel, so slow moves look smooth.
        p.translate(self.feet - QPointF(self.pos()))
        p.scale(self.scale, self.scale)
        self.rig.paint(p)
        t = self.screen_progress()
        if t is not None:
            p.translate(0, -self.rig.value["hop"])
            paint_monitor(p, t, self.act == "screen_on", self.settings.get("reduced_motion", False))


def use_x11():
    """Wayland doesn't let programs place their own windows, so there he runs through XWayland."""
    chosen = os.environ.get("QT_QPA_PLATFORM", "")
    if os.environ.get("DISPLAY") and (not chosen or chosen.startswith("wayland")):
        os.environ["QT_QPA_PLATFORM"] = "xcb"


def main():
    use_x11()
    app = QApplication(sys.argv)
    app.setApplicationName("volt-desktop-buddy")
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
    if app.platformName().startswith("wayland") and not os.environ.get("DISPLAY"):
        from volt_buddy.wayland.native import NativeDashboard

        try:
            native = NativeDashboard()
        except (sqlite3.Error, OSError) as error:
            message = f"Could not open Volt's saved data: {error}"
            print(message, file=sys.stderr)
            QMessageBox.critical(None, "Volt's saved data is unavailable", message)
            sys.exit(3)
        app.setQuitOnLastWindowClosed(True)
        native.dashboard.finished.connect(app.quit)
        signal.signal(signal.SIGUSR1, lambda *_: native.show())
        app.aboutToQuit.connect(native.shutdown)
        native.show()
        sys.exit(app.exec())
    try:
        buddy = Buddy()
    except RuntimeError as problem:  # not something that trying again would fix
        print(problem, file=sys.stderr)
        sys.exit(3)
    app.aboutToQuit.connect(buddy.cancel_game)
    app.aboutToQuit.connect(buddy.save_mind)
    app.aboutToQuit.connect(buddy.dashboard.shutdown)
    signal.signal(signal.SIGUSR1, lambda *_: buddy.called())
    buddy.listen()
    app.aboutToQuit.connect(lambda: remote.address().unlink(missing_ok=True))
    buddy.show()
    sys.exit(app.exec())
