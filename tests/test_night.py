"""Getting the computer ready for the night, and bedtime."""
import unittest
from unittest import mock

from PyQt6.QtWidgets import QApplication
from support import VoltCase  # first, as it finds Volt's code

from volt_buddy.windows import night


class NightTest(VoltCase):
    def test_the_night_checklist_only_lists_heavy_programs_and_spares_terminals(self):
        card = self.bedside()
        self.assertEqual({name: tick.isChecked() for name, (tick, _) in card.ticks.items()},
                         {"Firefox": True, "Terminal": False})
        self.assertIn("10% processor, 0.8 GB", card.ticks["Firefox"][0].text())
        self.assertEqual(self.volt.desktop.asked, [])
        card.close()
        self.run_for(10)
        self.assertEqual(self.volt.desktop.asked, [])
        self.assertFalse(self.volt.desktop.dark)

    def test_the_night_checklist_is_in_the_center_of_the_screen(self):
        card = self.bedside()
        screen = QApplication.primaryScreen().geometry().center()
        off = card.geometry().center() - screen
        self.assertLessEqual(max(abs(off.x()), abs(off.y())), 1)

    def test_getting_ready_for_the_night(self):
        card = self.bedside()
        card.lower.setChecked(False)
        card.go.click()
        self.assertEqual(self.volt.desktop.asked, [1])
        self.run_for(3)
        self.assertFalse(self.volt.desktop.dark)
        self.run_for(5)
        self.assertTrue(self.volt.desktop.dark)
        self.assertEqual(self.volt.settings["night_close"], {"Firefox": True, "Terminal": False})

    def test_the_screen_stays_on_while_a_program_wants_to_save(self):
        self.volt.desktop.stubborn = {1}
        card = self.bedside()
        card.lower.setChecked(False)
        card.go.click()
        self.run_for(8)
        self.assertEqual(self.volt.note[0], "Firefox")
        self.run_for(20)
        self.assertFalse(self.volt.desktop.dark)
        self.volt.desktop.open = []  # you saved it
        self.run_for(7)
        self.assertTrue(self.volt.desktop.dark)

    def test_he_gives_up_on_a_program_that_never_closes(self):
        self.volt.desktop.stubborn = {1}
        card = self.bedside()
        card.lower.setChecked(False)
        card.go.click()
        self.run_for(140, fps=20)
        self.assertIsNone(self.volt.closing)
        self.assertFalse(self.volt.desktop.dark)
        self.assertEqual(self.volt.desktop.asked, [1])

    def test_nothing_closes_if_the_night_limit_fails(self):
        card = self.bedside()
        self.volt.dashboard.run_helper = lambda command: self.assertEqual(command, "70")
        card.go.click()
        self.volt.dashboard.helper_ended.emit(False)
        self.run_for(10)
        self.assertEqual(self.volt.desktop.asked, [])
        self.assertTrue(card.go.isEnabled())
        card.go.click()
        self.volt.dashboard.helper_ended.emit(True)
        self.assertEqual(self.volt.desktop.asked, [1])

    def test_the_night_can_end_in_sleep(self):
        card = self.bedside()
        card.lower.setChecked(False)
        card.pick("sleep")
        with mock.patch.object(night, "sleep_now") as sleep:
            card.go.click()
            self.run_for(8)
        sleep.assert_called_once()
        self.assertFalse(self.volt.desktop.dark)

    def test_sandboxed_programs_start_unticked(self):
        nothing = (0, 0), {}
        self.assertEqual(night.heavy_programs([(5, 2, "Spotify")], nothing, nothing),
                         [("Spotify", {5}, "couldn't measure", True)])

    def test_bedtime_choices(self):
        for bedtime, hour, late in ((23, 22, False), (23, 23, True), (23, 5, True), (23, 6, False),
                                    (0, 23, False), (0, 0, True), (21, 21, True), (None, 2, False)):
            self.volt.settings["bedtime"], self.hour = bedtime, hour
            self.volt.check_time()
            self.assertEqual(self.volt.night, late, (bedtime, hour))


if __name__ == "__main__":
    unittest.main()
