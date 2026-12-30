"""The focus timer."""
import math
import sqlite3
import time
import uuid

from volt_buddy.behavior.shared import FIDGETS, FOCUS
from volt_buddy.character.rig import clamp


class Focusing:
    @property
    def working(self):
        return self.focus is not None and self.focus[0] == "work"

    @property
    def hushed(self):
        """No wandering, chasing or dancing."""
        return self.working or bool(self.settings.get("quiet"))

    def start_focus(self, minutes=FOCUS):
        """Keep time, sitting quietly in the corner."""
        self.cancel_game()
        if self.bug.isVisible():
            self.cancel_treat()
        now = self.seconds()
        self.focus = ("work", now, now + minutes * 60)
        self.focus_id = uuid.uuid4().hex
        self.update_sign_visibility()
        if self.companion is not None:
            self.companion.focus_status.setText(f"Focus timer: {minutes} minutes started")
            self.focus_displayed = None
            self.update_focus_countdown()
        self.queue.pop("music", None)
        self.say("Let's focus!", 3)
        if self.state != "tucked" and not self.settings.get("stay"):
            self.bug.hide()
            self.perch = self.floor()
            self.launch(crouch=False, x=self.corner().x())
        elif self.state in ("sleep", "hang"):
            self.wake()

    def stop_focus(self):
        self.focus = None
        self.focus_id = None
        self.update_sign_visibility()
        if self.companion is not None:
            self.companion.focus_status.setText("Focus timer: stopped")
        self.say("Timer stopped", 3)

    def focus_page(self):
        kind, _start, end = self.focus
        minutes, seconds = divmod(max(0, math.ceil(end - self.seconds())), 60)
        return (f"{minutes:02d}:{seconds:02d}", "Focus" if kind == "work" else "Break", "")

    def focus_done(self):
        """How far along the timer is, in percent."""
        _kind, start, end = self.focus
        return round(clamp((self.seconds() - start) / (end - start), 0, 1) * 100)

    def mind_the_timer(self):
        if not self.focus:
            return
        kind, start, end = self.focus
        now = self.seconds()
        if kind == "work" and now >= end:
            if self.companion is not None:
                self.companion.focus_status.setText("Focus timer: work interval complete")
            if self.focus_id:
                if self.companion_store is not None:
                    try:
                        self.companion_store.record_focus(self.focus_id, time.time() - (now - end))
                        self.companion.refresh()
                    except sqlite3.Error as error:
                        self.companion.report_error(f"Could not save focus session: {error}")
                self.focus_id = None
            rest = clamp((end - start) / 5, 60, 900)  # 5 minutes after 25
            if now < end + rest:
                self.focus = ("break", end, end + rest)
                if self.companion is not None:
                    self.companion.focus_status.setText("Focus complete; break in progress")
                self.nags, self.next_nag = 0, now + 90
                self.notes.appendleft(["Time for a break!"])
            else:  # the computer was locked, so you've already had one
                self.focus = None
                self.notes.appendleft(["Focus time done!"])
            self.celebrate()
        elif kind == "break" and now >= end:
            self.focus = None
            if self.companion is not None:
                self.companion.focus_status.setText("Focus timer: complete")
            self.notes.appendleft(["Break's over. Ready?"])
        elif (kind == "break" and now >= self.next_nag and self.nags < 3 and self.away < 20
                and self.state == "stand" and not self.hushed):
            self.nags, self.next_nag = self.nags + 1, now + 75
            self.say(("Go stretch!", "Look outside!", "Still here?!")[self.nags - 1], 5)
            self.interrupt()
            self.do("huff", FIDGETS["huff"])
        if self.focus is None:
            self.update_sign_visibility()
        if self.companion is not None:
            if self.focus is not None:
                self.update_focus_countdown()
            else:
                self.focus_displayed = None
                self.companion.set_focus_countdown(0)

    def update_focus_countdown(self):
        if self.companion is None or self.focus is None:
            return
        kind, _start, end = self.focus
        remaining = max(0, math.ceil(end - self.seconds()))
        displayed = (kind, remaining)
        if displayed != self.focus_displayed:
            self.focus_displayed = displayed
            self.companion.set_focus_countdown(remaining)

    def celebrate(self):
        self.last_push = self.clock
        self.rig.burst("spark", 40, y=-100)
        if self.state in ("sleep", "hang"):
            self.wake()
        if self.state in ("stand", "walk", "crouch", "fly") and not self.to_ceiling:
            self.when_landed(lambda: self.do_trick("flip"))
