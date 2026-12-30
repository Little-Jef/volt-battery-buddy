"""Names and playback details shared by Volt's trick entry points."""
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Trick:
    name: str
    title: str
    description: str
    duration: float
    airborne: bool = False


@dataclass(frozen=True)
class TrickFrame:
    x: float = 0.0
    y: float = 0.0
    spin: float | None = None
    whirl: float = 0.0
    toss: float = 0.0
    stride: float | None = None
    opacity: float = 1.0


TRICK_LIST = (
    Trick("flip", "Flip", "A tucked somersault and a soft landing.", 1.35, True),
    Trick("whirl", "Whirl", "A balanced pirouette.", 1.7),
    Trick("toss", "Toss", "A toss and a careful catch.", 1.5),
    Trick("loop", "Loop", "A full airborne loop.", 2.4, True),
    Trick("skywriting", "Skywriting", "Volt traces a star through the air.", 4.8, True),
    Trick("juggle", "Juggling", "A cascade of glowing orbs.", 4.2),
    Trick("wingdance", "Wing dance", "A little dance with wings and feet.", 3.4),
    Trick("vanish", "Magic vanish", "A magical disappearance and return.", 3.2),
    Trick("swoop", "Swooping flight", "A sweeping flight with a gentle landing.", 3.6, True),
)
TRICK_BY_NAME = {trick.name: trick for trick in TRICK_LIST}
SKYWRITING_TRAIL_HEIGHT = 220


def smooth(value):
    value = max(0.0, min(value, 1.0))
    return value * value * (3 - 2 * value)


def skywriting_frame(progress, gentle=False):
    """Return the moving feet and the completed portion of the star in local units."""
    size = 0.45 if gentle else 1.0
    star = [(0.0, -100.0), (28.0, -28.0), (-48.0, -72.0),
            (48.0, -72.0), (-28.0, -28.0), (0.0, -100.0)]
    star = [(x * size, y * size) for x, y in star]
    if progress < 0.16:
        amount = smooth(progress / 0.16)
        return (star[0][0] * amount, star[0][1] * amount), []
    if progress < 0.78:
        index = min(int((progress - 0.16) / 0.62 * 5), 4)
        amount = smooth((progress - 0.16) / 0.62 * 5 - index)
        start, end = star[index], star[index + 1]
        position = (start[0] + (end[0] - start[0]) * amount,
                    start[1] + (end[1] - start[1]) * amount)
        return position, star[:index + 1] + [position]
    if progress < 0.86:
        return star[-1], star
    amount = smooth((progress - 0.86) / 0.14)
    return (star[-1][0] * (1 - amount), star[-1][1] * (1 - amount)), star


def juggling_frame(progress, gentle=False):
    """Orb centers and individual opacity, relative to Volt's feet."""
    count = 2 if gentle else 3
    phase = progress * (2.6 if gentle else 4.4)
    orbs = []
    for index in range(count):
        turn = phase + 2 * index / count
        flight = math.floor(turn)
        amount = turn - flight
        x = (42 if gentle else 55) * (2 * amount - 1) * (1 if flight % 2 == 0 else -1)
        height = ((50 if gentle else 65) if flight % 2 == 0 else (95 if gentle else 135))
        y = -95 - height * 4 * amount * (1 - amount)
        opacity = min(smooth((progress - index * 0.05) / 0.12),
                      smooth((1 - progress - index * 0.04) / 0.16))
        orbs.append((x, y, opacity))
    return orbs


def swooping_frame(progress, gentle=False):
    """A sweeping out-and-back flight, relative to the starting point."""
    amount = smooth(progress)
    width, height = (50, 30) if gentle else (150, 100)
    return (width * math.sin(math.tau * amount),
            -height * math.sin(math.pi * amount))


def vanish_opacity(progress, gentle=False):
    """Keep Volt visible and clickable even at the height of the illusion."""
    amount = smooth((progress - 0.2) / 0.2) * smooth((0.8 - progress) / 0.2)
    return 1 - (0.45 if gentle else 0.82) * amount


def trick_frame(name, progress, gentle=False):
    """The character's movement at a normalized point in a trick."""
    t = max(0.0, min(progress, 1.0))
    ease = smooth(t)
    if name == "flip":
        flight = smooth((t - 0.08) / 0.84)
        return TrickFrame(y=-(25 if gentle else 105) * math.sin(math.pi * flight),
                          spin=-18 * math.sin(math.pi * flight) if gentle else -360 * flight)
    if name == "whirl":
        turn = smooth((t - 0.1) / 0.8)
        return TrickFrame(whirl=0.08 * math.sin(math.pi * turn) if gentle else 2 * turn)
    if name == "toss":
        return TrickFrame(toss=0.1 * math.sin(math.pi * t) if gentle else t)
    if name == "loop":
        angle, radius = math.tau * ease, 25 if gentle else 115
        return TrickFrame(x=radius * math.sin(angle), y=radius * (math.cos(angle) - 1),
                          spin=(-15 if gentle else -40) * math.sin(angle))
    if name == "skywriting":
        (x, y), _trail = skywriting_frame(t, gentle)
        return TrickFrame(x=x, y=y)
    if name == "wingdance":
        return TrickFrame(stride=t * (2 if gentle else 4))
    if name == "vanish":
        return TrickFrame(opacity=vanish_opacity(t, gentle))
    if name == "swoop":
        x, y = swooping_frame(t, gentle)
        return TrickFrame(x=x, y=y)
    if name == "juggle":
        return TrickFrame()
    raise ValueError(f"Unknown trick: {name}")
