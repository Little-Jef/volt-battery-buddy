"""Getting from one place to another: walking, flying, falling and settling down."""
import math
import random

from PyQt6.QtCore import QPointF

from volt_buddy.behavior.shared import FIDGETS
from volt_buddy.character.rig import clamp

GRAVITY = 2600


class Moving:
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

    def steer(self, target, dt, limit=900):
        """Fly smoothly towards a moving spot, leaning into it."""
        pull = (target - self.feet) * 22 - self.velocity * 7.5
        speed = self.velocity + pull * min(dt, 0.04)
        fast = math.hypot(speed.x(), speed.y())
        if fast > limit:
            speed *= limit / fast
        self.feet += speed * dt

    def nap(self):
        if self.state in ("stand", "walk"):
            self.cancel_game()
            self.interrupt()
            self.napping = True
            self.mind.rest()
            self.go("sleep")

    def when_landed(self, action):
        """Do it now, or as soon as he's back on his feet."""
        if self.state in ("fly", "crouch"):
            self.after_landing = action
        else:
            action()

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

    def step_walk(self, dt):
        if not self.ride(dt):
            return
        gap = self.walk_to - self.feet.x()
        ramp = min((self.clock - self.since) / 0.3, abs(gap) / 24, 1)
        pace = 78 * max(ramp, 0.2)
        if abs(gap) < 2 or self.queue or self.dashboard.opened or self.clock < self.petted_until:
            self.go("stand")
            self.next_walk = (self.clock + random.uniform(15, 40) * self.energy[1]
                              * (1 if self.away < 30 else 3))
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
