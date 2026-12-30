"""Volt's body: joints on springs, a face that blends between moods, and particles.

Nothing in here knows about the desktop. Set targets with aim(), give joints a
push with kick(), call step() to move time forward, and paint() to draw.
Positions are measured from the point between Volt's feet; up is negative.
"""
import math
import random
from functools import lru_cache

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)

from volt_buddy.character import outfits

# name: (starting value, stiffness, damping). Lower damping wobbles for longer.
SPRINGS = {
    "lean": (0, 130, 12),    # whole body, tipping from the feet (degrees)
    "spin": (0, 90, 14),     # whole body, turning around the middle (degrees)
    "squash": (0, 420, 17),  # above 0 is tall and thin, below 0 is short and wide
    "hop": (0, 260, 19),     # height off the ground
    "turn": (0, 90, 16),     # which way the face points, -1 to 1
    "nod": (0, 150, 17),     # head up or down
    "tilt": (0, 110, 12),    # head tipping sideways (degrees)
    "ear_l": (0, 230, 10),
    "ear_r": (0, 230, 10),
    "swing": (0, 75, 4.5),   # the sign, hanging from his hands (degrees)
    "spread": (0, 160, 17),  # wings: 0 folded, 1 open
    "power": (0, 120, 20),   # how hard the wings flap
    "tuck": (0, 160, 18),    # feet pulled up in flight
    "glow": (0, 40, 12),
    "pat": (0, 120, 17),     # one hand: 0 on the sign, 1 on his belly
    "point": (0, 120, 17),   # -1 or 1: points that way with one hand
    "away": (0, 150, 17),    # sign put away, both hands holding the edge he hides behind
    "fan": (0, 120, 17),     # one wing raised to fan his face
    "hang": (0, 90, 16),     # upside down: keeps the sign readable
    "plug": (0, 90, 12),     # charging cable: 0 away, 1 plugged in
    "open": (1, 300, 28), "pupil": (1, 200, 20), "brow": (0, 200, 20), "brow_y": (0, 200, 20),
    "curve": (0.6, 200, 20), "gape": (0, 240, 22), "blush": (0.2, 60, 15), "joy": (0, 220, 26),
}

# Slower than this counts as still. Angles can creep faster unnoticed than sizes can.
STILL = dict.fromkeys(SPRINGS, 0.25)
STILL.update({"lean": 9, "spin": 9, "tilt": 9, "ear_l": 12, "ear_r": 12, "swing": 9, "hop": 6,
              "nod": 6, "brow": 12, "brow_y": 6})

# eyes open, pupil size, brow angle, brow height, smile, mouth open, blush, happy-closed eyes
MOODS = {
    "calm":      (1.00, 1.00, 0, 0, 0.6, 0.0, 0.20, 0),
    "happy":     (1.00, 1.15, -4, -2, 1.0, 0.5, 0.60, 0),
    "bliss":     (1.00, 1.00, 0, -2, 1.0, 0.0, 1.00, 1),
    "surprised": (1.28, 0.65, -8, -6, 0.0, 0.9, 0.20, 0),
    "curious":   (1.12, 1.20, -6, -4, 0.3, 0.0, 0.20, 0),
    "worried":   (1.05, 0.85, -14, -2, -0.8, 0.0, 0.10, 0),
    "focused":   (0.85, 1.00, 12, 1, 0.3, 0.0, 0.20, 0),
    "yawn":      (0.12, 1.00, -6, -4, 0.0, 1.2, 0.20, 0),
    "asleep":    (0.00, 1.00, 0, 1, 0.4, 0.0, 0.35, 0),
    "drowsy":    (0.50, 1.00, -5, 0, 0.2, 0.0, 0.25, 0),
    "cheerful":  (1.00, 1.12, -3, -1, 1.0, 0.0, 0.50, 0),
    "grumpy":    (0.72, 0.90, 17, 3, -0.7, 0.0, 0.05, 0),
    "dizzy":     (1.15, 1.00, -10, -2, -0.4, 0.4, 0.10, 0),
}
FACE = ("open", "pupil", "brow", "brow_y", "curve", "gape", "blush", "joy")

PURPLE, DEEP, DARK = QColor("#bd93f9"), QColor("#8a63d2"), QColor("#21222c")
WING, WING_DARK = QColor("#8f6ddb"), QColor("#5b3f9e")
PINK, YELLOW, CYAN, GREEN = QColor("#ff79c6"), QColor("#f1fa8c"), QColor("#8be9fd"), QColor("#50fa7b")
ORANGE, RED, WHITE = QColor("#ffb86c"), QColor("#ff5555"), QColor("#f8f8f2")
NO_PEN = Qt.PenStyle.NoPen
CANVAS, ANCHOR = 290, QPointF(145, 205)  # canvas size, and where his feet are on it
MIDDLE = -60  # height of the point he spins around
DIP = 61      # how far below the edge his feet go when he hides, so only his eyes show


@lru_cache(maxsize=16)
def spring_factors(milliseconds):
    """How every spring changes over a time step.

    This is the exact solution for a damped spring, so any step length is stable
    and one multiplication per spring is enough.
    """
    t, factors = milliseconds / 1000, {}
    for name, (_start, stiffness, damping) in SPRINGS.items():
        a = damping / 2
        w = math.sqrt(stiffness - a * a)  # all of these springs wobble, so this is positive
        e, c, s = math.exp(-a * t), math.cos(w * t), math.sin(w * t)
        factors[name] = (e * (c + a / w * s), e * s / w,
                         -e * stiffness / w * s, e * (c - a / w * s))
    return factors


def round_pen(color, width):
    return QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin)


def faded(color, alpha):
    color = QColor(color)
    color.setAlphaF(min(max(alpha, 0), 1))
    return color


def clamp(value, low, high):
    return min(max(value, low), high)


