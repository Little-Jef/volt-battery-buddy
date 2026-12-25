"""Volt's mood, and what he remembers about you.

Only counts and dates are kept, in mind.json on this computer: how often he was petted,
fed and thrown, and which days he saw you. Never what you type or which apps you use.
"""
import json
from datetime import date

JOY = {"pet": 0.13, "treat": 0.16, "trick": 0.05, "play": 0.07, "hello": 0.08,
       "throw": 0.02, "rough": -0.17}
BOND = {"pet": 0.012, "treat": 0.015, "trick": 0.004, "play": 0.006, "hello": 0.03,
        "throw": 0.0, "rough": -0.012}
WORK = {"trick": 0.06, "play": 0.12, "throw": 0.05, "rough": 0.05}  # how tiring it is
USUAL = 0.52      # the mood he drifts back to; friends start out a little happier
DEFAULTS = {"joy": 0.6, "bond": 0.05, "worn": 0.0, "met": "", "seen": "", "days": 0, "at": 0.0,
            "pets": 0, "treats": 0, "throws": 0}


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


class Mind:
    def __init__(self, path):
        self.path = path
        self.memory = dict(DEFAULTS)
        try:
            saved = json.loads(path.read_text())
            self.memory.update({k: v for k, v in saved.items()
                                if k in DEFAULTS and isinstance(v, type(DEFAULTS[k]))})
        except (OSError, ValueError, AttributeError):
            pass
        self.rough = []        # when he was last thrown, to tell play from too much
        self.changed = False

    def save(self):
        if self.changed:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.memory, indent=2))
            self.changed = False

    def pass_time(self, now):
        """Feelings fade over a few hours, tiredness in about one. Friendship lasts."""
        m = self.memory
        hours = clamp((now - m["at"]) / 3600, 0, 24 * 60) if m["at"] else 0.0
        m["at"] = float(now)
        usual = USUAL + 0.16 * m["bond"]
        m["joy"] = usual + (m["joy"] - usual) * 0.5 ** (hours / 3)
        m["worn"] *= 0.5 ** hours
        if hours > 48:
            m["bond"] *= 0.99 ** (hours / 24)

    def feel(self, event, now):
        """Something happened to him. Returns what it really was ("throw" can become "rough")."""
        m = self.memory
        if event == "throw":
            self.rough = [t for t in self.rough if now - t < 60] + [now]
            m["throws"] += 1
            if len(self.rough) > 3:  # fun at first, but not over and over
                event = "rough"
        change = JOY[event]
        if change > 0:  # the happier he is, the less each one adds
            change *= 1.3 - m["joy"]
        m["joy"] = clamp(m["joy"] + change)
        m["bond"] = clamp(m["bond"] + BOND[event] * (1 - 0.6 * m["bond"]))
        m["worn"] = clamp(m["worn"] + WORK.get(event, 0))
        if event in ("pet", "treat"):
            m[event + "s"] += 1
        self.changed = True
        return event

    def rest(self):
        self.memory["worn"] = 0.0
        self.changed = True

    def meet(self, today, now):
        """First sight of you today. Returns days since last time (None if you're new), or 0."""
        m = self.memory
        if m["seen"] == today.isoformat():
            return 0
        away = (today - date.fromisoformat(m["seen"])).days if m["seen"] else None
        m["met"] = m["met"] or today.isoformat()
        m["seen"] = today.isoformat()
        m["days"] += 1
        self.feel("hello", now)
        return away

    def tired(self, hour, bedtime):
        """Fresh until the afternoon, then slowly winding down towards bedtime."""
        end = {None: 24, 0: 24}.get(bedtime, bedtime)
        return clamp((hour - 14) / max(end - 14, 1) * 0.75 + self.memory["worn"])

    def mood(self, hour, bedtime):
        joy = self.memory["joy"]
        if joy < 0.3:
            return "grumpy"
        if self.tired(hour, bedtime) > 0.62:
            return "sleepy"
        return "cheerful" if joy > 0.7 else "content"

    def friendship(self):
        bond = self.memory["bond"]
        return ("Getting to know you" if bond < 0.12 else "Friends" if bond < 0.35
                else "Good friends" if bond < 0.7 else "Best friends")

    def about(self, hour, bedtime, today):
        """Two short lines for the panel."""
        m = self.memory
        days = (today - date.fromisoformat(m["met"])).days + 1 if m["met"] else 1

        def count(n, thing):
            return f"{n} {thing}{'' if n == 1 else 's'}"
        return (f"Feeling {self.mood(hour, bedtime)}. {self.friendship()}, day {days}.",
                f"{count(m['pets'], 'cuddle')}, {count(m['treats'], 'bug')} eaten, "
                f"{count(m['throws'], 'throw')}")
