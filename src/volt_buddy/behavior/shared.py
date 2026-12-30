"""Things more than one kind of behavior needs."""
import math

from volt_buddy.character.tricks import TRICK_BY_NAME

BEDTIME, MORNING = 23, 6    # hours of the day (bedtime can be changed in his settings)
FOCUS = 25                 # minutes, unless you ask for something else
TRICKS = tuple(TRICK_BY_NAME)

# Things he does now and then while standing around, and how long they take.
FIDGETS = {"look_left": 1.7, "look_right": 1.7, "ear_flick": 0.5, "stretch": 2.0,
           "hop": 0.6, "read_sign": 1.8, "ruffle": 0.9, "hack": 4.6, "festive": 1.8, "huff": 2.2,
           "dance": 8.4}


def distance_to(a, b):
    return math.hypot(a.x() - b.x(), a.y() - b.y())
