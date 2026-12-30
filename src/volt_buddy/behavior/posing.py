"""Body language: turning what he's doing into a pose and a face."""
import math
import random

from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QCursor

from volt_buddy.behavior.shared import FIDGETS, distance_to
from volt_buddy.character.rig import clamp
from volt_buddy.character.tricks import TRICK_BY_NAME, juggling_frame
from volt_buddy.power import battery

SURGE_EVERY, SURGE_TIME = 12, 2.6  # seconds between waves of charging sparks, and how long
BEAT = 1.9                 # dance moves a second. He can't hear the music, only that there is some


class Posing:
    def pose(self, dt):
        """Pick a mood and joint targets for whatever is going on."""
        rig, info = self.rig, self.info
        feeling = self.feeling
        if feeling != self.last_companion_mood:
            self.last_companion_mood = feeling
            if self.companion is not None and self.companion.isVisible():
                self.companion.refresh_system()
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
                   plug=1 if plugged and grounded and self.settings.get("show_cable", False) else 0)
        mood = ("worried" if low or self.offline or self.hot else "drowsy" if self.night else
                {"sleepy": "drowsy", "content": "calm"}.get(feeling, feeling))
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
        elif self.state in ("chase", "hunt", "snack", "fetch"):
            aim.update(spread=1, tuck=0.8, turn=clamp(v.x() / 250, -1, 1), power=0.8,
                       spin=clamp(v.x() * 0.03, -24, 24))
            rig.flap_rate = 4.4
            mood = "happy" if self.state != "hunt" else "focused"
            if self.state == "chase":
                aim["turn"] = clamp(cursor.x() / 60, -1, 1)
                if self.caught:
                    mood = "bliss"
        elif self.state == "trick":
            airborne = TRICK_BY_NAME[self.trick].airborne
            aim.update(spread=0.9 if airborne else 0.35, tuck=1 if airborne else 0,
                       spin=rig.value["spin"], power=0.5 if self.trick == "loop" else 0)
            if self.trick == "flip":
                aim.update(spread=0.25, tuck=1)
            elif self.trick == "whirl":
                aim.update(spread=0.65, tilt=5 * math.sin(math.pi * self.trick_progress))
            elif self.trick == "skywriting":
                aim.update(lean=clamp(v.x() * 0.06, -22, 22), power=0.45, spread=0.9)
                rig.flap_rate = 2.0 if self.trick_gentle else 3.5
            elif self.trick == "juggle":
                beat = self.trick_progress * math.tau * (1.3 if self.trick_gentle else 2.2)
                aim.update(spread=0.6 + 0.2 * math.sin(beat), lean=5 * math.sin(beat),
                           tilt=7 * math.sin(beat), nod=-5)
                rig.juggle = beat
                orb_x, _orb_y, _opacity = juggling_frame(self.trick_progress, self.trick_gentle)[0]
                rig.look = QPointF(clamp(orb_x / 55, -1, 1), -0.8)
            elif self.trick == "wingdance":
                beat = self.trick_progress * math.tau * (2 if self.trick_gentle else 4)
                intensity = 0.45 if self.trick_gentle else 1
                rig.wingdance = beat, intensity
                aim.update(spread=0.5 + 0.3 * math.sin(beat),
                           lean=12 * intensity * math.sin(beat),
                           tilt=-10 * intensity * math.sin(beat),
                           ear_l=-12 * intensity * math.sin(beat),
                           ear_r=-12 * intensity * math.sin(beat))
            elif self.trick == "vanish":
                aim.update(spread=0.55, tilt=5 * math.sin(math.pi * self.trick_progress),
                           point=0.6, nod=-5)
                rig.look = QPointF(0, -0.6)
            elif self.trick == "swoop":
                bank = math.sin(math.tau * self.trick_progress)
                aim.update(spread=1, power=0.55, lean=bank * (8 if self.trick_gentle else 24),
                           turn=bank, tilt=-bank * 8)
                rig.flap_rate = 2 if self.trick_gentle else 3.5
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
            if self.screen_progress() is not None:  # the menu stays open for a switch
                aim.update(point=0, swing=0)
                mood = self.pose_act(aim, mood)
        elif self.state == "tucked":
            alarmed = low or battery.past_limit(info, self.settings.get("limit"))
            low_now = alarmed and self.clock < self.message_until
            near = abs(cursor.x()) < 70 * self.scale and -110 * self.scale < cursor.y() < 40 * self.scale
            if near or low_now:
                self.peeking = self.clock
            # Stays up a moment longer, so the sign doesn't flicker at the edge of his head.
            peek = (self.focus is not None and not self.settings.get("show_sign", False)
                    or bool(self.note) or self.peeking is not False and self.clock - self.peeking < 0.5)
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
        if feeling == "grumpy":
            mood = "grumpy"
            rig.dizzy = False
        rig.aim(**aim)
        rig.mood(mood)
        if self.act == "dance" and self.state == "stand" and random.random() < dt * 1.5:
            rig.burst("note", x=random.choice((-52, 52)), y=-88)
        if self.act == "munch":  # chewing
            t = (self.clock - self.act_start) / self.act_time
            if t < 0.7:
                if feeling != "grumpy":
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
        if act == "screen_off":
            aim.update(nod=5 * swell, tilt=-5 * swell, ear_l=-14 * swell, ear_r=14 * swell)
            rig.look = QPointF(0, 0.8)
            return "calm" if t < 0.4 else "drowsy"
        if act == "screen_on":  # nods off with the screen dark, until it lights up
            if t < 0.28:
                aim.update(nod=7, tilt=-6, ear_l=-22, ear_r=22)
                rig.look = QPointF(0, 0.8)
                return "drowsy"
            if self.settings.get("reduced_motion", False):
                return "happy"
            up = math.sin(math.pi * (t - 0.28) / 0.72)
            aim.update(hop=9 * abs(math.sin(math.tau * (t - 0.28) / 0.72)), spread=0.7 * up)
            return "surprised" if t < 0.4 else "happy"
        if act == "clicked":
            aim.update(spread=0.8 * swell)
            return "happy"
        return mood
