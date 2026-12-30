"""Getting the computer ready for the night."""
import time

from PyQt6.QtCore import Qt

from volt_buddy.power import battery_limit
from volt_buddy.windows import night

NIGHT_ASK, NIGHT_WAIT, NIGHT_PAUSE = 6, 120, 5  # seconds: see mind_the_night


class Bedtime:
    def prepare_night(self):
        """Show the checklist. Nothing is closed until you press its button."""
        if self.card or self.closing or self.good_night:
            return
        if self.dashboard.opened:
            self.dashboard.hide()
        can_lower = "70" in battery_limit.options() and self.settings.get("limit") != "70"
        self.card = night.NightCard(self.settings, self.desktop, can_lower)
        self.card.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.card.destroyed.connect(self.card_gone)
        self.card.chosen.connect(self.start_night)
        self.card.open_near(self.above(75))

    def card_gone(self):
        self.card = None

    def start_night(self, windows, lower, ending):
        """The limit goes first, as it needs you there to type a password."""
        if not lower:
            self.close_programs(windows, ending)
        elif self.dashboard.job:
            self.card.wait("Volt is still checking the limit. Try again in a moment.", False)
        else:
            self.plan = windows, ending
            self.card.wait("Waiting for your password...", True)
            self.dashboard.run_helper("70")

    def limit_lowered(self, worked):
        plan, self.plan = self.plan, None
        if plan is None:
            return
        if worked:
            self.close_programs(*plan)
        elif self.card:
            self.card.wait("The limit wasn't changed, so nothing was closed. Try again, "
                           "or untick the battery line.", False)

    def close_programs(self, windows, ending):
        if self.card:
            self.card.close()
        for window in windows:
            self.desktop.close(window)
        self.closing = dict(windows), self.clock, ending, False
        self.say("Tidying up", 4)

    def mind_the_night(self):
        """Wait for programs to close. If one stays open, leave the screen on so you can save."""
        if self.good_night and self.clock >= self.good_night[0]:
            ending, self.good_night = self.good_night[1], None
            if ending == "sleep":
                night.sleep_now()
            elif not self.desktop.turn_screen_off():
                self.notes.append(["I can't turn off", "the screen here"])
        if not self.closing:
            return
        windows, since, ending, asked = self.closing
        still = self.desktop.open_windows() & windows.keys()
        if not still:
            self.closing = None
            self.good_night = self.clock + NIGHT_PAUSE, ending
            self.say("Good night!", NIGHT_PAUSE)
            self.when_landed(self.nap)
        elif not asked and self.clock > since + NIGHT_ASK:
            self.closing = windows, since, ending, True
            self.notes.append([windows[min(still)], "is still open.", "Unsaved work?"])
        elif self.clock > since + NIGHT_WAIT:
            self.closing = None
            self.notes.append(["Some programs", "are still open, so", "I left it all on"])

    @staticmethod
    def seconds():
        """Real time. His own clock stops while the screen is off."""
        return time.monotonic()
