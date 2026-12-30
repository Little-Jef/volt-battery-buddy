"""What he notices about the computer, and how he reacts."""
import random
import time
from datetime import datetime

from PyQt6.QtCore import QPointF

from volt_buddy.behavior.shared import BEDTIME, FIDGETS, MORNING
from volt_buddy.computer.desktop import monitors
from volt_buddy.power import battery

SLEEP_AFTER = 180          # seconds without mouse or keyboard
NAP_AT_NIGHT = 60          # he nods off sooner after bedtime
HOT, COOL = 82, 72         # Celsius: starts and stops feeling the heat

# How much he cares about each event (higher goes first), and for how many seconds.
REACTIONS = {"usb": (5, 30), "gadget": (5, 30), "offline": (4, 30), "online": (4, 30), "belly": (3, 60),
             "hot": (3, 10), "bedtime": (2, 600), "ping": (1, 4), "music": (1, 20)}


class Noticing:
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
            self.say("Feed me!", 10, matters=True)
        self.warned_low = low
        limit = self.settings.get("limit")
        if battery.past_limit(self.info, limit) and self.clock >= self.next_limit_warning:
            self.next_limit_warning = self.clock + 900
            self.say(f"Past {limit}%!", 12, "Limit not working", matters=True)
            if self.state in ("stand", "walk"):
                self.rig.kick(squash=3, ear_l=-400, ear_r=400)
        self.feel_heat()
        if self.clock >= self.next_log:
            self.next_log = self.clock + 600
            if self.info["health"] and self.settings.get("record_health", True):
                battery.log_health(self.info["health"])
            self.mind.pass_time(time.time())
            self.mind.changed = True
            self.save_mind()
        if self.dashboard.opened:
            self.dashboard.refresh_battery(self.info)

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
        if locked:
            self.cancel_game()
            self.cancel_trick()
        if locked and getattr(self, "dashboard", None):
            self.dashboard.reset_sampling()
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
        self.dress()
        if (self.mind.memory["seen"] != self.today().isoformat() and hour >= MORNING
                and self.state == "stand" and self.away < 5):
            self.greet()

    def watch(self):
        """Follow the window you're using, and notice when you go away."""
        self.check_time()
        if self.state == "trick" and self.trick_area not in monitors():
            self.cancel_trick()
        if self.game is not None and self.game["area"] not in monitors():
            self.cancel_game()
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
                if hide:
                    self.cancel_trick()
                self.setVisible(not hide)
                if hide:
                    self.cancel_game()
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
        if sleepy and resting and not self.dashboard.opened:
            self.cancel_game()
            self.interrupt()
            if self.night and not self.settings.get("stay") and not self.working:
                self.perch = self.ceiling()
                self.launch(ceiling=True)
            else:
                self.go("sleep")
        if (self.state not in ("stand", "walk") or self.settings.get("stay")
                or self.dashboard.opened or self.act not in (None, *FIDGETS)):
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

    def limit_changed(self, mode):
        self.say("Auto limit" if mode == "auto" else f"Limit: {mode}%")
        self.do("yum", 1.4)
