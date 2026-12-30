"""What his sign says, and doing what the volt command tells him."""
import os
import sys
import textwrap

from PyQt6.QtCore import QSocketNotifier

from volt_buddy import remote
from volt_buddy.behavior.shared import FIDGETS, FOCUS, TRICKS
from volt_buddy.character import outfits
from volt_buddy.power import battery

NOTE_TIME, NOTE_PAGE = 8, 3.5   # seconds a message stays up, and each part of a long one
WAYLAND_NOTE = ["You're using Wayland,", "so I can't see most windows", "or your mouse. Sorry!"]


class Messages:
    def update_sign_visibility(self):
        self.rig.configure({**self.settings, "show_sign": self.wants_sign})
        if self.wants_sign and not self.settings.get("show_sign", False):
            # It comes out with the message already on it.
            big, small, icon = self.sign_text()
            timing = self.focus and (big, small, icon) == self.focus_page()
            self.rig.page = self.rig.next_page = (
                big, small, self.focus_done() if timing else self.info["percent"], icon)
            self.rig.flip = 1.0
        self.clickable()

    @property
    def warning(self):
        return self.message_matters and self.clock < self.message_until

    @property
    def wants_sign(self):
        """Even with his sign turned off, he holds it up for the timer and for what you need to know."""
        return bool(self.settings.get("show_sign", False) or self.focus or self.note or self.warning)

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
        if self.game is not None:
            return False, "Finish the current game before asking for a trick."
        if self.locked or self.frozen:
            return False, "Volt can't do a trick while the screen is locked or off."
        if not self.isVisible():
            return False, "Bring Volt back before asking for a trick."
        if self.state in ("sleep", "hang"):
            self.wake()
        if self.state not in ("stand", "walk", "crouch", "fly") or self.to_ceiling:
            return False, ("Volt is hiding. Bring him back with: volt show" if self.state == "tucked"
                           else "Volt is busy. Try again in a moment.")
        if name and self.state in ("stand", "walk"):
            reason = self.trick_unavailable(name)
            if reason:
                return False, reason

        def perform():
            if self.locked or self.frozen or not self.isVisible():
                message = "Volt can't do a trick while hidden, locked or screen-off."
            elif name and self.trick_unavailable(name):
                message = self.trick_unavailable(name)
            else:
                self.do_trick(name)
                return
            self.say(message, 4)
            self.dashboard.announce(message)
        self.when_landed(perform)
        return True, ""

    def told_outfit(self, name):
        names = [value for value, _label in outfits.WARDROBE if self.outfit_available(value)]
        if name is None:
            return True, f"He has: {', '.join(names)}. Chosen: {self.settings.get('outfit', 'auto')}"
        if name not in names:
            return False, f"He has: {', '.join(names)}"
        self.choose_outfit(name)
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

    def sign_text(self):
        if self.note:
            part = int((self.clock - self.note_since) / NOTE_PAGE) % len(self.note)
            return self.note[part], "", "note"
        if self.focus and not self.settings.get("show_sign", False) and not self.warning:
            return self.focus_page()
        if self.clock < self.message_until:
            return self.message
        if self.focus:
            return self.focus_page()
        info = self.info
        pages = [battery.describe(info, self.settings.get("limit"))]
        if info["health"]:
            pages.append(f"Health {info['health']}%" if self.settings.get("show_percent", False)
                         else "Healthy")
        tail, hours = battery.time_left(info, self.settings.get("limit"))
        if hours is not None:
            pages.append(f"{battery.format_hours(hours)} {tail}")
        if battery.goal(self.settings.get("limit")):
            pages.append(f"Limit {self.settings['limit']}%")
        elif self.settings.get("limit") == "long_life":
            pages.append("Long Life mode")
        if self.settings.get("show_percent", False):
            pages = [(f"{info['percent']}%", page, "") for page in pages]
        else:
            pages = [(page, "", "") for page in pages]
        if self.offline:
            pages.insert(1, ("No signal", "Looking...", "no-wifi"))
        if self.hot:
            pages.insert(1, (f"Hot! {self.heat:.0f}°", "Cooling down", "hot"))
        return pages[int(self.clock / 8) % len(pages)]
