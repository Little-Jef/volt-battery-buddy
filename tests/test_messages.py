"""What he says, and what the volt command tells him to do."""
import os
import unittest
from unittest import mock

from support import VoltCase  # first, as it finds Volt's code

from volt_buddy import buddy
from volt_buddy.behavior import messages, shared
from volt_buddy.power import battery


class MessageTest(VoltCase):
    def test_he_explains_wayland_once_after_saying_hello(self):
        with mock.patch.dict(os.environ, WAYLAND_DISPLAY="wayland-0"):
            self.run_for(5)
            self.assertFalse(self.volt.note)
            self.run_for(4)
            self.assertEqual(self.volt.note, messages.WAYLAND_NOTE)
            self.run_for(20)
            self.assertFalse(self.volt.note)
            again = buddy.Buddy()  # the next time he starts
            again.timer.stop()
            for _ in range(600):
                again.step(1 / 60)
            self.assertFalse(again.note or again.notes)

    def test_he_doesnt_mention_wayland_on_x11(self):
        self.run_for(12)
        self.assertFalse(self.volt.note or self.volt.notes)
        self.assertNotIn("told_wayland", self.volt.settings)

    def test_shows_a_message_then_goes_back_to_the_battery(self):
        self.run_for(8)
        self.assertEqual(self.volt.told("say", "  Build\n\x1b done! "), (True, ""))
        self.run_for(1)
        self.assertEqual(self.volt.rig.page[:2], ("Build done!", ""))
        self.run_for(9)
        self.assertEqual(self.volt.sign_text()[0], "60%")
        self.assertFalse(self.volt.told("say", " \n ")[0])

    def test_brings_his_sign_out_for_messages_and_warnings_when_it_is_off(self):
        self.volt.dashboard.show_sign.setChecked(False)
        self.run_for(8)
        self.assertFalse(self.volt.rig.show_sign)
        self.volt.told("say", "Build finished")
        self.run_for(1)
        self.assertEqual((self.volt.rig.show_sign, self.volt.rig.page[0]), (True, "Build finished"))
        self.run_for(10)
        self.assertFalse(self.volt.rig.show_sign)
        self.volt.say("Yum, power!")  # only chatting
        self.run_for(1)
        self.assertFalse(self.volt.rig.show_sign)
        self.battery["percent"] = 15
        self.volt.sense()
        self.run_for(1)
        self.assertEqual((self.volt.rig.show_sign, self.volt.rig.page[0]), (True, "Feed me!"))
        self.run_for(12)
        self.assertFalse(self.volt.rig.show_sign)

    def test_messages_wait_their_turn_and_long_ones_come_in_parts(self):
        self.run_for(1)
        words = " ".join(f"word{i}" for i in range(24))
        self.volt.told("say", words)
        self.volt.told("say", "second")
        seen = []

        def look(_t):
            text, _small, icon = self.volt.sign_text()
            if icon == "note" and text not in seen:
                seen.append(text)
        self.run_for(30, each=look)
        self.assertEqual(" ".join(seen), words + " second")
        self.volt.told("say", "x" * 5000)
        self.assertLessEqual(sum(map(len, self.volt.notes[0])), 240)

    def test_holds_a_message_until_you_are_back(self):
        self.volt.next_walk = 1e9
        for hour in (14, 2):  # napping, then hanging upside down
            self.hour = hour
            self.volt.desktop.idle = 999
            self.run_for(8)
            self.volt.told("say", "Done!")
            self.run_for(60)
            self.assertEqual(self.volt.sign_text()[0], "Done!")
            self.volt.desktop.idle = 0
            self.run_for(5)
            self.assertEqual(self.volt.sign_text()[0], "Done!")
            self.run_for(6)
            self.assertNotEqual(self.volt.sign_text()[0], "Done!")

    def test_holds_a_message_until_fullscreen_ends(self):
        self.window(fullscreen=True)
        self.run_for(1)
        self.volt.told("say", "Done!")
        self.run_for(30)
        self.window()
        self.run_for(2)
        self.assertEqual(self.volt.sign_text()[0], "Done!")

    def test_hides_shows_a_message_from_the_corner_and_comes_out(self):
        self.run_for(1)
        self.assertTrue(self.volt.told("hide")[0])
        self.run_for(5)
        self.assertEqual(self.volt.state, "tucked")
        self.assertIn("volt show", self.volt.told("trick")[1])
        self.volt.told("say", "Psst")
        self.run_for(3)
        self.assertLess(self.volt.rig.value["away"], 0.2)
        self.assertEqual(self.volt.state, "tucked")
        self.run_for(9)
        self.assertGreater(self.volt.rig.value["away"], 0.8)
        self.volt.told("show")
        self.run_for(4)
        self.assertEqual(self.volt.state, "stand")

    def test_does_the_trick_he_is_told(self):
        for trick in shared.TRICKS:
            self.run_for(8)
            self.volt.next_walk = 1e9
            if self.volt.trick_unavailable(trick):
                self.assertFalse(self.volt.told("trick", trick)[0])
                continue
            self.assertTrue(self.volt.told("trick", trick)[0])
            self.assertEqual((self.volt.state, self.volt.trick), ("trick", trick))
        self.assertIn("whirl", self.volt.told("trick", "backflip")[1])

    def test_changes_outfit_when_told(self):
        self.run_for(8)
        self.assertTrue(self.volt.told("outfit", "santa")[0])
        self.assertEqual((self.volt.rig.outfit, self.volt.settings["outfit"]), ("santa", "santa"))
        self.assertIn("hacker", self.volt.told("outfit")[1])
        self.assertFalse(self.volt.told("outfit", "tuxedo")[0])
        self.assertFalse(self.volt.told("sing")[0])
        self.assertEqual(self.volt.told("status"), (True, "Volt: here, feeling content"))
        for outfit in ("gardener", "artist", "dreamer"):
            self.assertTrue(self.volt.told("outfit", outfit)[0])
            self.assertEqual(battery.load_settings()["outfit"], outfit)


if __name__ == "__main__":
    unittest.main()
