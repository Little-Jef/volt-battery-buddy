"""His mood and memories, and what he wears."""
import logging
import time
from datetime import date

from volt_buddy.behavior.shared import BEDTIME
from volt_buddy.character import outfits


class Feelings:
    def character_state(self):
        bedtime = self.settings.get("bedtime", BEDTIME)
        return {
            "mood": self.feeling,
            "story": self.mind.about(self.hour(), bedtime, self.today()),
            "asleep": self.state in ("sleep", "hang"),
            "fullness": self.mind.memory["fullness"],
            "playfulness": self.mind.memory["playfulness"],
            "unlocks": list(self.mind.memory["unlocks"]),
            "recent": self.recent_interaction,
        }

    def save_mind(self):
        try:
            self.mind.save()
        except OSError as error:
            logging.exception("Could not save Volt's memories")
            message = f"Could not save Volt's memories: {error}"
            if self.dashboard is not None:
                self.dashboard.status.setText(message)
                self.dashboard.announce(message)
            self.say("Couldn't save my memories", 6)

    @property
    def feeling(self):
        return self.mind.mood(self.hour(), self.settings.get("bedtime", BEDTIME))

    def feel_event(self, name):
        """Something nice or not so nice happened. Returns what he made of it."""
        was = self.feeling
        now = time.time()
        self.mind.pass_time(now)
        name = self.mind.feel(name, now)
        recent = {"pet": "Recently: a cuddle with Volt.",
                  "treat": "Recently: Volt enjoyed a treat.",
                  "play": "Recently: a little playtime together.",
                  "trick": "Recently: Volt showed you a trick."}
        if name in recent:
            self.recent_interaction = recent[name]
        self.update_unlocks()
        if was == "grumpy" and self.feeling != "grumpy":
            self.say("Okay, friends!", 3)
            self.rig.burst("heart", 4, y=-88)
        self.save_mind()
        return name

    def greet(self):
        """Say hello the first time he sees you each day."""
        away = self.mind.meet(self.today(), time.time())
        if away == 0:
            return
        self.update_unlocks()
        self.save_mind()
        hello = outfits.greeting(self.today())
        if hello:
            self.say(hello, 6)
        elif away is not None:
            hour = self.hour()
            self.say("I missed you!" if away > 2 else "Good morning!" if hour < 12
                     else "Good afternoon!" if hour < 18 else "Good evening!", 5)
            if self.mind.memory["bond"] > 0.35:
                self.rig.burst("heart", 5, y=-88)

    @staticmethod
    def today():
        return date.today()

    def outfit_now(self):
        chosen = self.settings.get("outfit", "auto")
        if chosen == "auto":
            return outfits.for_today(self.today())
        return None if chosen == "none" else chosen

    def update_unlocks(self):
        chosen = self.settings.get("outfit")
        for name, (counter, threshold, _description) in outfits.MILESTONES.items():
            if self.mind.memory[counter] >= threshold or chosen == name:
                self.mind.unlock(name)

    def outfit_available(self, name):
        return name not in outfits.MILESTONES or name in self.mind.memory["unlocks"]

    def choose_outfit(self, name):
        if name not in dict(outfits.WARDROBE) or not self.outfit_available(name):
            return False
        self.panel.set_option("outfit", name)
        return True

    def dashboard_outfit(self, name):
        if self.choose_outfit(name):
            self.dashboard.wardrobe_note.setText("Volt's new look is ready!")
        else:
            self.dashboard.wardrobe_note.setText("That outfit is not unlocked yet.")
        self.dashboard.update_wardrobe(self.character_state())

    def dress(self):
        """Change clothes if needed, with a twirl if he's free to do one."""
        outfit = self.outfit_now()
        if outfit == self.rig.outfit:
            return
        self.rig.wear(outfit)
        self.rig.burst("snow" if outfit == "santa" else "spark", 22,
                       color=outfits.NEON if outfit == "hacker" else None)
        if self.state in ("stand", "walk"):
            self.do_trick("whirl")
        if outfit == "hacker":
            self.say("I'm in.", 3)