def polar(origin, degrees, length):
    a = math.radians(degrees)
    return QPointF(origin.x() + math.cos(a) * length, origin.y() - math.sin(a) * length)


class Rig:
    def __init__(self):
        self.value = {k: float(v[0]) for k, v in SPRINGS.items()}
        self.speed = dict.fromkeys(SPRINGS, 0.0)
        self.target = dict(self.value)
        self.particles = []
        self.clock = 0.0
        self.flap = 0.0          # where the wings are in their beat
        self.flap_rate = 3.0     # beats per second
        self.stride = None       # where the feet are in a step, or None when standing
        self.look = QPointF()    # where the eyes point, each axis -1 to 1
        self.gaze = QPointF()
        self.blink_at, self.blink = 2.0, 0.0
        self.dizzy = self.asleep = False
        self.surge = 0.0         # a wave of power coming in from the charger, 0 to 1
        self.aura = None
        self.shake = 0.0
        self.whirl = 0.0         # pirouette, in turns
        self.toss = 0.0          # sign thrown up and caught, 0 to 1
        self.juggle = None
        self.wingdance = None
        self.trick_opacity = 1.0
        self.page = self.next_page = ("", "", 0, "")  # big text, small text, battery percent, icon
        self.flip = 1.0
        self.moving = False
        self.pictures = {}    # parts of him, and how they looked, kept while he's standing still
        self.wings = {}       # wing pictures by pose, since the same poses come round again
        self.sign, self.sign_of = None, None
        self.outfit = None    # see outfits.py
        self.headphones = False
        self.hacking = False
        self.scale = 1.0      # how big he's drawn, so saved pictures are sharp enough
        self.show_cable = False
        self.show_sign = False
        self.show_percent = False

    def configure(self, settings):
        """Update appearance switches from the saved settings."""
        changed = ((self.show_cable, self.show_sign, self.show_percent)
                   != (settings.get("show_cable", False), settings.get("show_sign", False),
                       settings.get("show_percent", False)))
        self.show_cable = settings.get("show_cable", False)
        self.show_sign = settings.get("show_sign", False)
        self.show_percent = settings.get("show_percent", False)
        if changed:
            self.pictures.clear()
            self.sign_of = None

    # --- controls -------------------------------------------------------
    def aim(self, **targets):
        self.target.update(targets)

    def kick(self, **pushes):
        for name, push in pushes.items():
            self.speed[name] += push

    def mood(self, name):
        self.target.update(zip(FACE, MOODS[name]))

    def moved(self, dvx, dvy):
        """React to the body speeding up or slowing down: loose parts lag behind."""
        dvx, dvy = clamp(dvx, -1500, 1500), clamp(dvy, -1500, 1500)
        self.kick(swing=-dvx * 0.55, ear_l=-dvx * 0.5 - dvy * 0.25, ear_r=-dvx * 0.5 + dvy * 0.25,
                  tilt=-dvx * 0.12, squash=dvy * 0.0012)

    def wear(self, outfit):
        self.outfit = outfit
        self.pictures.clear()
        self.sign_of = None

    def listen(self, headphones):
        self.headphones = headphones
        self.pictures.clear()

    def resize(self, scale):
        self.scale = scale
        self.pictures.clear()
        self.wings.clear()

    def show(self, big, small, percent, icon=""):
        """Change the sign. New words flip into view; the bar just updates."""
        if (big, small) != self.next_page[:2]:
            typing = icon == "code" == self.page[3]  # letters appear one by one
            if self.flip >= 1 and not typing:
                self.flip = 0.0
            self.next_page = (big, small, percent, icon)
            if typing:
                self.page = self.next_page
        else:
            self.next_page = (big, small, percent, icon)
            if self.flip >= 0.5:
                self.page = self.next_page

    def burst(self, kind, count=1, x=0.0, y=-60.0, color=None):
        for _ in range(count):
            self.particles.append(self.particle(kind, x, y, color))

    @staticmethod
    def particle(kind, x, y, color):
        r = random.uniform
        if kind == "spark":
            angle, speed = r(0, math.tau), r(140, 330)
            vx, vy, life = math.cos(angle) * speed, math.sin(angle) * speed, r(0.3, 0.6)
            color = color or random.choice((YELLOW, PINK, CYAN, GREEN))
        elif kind == "dust":
            vx, vy, life = r(-110, 110), r(-45, -10), r(0.35, 0.6)
        elif kind == "heart":
            x, vx, vy, life = x + r(-26, 26), r(-14, 14), r(-62, -40), r(1.0, 1.5)
        elif kind == "zzz":
            vx, vy, life = r(8, 16), r(-24, -17), 2.4
        elif kind == "charge":
            angle, distance = r(0, math.tau), r(58, 84)
            x, y, life = math.cos(angle) * distance, y + math.sin(angle) * distance, r(0.6, 0.9)
            vx, vy = -x / life * 0.8, (-60 - y) / life * 0.8
        elif kind == "crumb":
            vx, vy, life = r(-70, 70), r(-60, 10), r(0.35, 0.6)
        elif kind == "snow":
            x, y = x + r(-75, 75), y + r(-30, 10)
            vx, vy, life = r(-14, 14), r(26, 48), r(1.4, 2.2)
        elif kind == "note":
            x, vx, vy, life = x + r(-8, 8), r(-10, 10), r(-48, -32), r(1.1, 1.6)
            color = color or random.choice((YELLOW, PINK, CYAN, GREEN))
        else:  # sweat
            vx, vy, life = r(-12, 12), r(20, 40), 0.7
        return {"kind": kind, "x": x, "y": y, "vx": vx, "vy": vy, "life": life, "age": 0.0,
                "color": color, "size": r(0.8, 1.2)}

    # --- time -----------------------------------------------------------
    def step(self, dt):
        self.clock += dt
        self.flap = (self.flap + dt * self.flap_rate) % 1
        self.shake = max(self.shake - dt, 0)
        value, speed, moving = self.value, self.speed, False
        factors = spring_factors(max(round(dt * 1000), 1))
        for name, target in self.target.items():
            gap, v = value[name] - target, speed[name]
            if gap == 0 and v == 0:
                continue
            keep, push, pull, slow = factors[name]
            gap, v = keep * gap + push * v, pull * gap + slow * v
            still = STILL[name]
            if abs(v) < still * 0.02 and abs(gap) < still * 0.004:
                gap = v = 0.0
            elif abs(v) > still:
                moving = True
            value[name], speed[name] = target + gap, v
        self.moving = moving
        follow = 1 - math.exp(-dt * 14)
        self.gaze += (self.look - self.gaze) * follow
        if self.clock >= self.blink_at:
            self.blink += dt / 0.17
            if self.blink >= 1:
                self.blink = 0.0
                again = random.random() < 0.18  # sometimes blinks twice
                self.blink_at = self.clock + (0.12 if again else random.uniform(2.2, 6))
        if self.flip < 1:
            before = self.flip
            self.flip = min(self.flip + dt / 0.34, 1)
            if before < 0.5 <= self.flip:
                self.page = self.next_page
        for p in self.particles:
            p["age"] += dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            if p["kind"] in ("spark", "crumb"):
                p["vy"] += 420 * dt
        self.particles = [p for p in self.particles if p["age"] < p["life"]]

    def busy(self):
        """Whether anything is moving enough to need smooth drawing."""
        return (self.surge > 0 or self.hacking or self.body_moving()
                or any(p["kind"] != "zzz" for p in self.particles))

    def body_moving(self):
        """Whether Volt himself is moving, so a saved picture of him won't do."""
        v = self.value
        return bool(self.whirl or self.toss or self.juggle is not None or self.wingdance is not None
                    or self.trick_opacity < 1
                    or self.blink > 0 or self.flip < 1 or self.shake > 0
                    or self.stride is not None or v["power"] > 0.1 or v["pat"] > 0.02
                    or v["fan"] > 0.02 or self.dizzy or self.moving)

    # --- drawing --------------------------------------------------------
    def paint(self, p):
        """Draw with the painter's origin at the point between Volt's feet."""
        p.save()
        p.setOpacity(p.opacity() * self.trick_opacity)
        v = self.value
        breath = math.sin(self.clock * (1.3 if self.asleep else 2.2))
        self.paint_aura(p, v)
        self.paint_particles(p, behind=True)
        if self.body_moving():
            self.paint_volt(p, v, breath)
        else:
            self.paint_still(p, v, breath)
        self.paint_particles(p, behind=False)
        p.restore()

    def compact(self):
        """Whether he fits in the middle of the canvas, with wings folded and nothing flying off."""
        v = self.value
        return (v["spread"] < 0.12 and v["power"] < 0.05 and v["glow"] < 0.03 and v["fan"] < 0.02
                and v["plug"] < 0.03 and abs(v["spin"]) < 3 and abs(v["lean"]) < 9
                and not self.particles)

    def paint_still(self, p, v, breath):
        """Standing still, he only breathes, so stretch a saved picture instead of redrawing.

        Power from the charger and code on his glasses are drawn live, around the saved parts.
        """
        surging = self.surge > 0 and v["plug"] >= 0.04
        glasses = self.hacking and self.outfit == "hacker"
        looks = (self.outfit, self.asleep, round(self.gaze.x(), 1), round(self.gaze.y(), 1),
                 *(round(x, 1 if still > 1 else 2) for x, still in zip(v.values(), STILL.values())))
        stretch = breath * (0.022 if self.asleep else 0.010)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.save()
        toes = 2 * MIDDLE * clamp(v["hang"], 0, 1)  # stretch away from whatever he's holding on to
        p.translate(0, toes)
        p.scale(1 - stretch * 0.62, 1 + stretch)
        p.translate(0, -toes)
        if surging and self.show_cable:
            p.drawPixmap(-ANCHOR, self.picture("cable", looks, v))
            p.save()
            self.stand(p, v, 0)
            self.paint_pulses(p, *self.cable(v))
            p.restore()
        p.drawPixmap(-ANCHOR, self.picture("body", (surging, glasses, *looks), v,
                                           without=("cable",) * surging + ("glasses",) * glasses))
        if self.surge > 0 or glasses:
            p.save()
            self.stand(p, v, 0)
            if self.surge > 0 and self.outfit not in (*outfits.HOODED, *outfits.COVERS_BOLT):
                self.brighten_bolt(p, v)
            if glasses:
                self.to_head(p, v, 0)
                outfits.draw_headwear(p, self.outfit, v, self.clock, self.hacking)
            p.restore()
        p.restore()
        if self.show_sign:
            p.drawPixmap(-ANCHOR, self.picture("sign", (self.page, *looks), v))
        if self.show_sign and self.shimmering():
            p.save()
            self.stand(p, v, 0)
            p.save()
            self.to_sign(p, v, 0)
            self.paint_shimmer(p)
            p.restore()
            self.paint_hands(p, self.hands(v, 0))  # they hold the sign from the front
            p.restore()

    def picture(self, part, looks, v, without=()):
        """A saved picture of part of him, drawn again only if it would look different."""
        before, picture = self.pictures.get(part, (None, None))
        if before != looks:
            sharp = max(self.scale, 1)
            picture = QPixmap(math.ceil(CANVAS * sharp), math.ceil(CANVAS * sharp))
            picture.setDevicePixelRatio(sharp)
            picture.fill(Qt.GlobalColor.transparent)
            painter = QPainter(picture)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.translate(ANCHOR)
            self.paint_volt(painter, v, 0, part, without)
            painter.end()
            self.pictures[part] = looks, picture
        return picture

    def stand(self, p, v, breath):
        """Move the painter to match how his whole body is leaning, hopping and squashing."""
        if self.shake > 0:
            p.translate(3 * math.sin(self.clock * 90), 1.5 * math.cos(self.clock * 77))
        p.translate(0, -v["hop"])
        p.translate(0, MIDDLE)
        p.rotate(v["spin"])
        p.translate(0, -MIDDLE)
        p.rotate(v["lean"])
        squash = clamp(v["squash"] + breath * (0.022 if self.asleep else 0.010), -0.38, 0.2)
        width = math.cos(math.tau * self.whirl)  # narrows and widens as he spins round
        p.scale((1 - squash * 0.62) * math.copysign(max(abs(width), 0.12), 1), 1 + squash)

    def hands(self, v, breath):
        sway = math.radians(v["swing"])
        hands = [QPointF(s * 46 + math.sin(sway) * 8, -121 + s * math.sin(sway) * 40 - breath * 0.8)
                 for s in (-1, 1)]
        if self.juggle is not None and not self.show_sign:
            hands = [QPointF(s * 50, -91 + 7 * math.sin(self.juggle + s * math.pi / 2))
                     for s in (-1, 1)]
        if v["pat"] > 0.02:  # lets go with one hand to pat his belly
            tap = abs(math.sin(self.clock * 7)) * 5
            hands[1] += (QPointF(13 + tap, -26) - hands[1]) * clamp(v["pat"], 0, 1)
        if abs(v["point"]) > 0.02:
            which = 1 if v["point"] > 0 else 0
            away = QPointF((78 if which else -78), -70 + 2 * math.sin(self.clock * 5))
            hands[which] += (away - hands[which]) * clamp(abs(v["point"]), 0, 1)
        if v["away"] > 0.01:
            for side, hand in zip((-1, 1), hands):
                hand += (QPointF(side * 47, -DIP - 3) - hand) * clamp(v["away"], 0, 1)
        return hands

    @staticmethod
    def paint_hands(p, hands):
        for hand in hands:
            p.setPen(QPen(DEEP, 1.5))
            p.setBrush(PURPLE)
            p.drawEllipse(hand, 6, 6)

    def paint_volt(self, p, v, breath, part="all", without=()):
        """Draw all of him, or only his "cable", "body" or "sign"."""
        p.save()
        self.stand(p, v, breath)
        if part == "cable":
            if self.show_cable:
                self.paint_cable(p, v, pulses=False)
            p.restore()
            return
        if part != "sign":
            if self.show_cable and "cable" not in without:
                self.paint_cable(p, v)
            for side in (-1, 1):
                self.paint_wing(p, v, side)
            self.paint_feet(p, v)
            self.paint_body(p, v, part)
        hands = self.hands(v, breath)
        show_hands = self.show_sign or self.juggle is not None or bool(self.toss)
        for side, hand in zip((-1, 1), hands if show_hands and part != "sign" else ()):
            arm = QPainterPath(QPointF(side * 21, -42))
            bend = QPointF(side * 50, -66 + (24 * v["pat"] if side > 0 else 0))
            arm.quadTo(bend, hand)
            p.setBrush(Qt.BrushStyle.NoBrush)
            edge, sleeve = outfits.SLEEVES.get(self.outfit, (DEEP, "#a67bee"))
            p.setPen(round_pen(edge, 10))
            p.drawPath(arm)
            p.setPen(round_pen(sleeve, 7))
            p.drawPath(arm)
        if part != "sign":
            self.paint_head(p, v, breath, without)
        if part != "body":
            if self.show_sign or self.toss:
                self.paint_sign(p, v, breath, part)
            if show_hands:
                self.paint_hands(p, hands)
        p.restore()

    def paint_aura(self, p, v):
        if v["glow"] < 0.03:
            return
        if self.aura is None:
            self.aura = QPixmap(200, 200)
            self.aura.fill(Qt.GlobalColor.transparent)
            glow = QRadialGradient(QPointF(100, 100), 100)
            glow.setColorAt(0, faded(YELLOW, 0.4))
            glow.setColorAt(0.55, faded(GREEN, 0.16))
            glow.setColorAt(1, faded(GREEN, 0))
            painter = QPainter(self.aura)
            painter.fillRect(0, 0, 200, 200, QBrush(glow))
            painter.end()
        p.setOpacity(clamp(v["glow"] * (0.6 + 0.12 * math.sin(self.clock * 1.5) + 0.25 * self.surge), 0, 1))
        p.drawPixmap(QPointF(-100, MIDDLE - v["hop"] - 100), self.aura)
        p.setOpacity(1)

    @staticmethod
    def cable(v):
        """The cable's path, and where its plug is."""
        reach = v["plug"]
        end = QPointF(-120 + 95 * reach, 10 - 36 * min(reach, 1.1))
        path = QPainterPath(QPointF(-138, 2))
        path.cubicTo(QPointF(-105, 6), QPointF(end.x() - 34, 8), end)
        return path, end

    def paint_cable(self, p, v, pulses=True):
        reach = v["plug"]
        if reach < 0.04:
            return
        cable, end = self.cable(v)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for color, width in ((DARK, 7), (QColor("#565a73"), 4)):
            fade = QLinearGradient(-138, 0, -70, 0)
            fade.setColorAt(0, faded(color, 0))
            fade.setColorAt(1, faded(color, min(reach * 2, 1)))
            p.setPen(QPen(QBrush(fade), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPath(cable)
        if pulses and self.surge > 0:
            self.paint_pulses(p, cable, end)
        else:
            self.paint_plug(p, end)

    def paint_pulses(self, p, cable, end):
        """Power travelling along the cable and into the plug."""
        p.setPen(NO_PEN)
        for i in range(3):
            t = (self.clock * 0.9 + i / 3) % 1
            p.setBrush(faded(YELLOW, math.sin(math.pi * t) * self.surge))
            p.drawEllipse(cable.pointAtPercent(t), 3.2, 3.2)
        self.paint_plug(p, end)

    @staticmethod
    def paint_plug(p, end):
        p.setPen(NO_PEN)
        p.setBrush(QColor("#d5d8e6"))
        p.drawRoundedRect(QRectF(end.x() - 13, end.y() - 6, 15, 12), 3, 3)

    def paint_wing(self, p, v, side):
        spread = clamp(v["spread"], -0.1, 1.15)
        if self.wingdance is not None:
            phase, strength = self.wingdance
            spread = clamp(spread + side * 0.35 * strength * math.sin(phase), -0.1, 1.15)
        fan = clamp(v["fan"], 0, 1) if side > 0 else 0
        spread += (0.9 - spread) * fan
        beat = math.sin(math.tau * self.flap) * v["power"]
        late = math.sin(math.tau * (self.flap - 0.13)) * v["power"]  # tips trail the shoulder
        rest = math.sin(self.clock * 2.2 + 0.6) * 2
        upper = 58 - 22 * spread + beat * 42 + rest
        hand = -72 + 82 * spread + late * 58 + rest
        upper += (24 - upper) * fan
        hand += (84 + 24 * math.sin(self.clock * 15) - hand) * fan
        fine = 5 if v["power"] > 0.3 or fan > 0.5 else 1  # a fast wing hides coarse steps
        pose = (round(upper / fine) * fine, round(hand / fine) * fine, round(spread, 1))
        picture = self.wings.get(pose)
        if picture is None:
            if len(self.wings) > 90:
                self.wings.clear()
            sharp = max(self.scale, 1)
            picture = QPixmap(math.ceil(116 * sharp), math.ceil(176 * sharp))
            picture.setDevicePixelRatio(sharp)
            picture.fill(Qt.GlobalColor.transparent)
            painter = QPainter(picture)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.translate(-4, 146)
            self.draw_wing(painter, *pose)
            painter.end()
            self.wings[pose] = picture
        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.scale(side, 1)
        p.drawPixmap(4, -146, picture)
        p.restore()

    @staticmethod
    def draw_wing(p, upper, hand, spread):
        shoulder = QPointF(18, -46)
        wrist = polar(shoulder, upper, 25 + 9 * spread)
        tip = polar(wrist, hand, 42 + 14 * spread)
        second = polar(wrist, hand - 20 - 24 * spread, 38 + 8 * spread)
        third = polar(wrist, hand - 34 - 52 * spread, 32 + 6 * spread)
        hip = QPointF(15, -18)

        def scallop(path, a, b):  # the skin between two fingers curves in toward the wrist
            middle = (a + b) / 2
            path.quadTo(middle + (wrist - middle) * 0.36, b)

        skin = QPainterPath(shoulder)
        skin.quadTo((shoulder + wrist) / 2 + QPointF(-1, -3), wrist)
        skin.quadTo((wrist + tip) / 2 + QPointF(0, -4 * spread), tip)
        scallop(skin, tip, second)
        scallop(skin, second, third)
        scallop(skin, third, hip)
        skin.closeSubpath()
        shade = QLinearGradient(shoulder, tip)
        shade.setColorAt(0, WING_DARK)
        shade.setColorAt(1, WING)
        p.setPen(round_pen(WING_DARK, 1.5))
        p.setBrush(QBrush(shade))
        p.drawPath(skin)
        p.setPen(round_pen("#a98cf0", 2))
        for finger in (second, third):
            p.drawLine(wrist, finger)
        p.setPen(round_pen("#a98cf0", 4))
        p.drawPolyline(QPolygonF([shoulder, wrist, tip]))
        p.setPen(NO_PEN)
        p.setBrush(WHITE)
        p.drawEllipse(polar(wrist, 80, 3), 2, 3)

    def paint_feet(self, p, v):
        p.setPen(QPen(QColor("#d98f45"), 1.2))
        p.setBrush(ORANGE)
        for side in (-1, 1):
            x, y = side * 13, -5 - v["tuck"] * 7
            if self.stride is not None:
                phase = math.tau * self.stride + (0 if side > 0 else math.pi)
                x += 7 * math.cos(phase) * (1 if v["turn"] >= 0 else -1)
                y -= max(math.sin(phase), 0) * 7
            p.save()
            p.translate(x, y)
            p.rotate(side * 14 * v["tuck"])
            for toe in (-5, 0, 5):
                p.drawEllipse(QPointF(toe, 2), 3.4, 3.6)
            p.drawEllipse(QPointF(0, 0), 8, 5)
            p.restore()

    def paint_body(self, p, v, part="all"):
        if self.outfit in outfits.HOODED:
            outfits.draw_clothes(p, self.outfit, v)
            return
        coat = QLinearGradient(0, -62, 0, -4)
        coat.setColorAt(0, PURPLE)
        coat.setColorAt(1, DEEP)
        p.setPen(NO_PEN)
        p.setBrush(QBrush(coat))
        p.drawEllipse(QPointF(0, -32), 28, 28)
        p.setBrush(QColor("#dcc8ff"))
        p.drawEllipse(QPointF(v["turn"] * 4, -27), 18, 19)
        bolt = self.bolt(v)
        p.setBrush(faded(DEEP, 0.55))
        p.drawPolygon(bolt)
        if v["glow"] > 0.03:
            p.setPen(QPen(faded(ORANGE, v["glow"]), 1.5))
            p.setBrush(faded(YELLOW, v["glow"] * 0.8))
            p.drawPolygon(bolt)
            if part == "all" and self.surge > 0:
                self.brighten_bolt(p, v)
        outfits.draw_body_accessory(p, self.outfit, v)

    @staticmethod
    def bolt(v):
        return QPolygonF([QPointF(x + v["turn"] * 4, y - 27) for x, y in
                          ((3, -12), (-7, 2), (-1, 2), (-3, 12), (7, -3), (1, -3))])

    def brighten_bolt(self, p, v):
        """The bolt on his belly shines brighter as power comes in."""
        if v["glow"] > 0.03:
            glow = min(v["glow"], 1)
            p.setPen(QPen(faded(ORANGE, glow), 1.5))
            # On top of the bolt's usual 80%, this adds up to a full glow at the peak.
            p.setBrush(faded(YELLOW, 0.2 * glow * self.surge / (1 - 0.8 * glow)))
            p.drawPolygon(self.bolt(v))

    @staticmethod
    def to_head(p, v, breath):
        """Move the painter to the middle of his head."""
        p.translate(v["turn"] * 3, -52 - v["nod"] - breath)
        p.rotate(v["tilt"])
        p.translate(0, -18)

    def paint_head(self, p, v, breath, without=()):
        p.save()
        self.to_head(p, v, breath)
        for side, lag in ((-1, v["ear_l"]), (1, v["ear_r"])):
            p.save()
            p.translate(side * 21 + v["turn"] * 2, -17)
            p.rotate(clamp(lag, -50, 50) + side * 12)
            for color, size in ((DEEP, 1.0), (PURPLE, 0.92), (PINK, 0.55)):
                ear = QPainterPath(QPointF(-12 * size, 8))
                ear.quadTo(QPointF(-9 * size, -18 * size), QPointF(side * 3, -35 * size))
                ear.quadTo(QPointF(11 * size, -16 * size), QPointF(12 * size, 8))
                ear.closeSubpath()
                p.setPen(NO_PEN)
                p.setBrush(color)
                p.drawPath(ear)
            p.restore()
        fur = QRadialGradient(QPointF(-8, -12), 52)
        fur.setColorAt(0, QColor("#d3b5ff"))
        fur.setColorAt(0.6, PURPLE)
        fur.setColorAt(1, QColor("#a27ae8"))
        p.setPen(NO_PEN)
        p.setBrush(QBrush(fur))
        p.drawEllipse(QPointF(0, 0), 36, 30)
        tuft = QPainterPath(QPointF(-7, -28))
        tuft.quadTo(QPointF(-4, -37), QPointF(-6, -40))
        tuft.quadTo(QPointF(1, -37), QPointF(2, -33))
        tuft.quadTo(QPointF(5, -37), QPointF(9, -37))
        tuft.quadTo(QPointF(6, -32), QPointF(7, -27))
        if self.outfit is None:
            p.drawPath(tuft)
        outfits.draw_hood(p, self.outfit, v)
        p.save()

        p.translate(v["turn"] * 8, 0)  # sliding the face around makes the head look round
        p.setBrush(faded(PINK, v["blush"] * 0.55))
        for side in (-1, 1):
            p.drawEllipse(QPointF(side * 24, 9), 6.5, 4)
        shut = math.sin(math.pi * self.blink) if self.blink > 0 else 0
        for side in (-1, 1):
            self.paint_eye(p, v, side, clamp(v["open"], 0, 1.35) * (1 - shut))
        p.setPen(round_pen(DARK, 1.8))
        p.setBrush(WING_DARK)
        p.setPen(NO_PEN)
        p.drawEllipse(QPointF(0, 6), 2.6, 1.8)
        self.paint_mouth(p, v)
        p.restore()
        if self.headphones:
            outfits.draw_headphones(p, self.outfit, v)
        if "glasses" not in without:
            outfits.draw_headwear(p, self.outfit, v, self.clock, self.hacking)
        p.restore()

    def paint_eye(self, p, v, side, amount):
        x = side * 14 * (1 - 0.08 * v["turn"] * side)
        p.save()
        p.translate(x, -3)
        if self.dizzy:
            p.setPen(NO_PEN)
            p.setBrush(WHITE)
            p.drawEllipse(QPointF(0, 0), 10, 11)
            swirl = QPolygonF([polar(QPointF(0, 0), a * side + self.clock * 420, a / 95)
                               for a in range(0, 810, 45)])
            p.setPen(round_pen(DARK, 1.6))
            p.drawPolyline(swirl)
        elif v["joy"] > 0.5 or amount < 0.14:  # closed: curved up when happy, down when asleep
            bend = -6 if v["joy"] > 0.5 else 4
            line = QPainterPath(QPointF(-8, -bend * 0.3))
            line.quadTo(QPointF(0, bend * 1.4), QPointF(8, -bend * 0.3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(round_pen(DARK, 2.6))
            p.drawPath(line)
        else:
            tall = 11 * amount
            white = QPainterPath()
            white.addEllipse(QPointF(0, 0), 10, tall)
            p.setPen(NO_PEN)
            p.setBrush(WHITE)
            p.drawPath(white)
            p.save()
            p.setClipPath(white, Qt.ClipOperation.IntersectClip)
            spot = QPointF(self.gaze.x() * 4.2, self.gaze.y() * 4.2)
            size = clamp(v["pupil"], 0.4, 1.4)
            p.setBrush(DARK)
            p.drawEllipse(spot, 5.6 * size, 6.4 * size)
            p.setBrush(WHITE)
            p.drawEllipse(spot + QPointF(-1.8, -2.4) * size, 2 * size, 2 * size)
            p.drawEllipse(spot + QPointF(2, 2.2) * size, 1 * size, 1 * size)
            p.restore()
        p.translate(0, -15 + v["brow_y"])
        p.rotate(-side * v["brow"])  # above 0 is a frown, below 0 is worried
        p.setPen(round_pen(WING_DARK, 2.6))
        p.drawLine(QPointF(-5, 0), QPointF(5, 0))
        p.restore()

    def paint_mouth(self, p, v):
        curve, gape = v["curve"], max(v["gape"], 0)
        if gape > 0.12:
            width = 7 + 2 * max(curve, 0)
            mouth = QPainterPath(QPointF(-width, 13 - curve * 2))
            mouth.quadTo(QPointF(0, 13 - (1 - curve) * 6 * gape), QPointF(width, 13 - curve * 2))
            mouth.quadTo(QPointF(0, 14 + 17 * gape), QPointF(-width, 13 - curve * 2))
            p.setPen(NO_PEN)
            p.setBrush(QColor("#4a2545"))
            p.drawPath(mouth)
            p.save()
            p.setClipPath(mouth, Qt.ClipOperation.IntersectClip)
            p.setBrush(PINK)
            p.drawEllipse(QPointF(0, 14 + 9 * gape), 5, 4)
            p.restore()
        else:
            smile = QPainterPath(QPointF(-7, 13 - curve * 2))
            smile.quadTo(QPointF(0, 13 + curve * 7), QPointF(7, 13 - curve * 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(round_pen(DARK, 2))
            p.drawPath(smile)
        if curve > 0.2:  # one little fang
            y = 13 + (0 if gape > 0.12 else curve * 1.6)
            p.setPen(NO_PEN)
            p.setBrush(WHITE)
            p.drawPolygon(QPolygonF([QPointF(-5, y), QPointF(-1.5, y + 0.8), QPointF(-3.2, y + 5)]))

    def to_sign(self, p, v, breath):
        """Move the painter to the middle of his sign."""
        out = 1 - clamp(v["away"], 0, 1)
        p.translate(0, 80 * (1 - out))
        p.setOpacity(p.opacity() * min(out * 2, 1))
        p.translate(math.sin(math.radians(v["swing"])) * 8, -121 - breath * 0.8)
        p.rotate(v["swing"])
        p.translate(0, -28)
        if self.toss:
            p.translate(0, -(24 if self.show_sign else 42) * math.sin(math.pi * self.toss))
            p.scale(1, max(abs(math.cos(math.tau * 1.5 * self.toss)), 0.05))  # like a coin
        p.rotate(180 * v["hang"])
        p.scale(1, max(abs(math.cos(math.pi * self.flip)), 0.04))

    def paint_sign(self, p, v, breath, part="all"):
        if v["away"] > 0.97:
            return
        p.save()
        self.to_sign(p, v, breath)
        if not self.show_sign:
            if self.toss:
                star = QPolygonF()
                for index in range(10):
                    angle = -math.pi / 2 + index * math.pi / 5
                    radius = 12 if index % 2 == 0 else 5
                    star.append(QPointF(radius * math.cos(angle), radius * math.sin(angle)))
                p.setPen(QPen(QColor("#fff6d1"), 1.5))
                p.setBrush(QColor("#ffcf76"))
                p.drawPolygon(star)
            p.restore()
            return
        if self.sign_of != self.page:
            self.sign_of = self.page
            self.sign = QPixmap(256, 120)  # double size, so it stays sharp when tilted
            self.sign.setDevicePixelRatio(2)
            self.sign.fill(Qt.GlobalColor.transparent)
            painter = QPainter(self.sign)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.translate(64, 30)
            self.draw_sign(painter)
            painter.end()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(QPointF(-64, -30), self.sign)
        if part == "all" and self.shimmering():
            self.paint_shimmer(p)
        p.restore()

    def shimmering(self):
        if not self.show_percent:
            return False
        _big, small, percent, icon = self.page
        return bool(small and not icon and self.surge > 0 and percent < 100
                    and self.value["away"] <= 0.97)

    def paint_shimmer(self, p):
        """A gleam that runs along the battery bar while power comes in."""
        x = -50 + (self.clock * 45) % max(self.page[2], 6)
        p.setPen(NO_PEN)
        p.setBrush(faded(WHITE, 0.75 * self.surge))
        p.drawEllipse(QPointF(x, 20.5), 3, 2)

    def draw_sign(self, p):
        terminal = self.outfit == "hacker"
        p.setPen(QPen(GREEN if terminal else QColor("#6272a4"), 2))
        p.setBrush(QColor("#0b120d" if terminal else "#282a36"))
        p.drawRoundedRect(QRectF(-62, -28, 124, 56), 9, 9)
        outfits.decorate_sign(p, self.outfit)
        big, small, percent, icon = self.page
        font = p.font()
        if terminal:
            outfits.terminal_font(font)
        ink, soft = (GREEN, QColor("#c6f7d0")) if terminal else (WHITE, WHITE)
        middle, center = Qt.AlignmentFlag.AlignVCenter, Qt.AlignmentFlag.AlignCenter

        def write(text, box, size, color, align=center, bold=True):
            font.setBold(bold)
            font.setPixelSize(size)
            while size > 9 and QFontMetricsF(font).horizontalAdvance(text) > box.width():
                size -= 1
                font.setPixelSize(size)
            p.setFont(font)
            p.setPen(color)
            p.drawText(box, align, text)

        if icon == "code":
            write("$ " + big + ("" if small else "_"), QRectF(-54, -22, 110, 20), 12, ink, middle)
            write(small, QRectF(-54, 0, 110, 20), 12, soft, middle, bold=False)
        elif icon == "note":  # any length, so make the letters as big as will fit
            box = QRectF(-56, -26, 112, 52)
            wrap = center | Qt.TextFlag.TextWordWrap
            font.setBold(True)
            for size in range(17, 7, -1):
                font.setPixelSize(size)
                measure = QFontMetricsF(font)
                fits = max(map(measure.horizontalAdvance, big.split())) <= box.width()
                if fits and measure.boundingRect(box, wrap, big).height() <= box.height():
                    break
            if not fits:  # a very long word, such as a link
                wrap |= Qt.TextFlag.TextWrapAnywhere
            p.setFont(font)
            p.setPen(ink)
            p.drawText(box, wrap, big)
        elif icon:
            self.paint_icon(p, icon)
            write(big, QRectF(-24, -26, 82, 30), 15, ink, middle)
            write(small, QRectF(-24, 2, 82, 18), 12, soft, middle, bold=False)
        elif not small:
            write(big, QRectF(-58, -28, 116, 56), 16, ink)
        else:
            write(big, QRectF(-58, -26, 116, 26), 21, ink)
            write(small, QRectF(-58, -2, 116, 16), 12, soft, bold=False)
            if self.show_percent:
                p.setPen(NO_PEN)
                p.setBrush(QColor("#1d3324" if terminal else "#44475a"))
                p.drawRoundedRect(QRectF(-50, 18, 100, 5), 2.5, 2.5)
                p.setBrush(GREEN if percent > 40 else ORANGE if percent > 20 else RED)
                p.drawRoundedRect(QRectF(-50, 18, max(percent, 5), 5), 2.5, 2.5)

    @staticmethod
    def paint_icon(p, icon):
        """A small picture on the left of the sign."""
        p.save()
        p.translate(-42, 0)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if icon in ("wifi", "no-wifi"):
            color = GREEN if icon == "wifi" else QColor("#8a90ad")
            p.setPen(round_pen(color, 2.8))
            for r in (6, 11, 16):
                p.drawArc(QRectF(-r, 8 - r, 2 * r, 2 * r), 48 * 16, 84 * 16)
            p.setPen(NO_PEN)
            p.setBrush(color)
            p.drawEllipse(QPointF(0, 8), 2.4, 2.4)
            if icon == "no-wifi":
                p.setPen(round_pen(RED, 3))
                p.drawLine(QPointF(-11, -9), QPointF(11, 11))
        elif icon == "hot":
            p.setPen(round_pen(WHITE, 2))
            p.drawRoundedRect(QRectF(-4, -15, 8, 22), 4, 4)
            p.setPen(NO_PEN)
            p.setBrush(RED)
            p.drawEllipse(QPointF(0, 9), 6.5, 6.5)
            p.drawRect(QRectF(-1.8, -7, 3.6, 14))
        elif icon == "usb":
            p.setPen(NO_PEN)
            p.setBrush(QColor("#d5d8e6"))
            p.drawRect(QRectF(-5, -15, 10, 10))
            p.setBrush(CYAN)
            p.drawRoundedRect(QRectF(-8, -6, 16, 21), 3, 3)
        elif icon == "moon":
            moon = QPainterPath()
            moon.addEllipse(QPointF(0, 0), 11, 11)
            bite = QPainterPath()
            bite.addEllipse(QPointF(6, -4), 9.5, 9.5)
            p.setPen(NO_PEN)
            p.setBrush(YELLOW)
            p.drawPath(moon.subtracted(bite))
        p.restore()

    def paint_particles(self, p, behind):
        for q in self.particles:
            if (q["kind"] in ("dust", "charge")) != behind:
                continue
            t = q["age"] / q["life"]
            at, size, fade = QPointF(q["x"], q["y"]), q["size"], 1 - t
            p.setPen(NO_PEN)
            if q["kind"] == "spark":
                p.setPen(round_pen(faded(q["color"], fade), 3 * size))
                p.drawLine(at, at - QPointF(q["vx"], q["vy"]) * 0.03)
            elif q["kind"] == "dust":
                p.setBrush(faded("#d5d8e6", fade * 0.45))
                p.drawEllipse(at, 4 + 7 * t, 3 + 5 * t)
            elif q["kind"] == "charge":
                p.setBrush(faded(YELLOW, math.sin(math.pi * t)))
                p.drawEllipse(at, 2.4 * size, 2.4 * size)
            elif q["kind"] == "crumb":
                p.setBrush(faded(YELLOW, fade))
                p.drawEllipse(at, 2.6 * size, 2.6 * size)
            elif q["kind"] == "snow":
                p.setBrush(faded(WHITE, min(fade * 2, 0.9)))
                p.drawEllipse(at + QPointF(4 * math.sin(q["age"] * 3 + q["x"]), 0), 2.3 * size, 2.3 * size)
            elif q["kind"] == "heart":
                s = 7 * size * min(t * 6, 1)
                at += QPointF(math.sin(q["age"] * 4) * 4, 0)
                heart = QPainterPath(at + QPointF(0, s))
                heart.cubicTo(at + QPointF(-s * 1.7, -s * 0.2), at + QPointF(-s * 0.8, -s * 1.3),
                              at + QPointF(0, -s * 0.4))
                heart.cubicTo(at + QPointF(s * 0.8, -s * 1.3), at + QPointF(s * 1.7, -s * 0.2),
                              at + QPointF(0, s))
                p.setBrush(faded(PINK, min(fade * 2, 1)))
                p.drawPath(heart)
            elif q["kind"] == "note":
                at += QPointF(math.sin(q["age"] * 5) * 4, 0)
                color, s = faded(q["color"], min(fade * 2, 1)), size * 1.1
                p.setBrush(color)
                p.drawEllipse(at, 3.6 * s, 2.8 * s)
                p.setPen(round_pen(color, 1.7 * s))
                p.drawPolyline(QPolygonF([at + QPointF(3 * s, 0), at + QPointF(3 * s, -12 * s),
                                          at + QPointF(7.5 * s, -8.5 * s)]))
            elif q["kind"] == "zzz":
                font = p.font()
                font.setBold(True)
                font.setPixelSize(int(10 + 8 * t))
                p.setFont(font)
                p.setPen(faded(WHITE, math.sin(math.pi * t)))
                p.drawText(at, "z")
            else:
                p.setBrush(faded(CYAN, min(fade * 2, 1)))
                p.drawEllipse(at, 2.6, 4)
