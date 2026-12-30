"""Doing tricks."""
import random

from PyQt6.QtCore import QPointF

from volt_buddy.behavior.shared import TRICKS
from volt_buddy.character.tricks import SKYWRITING_TRAIL_HEIGHT, TRICK_BY_NAME, trick_frame


class Performing:
    def menu_trick(self, name=None):
        success, message = self.told_trick(name)
        if not success:
            self.say(message, 4)
            if self.companion is not None:
                self.companion.announce(message)

    def dashboard_trick_unavailable(self, name):
        if self.game is not None:
            return "Finish the current game before asking for a trick."
        if self.locked or self.frozen:
            return "Tricks are unavailable while the screen is locked or off."
        if not self.isVisible() or self.state == "tucked":
            return "Bring Volt back before asking for a trick."
        if self.state not in ("stand", "walk", "sleep", "hang", "crouch", "fly"):
            return "Volt is busy. Try again in a moment."
        return self.trick_unavailable(name)

    def dashboard_trick(self, name):
        if self.game is not None:
            success, message = False, "Finish the current game before asking for a trick."
        else:
            success, message = self.told_trick(name or None)
        self.companion.trick_message.setText(
            "Volt is getting ready!" if success else message)
        self.companion.trick_message.show()
        self.companion.announce("Volt is showing you a trick." if success else message)

    def can_loop(self):
        area = self.area()
        radius = (25 if self.settings.get("reduced_motion", False) else 115) * self.scale
        side = self.half + radius
        return (not self.settings.get("stay")
                and self.feet.y() - area.top() > 460 * self.scale
                and self.feet.x() - area.left() >= side
                and area.right() - self.feet.x() >= side)

    def trick_unavailable(self, name):
        area = self.area()
        if name == "loop" and not self.can_loop():
            return "He needs more room around him and Stay here off for a loop."
        if name == "flip":
            height = (25 if self.settings.get("reduced_motion", False) else 105) * self.scale
            if self.feet.y() - area.top() < self.headroom + height:
                return "Volt needs more room above him for a flip."
        if name == "skywriting":
            if self.settings.get("stay"):
                return "Turn off Stay here for skywriting."
            room = 0.45 if self.settings.get("reduced_motion", False) else 1.0
            margin = (100 * room + max(self.headroom / self.scale,
                                       SKYWRITING_TRAIL_HEIGHT + 6)) * self.scale
            side = (48 * room + 100) * self.scale
            if (self.feet.y() - area.top() < margin or self.feet.x() - area.left() < side
                    or area.right() - self.feet.x() < side):
                return "Volt needs more room around him for skywriting."
        if name == "juggle":
            if (self.feet.y() - area.top() < 280 * self.scale
                    or self.feet.x() - area.left() < 75 * self.scale
                    or area.right() - self.feet.x() < 75 * self.scale):
                return "Volt needs more room around him to juggle."
        if name == "swoop":
            if self.settings.get("stay"):
                return "Turn off Stay here for swooping flight."
            width, height = ((50, 30) if self.settings.get("reduced_motion", False) else (150, 100))
            side = self.half + width * self.scale
            if (self.feet.y() - area.top() < self.headroom + height * self.scale
                    or self.feet.x() - area.left() < side
                    or area.right() - self.feet.x() < side):
                return "Volt needs more room around him for swooping flight."
        return ""

    def do_trick(self, name=None):
        """A flip, a pirouette, a sign toss, or a loop through the air."""
        if self.state in ("sleep", "hang"):
            self.wake()
            return
        if self.state not in ("stand", "walk"):
            return
        choices = [trick for trick in TRICKS if not self.trick_unavailable(trick)]
        if name is not None and name not in choices:
            return
        fresh = [choice for choice in choices if choice != self.trick]
        self.trick = name or random.choice(fresh or choices)
        self.interrupt()
        self.trick_from = QPointF(self.feet)
        self.trick_area = self.area()
        self.trick_gentle = bool(self.settings.get("reduced_motion", False))
        self.trick_progress = 0.0
        if self.trick in ("skywriting", "juggle", "vanish"):
            self.trick_effects.begin(self.trick, self.trick_from, self.trick_area,
                                     self.scale, self.trick_gentle)
        self.go("trick")
        self.rig.kick(squash=-1.5 if self.trick_gentle else -4)

    def cancel_trick(self):
        if self.state != "trick":
            return
        self.interrupt()
        self.feet = self.on_screen(self.trick_from)
        self.go("stand")

    def step_trick(self, _dt):
        if self.perch.window is not None and not self.settings.get("stay"):
            window = self.desktop.window(self.perch.window)
            if window is None or self.perch_on(window) != self.perch:
                self.cancel_trick()
                self.ride(max(_dt, 0.001))
                return
        seconds = TRICK_BY_NAME[self.trick].duration
        t = (self.clock - self.since - 0.18) / seconds
        rig, start = self.rig, self.trick_from
        if t < 0:
            return
        if t >= 1:
            rig.whirl = rig.toss = 0.0
            self.unwind()
            self.feet = QPointF(start)
            self.go("stand")
            rig.kick(squash=-1.5 if self.trick_gentle else -4.5)
            if not self.trick_gentle:
                rig.burst("spark", 14)
            if self.trick in ("flip", "loop") and not self.trick_gentle:
                rig.burst("dust", 7, y=-2)
            self.do("tada", 1.1)
            return
        gentle = self.trick_gentle
        self.trick_progress = t
        if self.trick in ("skywriting", "juggle", "vanish"):
            self.trick_effects.advance(t)
        frame = trick_frame(self.trick, t, gentle)
        self.feet = start + QPointF(frame.x * self.scale, frame.y * self.scale)
        rig.whirl, rig.toss, rig.stride = frame.whirl, frame.toss, frame.stride
        rig.trick_opacity = frame.opacity
        if frame.spin is not None:
            rig.value["spin"], rig.speed["spin"] = frame.spin, 0
