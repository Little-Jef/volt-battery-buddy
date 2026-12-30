"""Games, treats, bugs and chasing the mouse."""
import math
import random
import time

from PyQt6.QtCore import QPointF

from volt_buddy.behavior.shared import FIDGETS, distance_to
from volt_buddy.character.prop import PlayToken
from volt_buddy.character.rig import clamp
from volt_buddy.computer.desktop import monitor_at
from volt_buddy.power import battery


class Playing:
    def dashboard_care(self, action):
        _success, message = self.care_action(action)
        self.companion.announce(message)
        self.companion.refresh_system()

    def dashboard_play(self, action):
        if action in ("trick", "chase"):
            if self.game is not None or self.locked or self.frozen or not self.isVisible():
                self.companion.announce("Finish the current game and bring Volt back before playing.")
            elif action == "chase" and self.hushed:
                self.companion.announce("Turn off focus or quiet mode before mouse chase.")
            elif self.state not in ("stand", "walk") or (action == "chase" and self.settings.get("stay")):
                self.companion.announce("Wake Volt first; mouse chase also needs Stay here turned off.")
            elif action == "chase":
                self.panel.pop_close()
                self.start_chase()
                self.companion.game_status.setText("Mouse chase in progress")
                self.companion.announce("Volt is following your mouse.", self.companion.game_status)
            else:
                self.dashboard_trick("")
            return
        keyboard = action == "fetch_keyboard"
        success, message = self.start_game("fetch" if keyboard else action, keyboard)
        self.companion.announce(message)
        if success:
            self.companion.set_game_state("fetch" if keyboard else action)

    def start_chase(self, seconds=9):
        """Follow the mouse around, always staying a polite distance from it."""
        if self.state in ("sleep", "hang"):
            self.wake()
            return
        if self.state not in ("stand", "walk") or self.settings.get("stay"):
            return
        self.interrupt()
        self.feel_event("play")
        self.caught = None
        self.chase_until = self.clock + seconds
        self.chase_side = 1 if self.feet.x() > self.cursor.x() else -1
        self.say("Gonna getcha!", 2.5)
        self.go("chase")
        self.rig.kick(squash=3)

    def step_chase(self, dt):
        if self.panel.opened or self.clock > self.chase_until:
            self.fly_back()
            return
        still = self.clock - self.cursor_moved
        if self.caught is None and still > 1.3 and self.clock - self.since > 2:
            self.caught = self.clock
            self.say("Got you!", 2.5)
            self.rig.burst("heart", 3, y=-95)
            self.chase_until = self.clock + 1.8
        gap = (84 if self.caught else 135) * self.scale
        area = monitor_at(self.cursor)
        if self.cursor.x() + self.chase_side * gap > area.right() - self.half:
            self.chase_side = -1
        elif self.cursor.x() + self.chase_side * gap < area.left() + self.half:
            self.chase_side = 1
        bob = 7 * math.sin(self.clock * 5)
        self.steer(self.on_screen(self.cursor + QPointF(self.chase_side * gap, 75 * self.scale + bob)), dt)

    def release_bug(self):
        """Let a firefly out. Feed it to him, or he'll catch it himself."""
        if self.game is not None:
            self.say("Let's finish our game first!", 3)
            return
        self.release_snack("bug")

    def release_snack(self, kind):
        if self.state in ("sleep", "hang"):
            self.wake()
        area = self.area()
        way = 1 if self.feet.x() < area.center().x() else -1
        x = clamp(self.feet.x() + way * random.uniform(230, 380), area.left() + 30, area.right() - 30)
        y = clamp(self.feet.y() - random.uniform(150, 260), area.top() + 30, area.bottom() - 30)
        self.bug.appear(QPointF(x, y), kind)
        self.say("Ooh, a snack!", 2.5)

    def mind_the_bug(self):
        if not self.bug.isVisible():
            return
        if self.state in ("stand", "walk", "hunt", "chase") and self.act != "munch":
            gap = self.bug.spot - self.above(62)
            if math.hypot(gap.x(), gap.y()) < (46 if self.state == "hunt" else 58) * self.scale:
                self.eat()
                return
        if self.state == "stand" and not self.hushed and self.act in (None, *FIDGETS) and self.bug.alone > 7:
            if self.settings.get("stay"):
                self.bug.home = self.above(62)  # it wanders to him instead
            else:
                self.interrupt()
                self.go("hunt")
                self.rig.kick(squash=3)

    def step_hunt(self, dt):
        if not self.bug.isVisible() or self.bug.held or self.clock - self.since > 8:
            self.bug.alone = 0.0
            self.fly_back()
            return
        self.steer(self.bug.spot + QPointF(0, 62 * self.scale), dt, 700)

    def eat(self):
        if not self.bug.isVisible():
            return
        kind = self.bug.kind
        self.bug.hide()
        self.attention()
        if kind == "bug":
            self.settings["bugs_eaten"] = self.settings.get("bugs_eaten", 0) + 1
            battery.save_settings(self.settings)
        self.feel_event("treat")
        self.say("Yum!", 4, {"bug": "Firefly snack", "berry": "Sweet berry",
                             "star": "Star biscuit"}.get(kind, "A tasty treat"))
        self.rig.kick(squash=-3)
        if self.state in ("hunt", "chase"):
            self.go("snack")
        else:
            self.go("stand")
        self.do("munch", 1.7)

    def care_action(self, action):
        if self.locked or self.frozen or self.working:
            return False, "Volt is unavailable while the desktop is locked or focus is active."
        if self.state not in ("stand", "walk"):
            return False, "Volt is resting or busy. Wake him or wait until he is ready."
        if self.game is not None:
            return False, "Finish or cancel the current game first."
        if action == "pet":
            self.attention()
            self.feel_event("pet")
            self.rig.kick(squash=-2)
            self.rig.burst("heart", 4, y=-88)
            self.say("Thanks, friend!", 3)
            return True, "Volt enjoyed a cuddle."
        if action not in ("bug", "berry", "star"):
            return False, "That treat is unavailable."
        if self.settings.get("quiet"):
            return False, "Turn off quiet mode to give Volt a treat."
        if self.bug.isVisible():
            return False, "A treat is already waiting for Volt."
        self.release_snack(action)
        return True, "Drag the treat to Volt, or let him catch it."

    def cancel_treat(self):
        if not self.bug.isVisible():
            if self.companion is not None:
                self.companion.announce("There is no waiting treat to remove.")
            return
        self.bug.hide()
        if self.state == "hunt":
            self.fly_back()
        if self.companion is not None:
            self.companion.announce("Treat removed; none was counted.")

    def start_game(self, kind, keyboard=False):
        if self.game is not None:
            return False, "Finish or cancel the current game first."
        if self.locked or self.frozen or self.working or self.settings.get("quiet"):
            return False, "Play is unavailable during focus, quiet mode or a detected lock."
        if not self.isVisible():
            return False, "Bring Volt back before starting a game."
        if self.state not in ("stand", "walk"):
            return False, "Volt is resting or busy. Wake him or wait until he is ready."
        if kind not in ("fetch", "bubbles"):
            return False, "That game is unavailable."
        if kind == "fetch" and self.settings.get("stay"):
            return False, "Turn off Stay here to play fetch."
        if self.bug.isVisible():
            return False, "Let Volt finish his treat before playing."
        area = self.area()
        self.game = {"kind": kind, "tokens": [], "area": area, "target": None}
        self.game_timer.start(30000)
        if kind == "fetch":
            token = PlayToken("fetch", area, self)
            self.game["tokens"].append(token)
            token.place(self.feet + QPointF(120 * self.scale, -80 * self.scale))
            token.dropped.connect(self.fetch_toy)
            token.show()
            self.say("Let's play fetch!", 4, "Drag the toy")
            if keyboard:
                self.fetch_toy(QPointF(token.geometry().center()))
                return True, ("Volt is fetching the toy. Cancel anytime." if keyboard else
                              "Drag the toy, then Volt will fetch it. Cancel anytime.")
        for offset in (-110, 0, 110):
            token = PlayToken("bubble", area, self)
            self.game["tokens"].append(token)
            token.place(self.feet + QPointF(offset * self.scale, -150 * self.scale))
            token.clicked.connect(lambda t=token: self.pop_bubble(t))
            token.show()
        self.say("Pop the bubbles!", 4)
        return True, "Pop all three bubbles, or use Pop next bubble."

    def fetch_toy(self, spot):
        if self.game is None or self.game["kind"] != "fetch" or self.game["target"] is not None:
            return
        self.game["target"] = self.on_screen(spot + QPointF(0, 62 * self.scale))
        self.interrupt()
        self.go("fetch")
        self.say("I'll get it!", 3)

    def step_fetch(self, dt):
        if self.game is None or self.game["kind"] != "fetch":
            self.fly_back()
            return
        target = self.game["target"]
        if target is not None and distance_to(self.feet, target) < 25 * self.scale:
            self.finish_game()
            self.fly_back()
            return
        if target is not None:
            self.steer(target, dt, 700)

    def pop_bubble(self, token=None):
        if self.game is None or self.game["kind"] != "bubbles" or not self.game["tokens"]:
            return
        token = token or self.game["tokens"][0]
        if token not in self.game["tokens"]:
            return
        self.game["tokens"].remove(token)
        token.close()
        token.deleteLater()
        self.rig.burst("spark", 5)
        if not self.game["tokens"]:
            self.finish_game()

    def finish_game(self):
        if self.game is None:
            return
        self.clear_game()
        now = time.time()
        self.mind.pass_time(now)
        self.mind.complete_play(now)
        self.recent_interaction = "Recently: you finished a game together."
        self.update_unlocks()
        self.save_mind()
        if self.companion is not None:
            self.companion.announce("Game complete! Volt enjoyed playing with you.")
            self.companion.refresh_system()
        self.say("That was fun!", 4)
        self.rig.burst("heart", 5, y=-88)

    def clear_game(self):
        self.game_timer.stop()
        game, self.game = self.game, None
        if game is not None:
            for token in game["tokens"]:
                token.close()
                token.deleteLater()
        if self.companion is not None:
            self.companion.set_game_state(None)

    def cancel_game(self):
        if self.game is None:
            return
        fetching = self.state == "fetch"
        self.clear_game()
        if fetching:
            self.fly_back()
        self.say("Maybe later!", 3)
        if self.companion is not None:
            self.companion.announce("Play stopped; no game was counted.")

    def step_snack(self, _dt):  # chewing in mid-air
        self.feet += QPointF(0, 0.5 * math.sin(self.clock * 7))
        if self.clock - self.since > 1.7:
            self.launch(crouch=False)
