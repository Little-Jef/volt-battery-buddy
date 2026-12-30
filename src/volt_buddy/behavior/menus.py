"""His menu, the switches on it, and opening the dashboard."""
import random
import sqlite3

from PyQt6.QtCore import QPointF, QTimer
from PyQt6.QtWidgets import QMessageBox

from volt_buddy.behavior.shared import FOCUS
from volt_buddy.character.tricks import TRICK_BY_NAME
from volt_buddy.power import battery
from volt_buddy.windows.menu import Item, Menu

SCREEN_TIME = {"screen_on": 3.0, "screen_off": 1.6}  # seconds to light up a little screen, or put it out


class Menus:
    def open_companion(self):
        if self.companion is None:
            self.show_companion_error()
            return
        self.panel.pop_open()
        try:
            self.companion.refresh()
        except sqlite3.Error as error:
            self.companion.status.setText(f"Could not read Volt's companion data: {error}")

    def open_care(self):
        self.open_companion()
        if self.companion is not None:
            self.companion.navigation.setCurrentRow(5)

    def open_trick_showcase(self):
        self.open_care()
        if self.companion is not None:
            scroll = self.companion.tabs.widget(5)
            QTimer.singleShot(0, lambda: scroll.verticalScrollBar().setValue(
                self.companion.trick_showcase.y()))

    def open_wardrobe(self):
        self.open_companion()
        if self.companion is not None:
            self.companion.navigation.setCurrentRow(6)

    def show_companion_error(self):
        QMessageBox.warning(self, "Volt companion data unavailable", self.companion_error)

    def show_menu(self):
        """Stop, take a bow, and open the menu beside him."""
        if self.menu or self.held_by is not None:
            return
        if self.game is not None and self.game["kind"] == "fetch":
            self.cancel_game()
        self.attention()
        self.click_due = None
        resting = self.state in ("sleep", "hang")
        hidden = self.state == "tucked"
        if resting:
            things = [Item("Wake up", "wake", self.wake)]
        elif hidden:
            things = [Item("Bring him back", "return", self.come_out)]
        else:
            trick_choices = [Item("Surprise me", "trick", self.menu_trick)]
            for trick in (TRICK_BY_NAME[name] for name in ("flip", "whirl", "skywriting", "juggle")):
                trick_choices.append(Item(
                    trick.title, "trick", lambda name=trick.name: self.menu_trick(name),
                    enabled=not self.trick_unavailable(trick.name)))
            trick_choices.append(Item("All tricks...", "trick", self.open_trick_showcase))
            things = [Item("Do a trick", "trick", self.menu_trick,
                           children=trick_choices),
                      Item("Release a bug", "bug", self.release_bug),
                      Item("Chase my mouse", "chase", lambda: self.when_landed(self.start_chase),
                           enabled=not self.settings.get("stay")),
                      Item("Take a nap", "nap", lambda: self.when_landed(self.nap))]
        switches = [Item("Quiet mode", "quiet", self.panel.quiet.setChecked,
                         bool(self.settings.get("quiet"))),
                    Item("Stay here", "stay", self.panel.stay.setChecked,
                         bool(self.settings.get("stay"))),
                    Item("Keep screen on", "screen", self.panel.keep_awake.setChecked,
                         bool(self.settings.get("keep_awake")))]
        if not hidden and not resting:
            things.append(Item("Wardrobe", "outfit", self.open_wardrobe))
        focus_shortcuts = [
            Item("15 minutes", "focus", lambda: self.start_focus(15)),
            Item("25 minutes", "focus", lambda: self.start_focus(25)),
            Item("45 minutes", "focus", lambda: self.start_focus(45)),
            Item("60 minutes", "focus", lambda: self.start_focus(60)),
        ]
        rest = [Item("Stop the timer", "focus", self.stop_focus) if self.focus else
                Item(f"Focus for {FOCUS} minutes", "focus", self.start_focus,
                     children=focus_shortcuts),
                Item("Get ready for the night", "nap", self.prepare_night,
                     enabled=not (self.card or self.closing or self.good_night)),
                Item("Care & play", "bug", self.open_care)]
        if self.game is not None:
            rest.append(Item("Cancel play", "quit", self.cancel_game))
        if not hidden:
            rest.append(Item("Minimize to corner", "minimize", self.minimize))
        rest.append(Item("Quit Volt", "quit", self.leave))
        tail, hours = battery.time_left(self.info, self.settings.get("limit"))
        state = ("charging" if self.info["status"] == "Charging" else
                 "plugged in" if self.info["plugged"] else "on battery")
        note = f"{self.info['percent']}%, {state}"
        if hours is not None:
            note += f", {battery.format_hours(hours)} {tail}"
        self.menu = Menu("Volt", note, [things, switches, rest])
        self.menu.closed.connect(self.menu_closed)
        if resting or hidden:
            self.rig.kick(ear_l=-260, ear_r=260)
        else:
            self.stop_here()
        reach = 122 if self.state == "wait" and self.hovering else 78  # leave room for his wings
        self.menu.open_beside(self.above(85 if hidden else 75), reach * self.scale, self.area())
        self.menu_side = self.menu.right_side
        self.timer.setInterval(16)

    def keep_screen_on(self, on):
        """Keep the screen from turning off or locking by itself, and show it."""
        if not self.awake.keep(on):
            if self.menu is not None:
                self.menu.fold()  # its switch shows the wrong thing now
            self.panel.keep_awake.setChecked(False)
            QTimer.singleShot(0, lambda: QMessageBox.warning(
                self, "Volt", "This desktop didn't let Volt keep the screen on."))
            return
        self.say("Screen stays on" if on else "Screen can rest", 4)
        if self.state in ("stand", "wait"):
            act = "screen_on" if on else "screen_off"
            self.do(act, SCREEN_TIME[act])

    def screen_progress(self):
        """How far along the little screen's animation is, or None when it isn't playing."""
        if self.act not in SCREEN_TIME or self.state not in ("stand", "wait"):
            return None
        t = (self.clock - self.act_start) / self.act_time
        return t if t < 1 else None

    def stop_here(self):
        """Hold still until the menu closes, hovering if he was in the air."""
        if self.state == "trick" and (self.trick in ("whirl", "toss", "juggle", "wingdance", "vanish")
                                      or self.settings.get("stay")):
            self.feet = QPointF(self.trick_from)  # his feet never really left this spot
            self.state = "stand"
        self.relaunch = self.state not in ("stand", "walk")
        self.hovering = self.relaunch and self.state not in ("crouch", "dizzy")
        if self.state == "trick" or self.hovering:
            self.unwind()
        self.interrupt()
        self.petted_until = 0.0
        self.go("wait")
        self.rig.kick(squash=-4, swing=random.choice((-90, 90)))

    def step_wait(self, dt):
        if self.menu is None:
            self.menu_closed()
        elif not self.relaunch and not self.ride(dt):
            self.menu.fold()  # his window went away

    def menu_closed(self):
        self.menu = None
        if self.state != "wait":
            return
        if self.settings.get("stay"):
            self.settle()
        elif self.relaunch:
            self.launch(crouch=False)
        else:
            self.go("stand")
            self.next_walk = max(self.next_walk, self.clock + 4)

    def toggle_panel(self):
        if self.panel.opened:
            self.panel.pop_close()
            return
        self.panel.refresh(self.info)
        self.panel.refresh_chart()
        self.panel.pop_open()
        if self.state == "stand":
            self.do("present", 2.4)
