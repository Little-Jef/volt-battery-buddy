"""His feelings and memory, cuddles, treats and games."""
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from PyQt6.QtCore import QPointF
from support import VoltCase  # first, as it finds Volt's code

from volt_buddy import buddy
from volt_buddy.behavior import noticing
from volt_buddy.character.mind import Mind
from volt_buddy.character.rig import FACE, MOODS
from volt_buddy.power import battery


class MoodTest(VoltCase):
    def test_stroking_is_petting_but_passing_by_is_not(self):
        self.run_for(2)
        for i in range(12):
            self.volt.feel(QPointF(80 + i * 12, 130))
            self.run_for(0.02)
        self.assertLess(self.volt.petted_until, self.volt.clock)
        for i in range(30):
            self.volt.feel(QPointF(145 + (20 if i % 2 else -20), 130))
            self.run_for(0.03)
        self.assertGreater(self.volt.petted_until, self.volt.clock)
        self.assertTrue(any(p["kind"] == "heart" for p in self.volt.rig.particles))

    def test_mood_follows_how_you_treat_him(self):
        self.run_for(3)
        self.assertEqual(self.volt.feeling, "content")
        for _ in range(4):
            self.volt.feel_event("pet")
        self.assertEqual(self.volt.feeling, "cheerful")
        self.assertEqual([self.volt.feel_event("throw") for _ in range(8)],
                         ["throw"] * 3 + ["rough"] * 5)
        self.assertEqual(self.volt.feeling, "grumpy")
        self.assertIn("huff", self.volt.ideas())
        while self.volt.feeling == "grumpy":
            self.volt.feel_event("pet")
        self.assertEqual(self.volt.message[0], "Okay, friends!")

    def test_grumpy_mood_persists_through_actions_and_open_panel(self):
        self.run_for(3)
        self.volt.mind.memory["joy"] = 0.1
        self.volt.act, self.volt.act_start, self.volt.act_time = "hop", self.volt.clock, 1
        self.volt.pose(0.016)
        self.assertEqual(tuple(self.volt.rig.target[key] for key in FACE), MOODS["grumpy"])
        self.volt.act = None
        self.volt.dashboard.opened = True
        self.volt.pose(0.016)
        self.assertEqual(tuple(self.volt.rig.target[key] for key in FACE), MOODS["grumpy"])

    def test_mood_stays_in_sync_through_care_decay_and_size_changes(self):
        self.run_for(3)
        self.volt.mind.memory.update(joy=0.35, fullness=30.001, playfulness=70.0)
        self.volt.open_dashboard()
        self.assertIn("content", self.volt.dashboard.mood_badge.text())
        self.volt.next_watch = self.volt.clock + 100
        self.volt.mind.advance_care(3.6)
        self.volt.pose(0.016)
        self.assertEqual(self.volt.feeling, "grumpy")
        self.assertIn("grumpy", self.volt.dashboard.mood_badge.text())
        for size in ("small", "large"):
            self.volt.dashboard.choices["size"].buttons[size].click()

            def check_mood(_time):
                self.assertEqual(self.volt.character_state()["mood"], "grumpy")
                self.assertEqual(tuple(self.volt.rig.target[key] for key in FACE), MOODS["grumpy"])

            self.run_for(2, each=check_mood)
            self.assertGreater(self.volt.rig.value["brow"], 10)
            self.assertLess(self.volt.rig.value["curve"], 0)
        self.volt.mind.memory.update(joy=0.9, fullness=70.0)
        self.volt.pose(0.016)
        self.assertEqual(self.volt.feeling, "cheerful")
        self.assertIn("cheerful", self.volt.dashboard.mood_badge.text())
        self.assertNotEqual(tuple(self.volt.rig.target[key] for key in FACE), MOODS["grumpy"])

    def test_grumpy_expression_survives_dizziness_and_chewing(self):
        self.run_for(3)
        self.volt.mind.memory["joy"] = 0.1
        self.volt.go("dizzy")
        self.volt.pose(0.016)
        self.assertFalse(self.volt.rig.dizzy)
        self.volt.go("stand")
        self.volt.do("munch", 2)
        self.volt.clock += 0.5
        self.volt.pose(0.016)
        self.assertEqual(tuple(self.volt.rig.target[key] for key in FACE), MOODS["grumpy"])

    def test_feelings_fade_but_friendship_lasts(self):
        folder = Path(tempfile.mkdtemp())
        m = Mind(folder / "mind.json")
        m.pass_time(1000)
        for i in range(12):
            m.feel("rough", 1000 + i)
        for i in range(60):
            m.feel("pet", 1100 + i)
        bond, joy = m.memory["bond"], m.memory["joy"]
        m.save()
        again = Mind(folder / "mind.json")
        self.assertEqual(again.memory, m.memory)
        again.pass_time(1000 + 24 * 3600)
        self.assertEqual(again.memory["bond"], bond)
        self.assertLess(again.memory["joy"], joy)
        self.assertEqual(again.friendship(), "Good friends")
        (folder / "mind.json").write_text('{"joy": "broken", "bond": 0.4}')
        damaged = Mind(folder / "mind.json").memory
        self.assertEqual((damaged["joy"], damaged["bond"]), (0.6, 0.4))
        (folder / "mind.json").write_text("not json")
        self.assertEqual(Mind(folder / "mind.json").memory["pets"], 0)

    def test_needs_migrate_persist_and_do_not_age_offline(self):
        folder = Path(tempfile.mkdtemp())
        path = folder / "mind.json"
        path.write_text('{"joy": 0.8, "bond": 0.5, "pets": 9}')
        mind = Mind(path)
        self.assertEqual((mind.memory["fullness"], mind.memory["playfulness"]), (70, 70))
        mind.advance_care(1800)
        self.assertEqual((mind.memory["fullness"], mind.memory["playfulness"]), (65, 65))
        mind.feel("treat", 100)
        mind.complete_play(100)
        mind.unlock("stargazer")
        mind.save()
        restored = Mind(path)
        restored.pass_time(100 + 100 * 86400)
        self.assertEqual((restored.memory["fullness"], restored.memory["playfulness"]), (85, 85))
        self.assertEqual((restored.memory["bond"], restored.memory["pets"]), (mind.memory["bond"], 9))
        self.assertEqual(restored.memory["unlocks"], ["stargazer"])
        restored.advance_care(1000000)
        self.assertEqual(restored.memory["fullness"], 0)
        for _ in range(10):
            restored.feel("treat", 100)
            restored.complete_play(100)
        self.assertEqual((restored.memory["fullness"], restored.memory["playfulness"]), (100, 100))

    def test_care_runtime_pauses_when_locked(self):
        self.volt.last_tick = 100
        with mock.patch.object(buddy.time, "monotonic", return_value=200):
            self.volt.tick()
        current = self.volt.mind.memory["fullness"]
        self.volt.set_locked(True)
        with mock.patch.object(buddy.time, "monotonic", return_value=1200):
            self.volt.tick()
        self.volt.set_locked(False)
        with mock.patch.object(buddy.time, "monotonic", return_value=1300):
            self.volt.tick()
        self.assertEqual(self.volt.mind.memory["fullness"], current)

    def test_treats_count_only_when_eaten_and_cannot_count_twice(self):
        self.run_for(3)
        self.assertTrue(self.volt.care_action("berry")[0])
        self.volt.dashboard.cancel_treat_requested.emit()
        self.assertEqual(self.volt.mind.memory["treats"], 0)
        self.assertFalse(self.volt.bug.isVisible())
        for kind in ("bug", "berry", "star"):
            self.volt.go("stand")
            self.volt.act = None
            before = self.volt.mind.memory["treats"]
            success, _message = self.volt.care_action(kind)
            self.assertTrue(success)
            self.assertEqual(self.volt.mind.memory["treats"], before)
            self.volt.eat()
            self.volt.eat()
            self.assertEqual(self.volt.mind.memory["treats"], before + 1)
        self.assertEqual(self.volt.settings["bugs_eaten"], 1)
        self.assertIn("raincoat", self.volt.mind.memory["unlocks"])

    def test_bubbles_reward_only_completed_games_and_keyboard_control_works(self):
        self.run_for(3)
        self.volt.mind.memory["playfulness"] = 40
        self.volt.dashboard_play("bubbles")
        self.assertTrue(self.volt.dashboard.pop_button.isEnabled())
        self.volt.dashboard.pop_button.click()
        self.volt.cancel_game()
        self.assertEqual(self.volt.mind.memory["plays"], 0)
        self.volt.dashboard_play("bubbles")
        for _ in range(4):
            self.volt.dashboard.pop_button.click()
        self.volt.finish_game()
        self.assertEqual(self.volt.mind.memory["plays"], 1)
        self.assertEqual(self.volt.mind.memory["playfulness"], 60)
        self.assertFalse(self.volt.dashboard.pop_button.isEnabled())
        self.assertIsNone(self.volt.game)

    def test_keyboard_fetch_finishes_and_tokens_stay_on_screen(self):
        self.run_for(3)
        success, _message = self.volt.start_game("fetch", keyboard=True)
        self.assertTrue(success)
        token = self.volt.game["tokens"][0]
        self.assertTrue(self.area.contains(token.geometry()))
        self.run_for(8)
        self.assertIsNone(self.volt.game)
        self.assertEqual(self.volt.mind.memory["plays"], 1)

    def test_game_cancels_when_locked_or_monitor_disappears(self):
        self.run_for(3)
        self.assertTrue(self.volt.start_game("bubbles")[0])
        self.volt.set_locked(True)
        self.assertIsNone(self.volt.game)
        self.volt.set_locked(False)
        self.assertTrue(self.volt.start_game("bubbles")[0])
        with mock.patch.object(noticing, "monitors", return_value=[]):
            self.volt.watch()
        self.assertIsNone(self.volt.game)
        self.assertEqual(self.volt.mind.memory["plays"], 0)

    def test_game_menu_fits_on_screen_and_can_cancel(self):
        self.run_for(3)
        self.assertTrue(self.volt.start_game("bubbles")[0])
        self.volt.show_menu()
        card = self.volt.menu.geometry().adjusted(18, 18, -18, -18)
        self.assertTrue(self.area.contains(card))
        self.pick("Cancel play")
        self.assertIsNone(self.volt.game)

    def test_game_cancels_on_fullscreen_focus_and_quiet(self):
        self.run_for(3)
        self.assertTrue(self.volt.start_game("bubbles")[0])
        self.window(fullscreen=True)
        self.volt.watch()
        self.assertIsNone(self.volt.game)
        self.volt.desktop.front = None
        self.volt.show()
        self.assertTrue(self.volt.start_game("bubbles")[0])
        self.volt.start_focus()
        self.assertIsNone(self.volt.game)
        self.volt.stop_focus()
        self.volt.go("stand")
        self.assertTrue(self.volt.start_game("bubbles")[0])
        self.volt.dashboard.quiet.setChecked(True)
        self.assertIsNone(self.volt.game)
        self.assertEqual(self.volt.mind.memory["plays"], 0)

    def test_memory_write_failure_is_reported_without_crashing(self):
        self.run_for(3)
        with mock.patch.object(self.volt.mind, "save", side_effect=OSError("disk full")):
            with self.assertLogs(level="ERROR"):
                self.volt.dashboard_care("pet")
        self.assertIn("disk full", self.volt.dashboard.status.text())

    def test_gets_sleepy_towards_bedtime(self):
        m = self.volt.mind
        self.assertEqual([m.mood(h, 23) for h in (9, 15, 22)], ["content", "content", "sleepy"])
        self.assertEqual(m.mood(20, 21), "sleepy")
        self.assertNotEqual(m.mood(20, None), "sleepy")

    def test_greets_once_a_day(self):
        self.run_for(8)
        self.assertEqual(self.volt.mind.memory["days"], 1)
        self.date, self.hour = date(2026, 6, 11), 9
        self.run_for(1)
        self.assertEqual(self.volt.message[0], "Good morning!")
        self.run_for(20)
        self.assertEqual(self.volt.mind.memory["days"], 2)
        self.date = date(2026, 12, 25)
        self.run_for(4)  # he puts his hat on first
        self.assertEqual(self.volt.message[0], "Merry Christmas!")
        self.assertIn("day 199", self.volt.character_state()["story"][0])

    def test_feeding_him_a_bug(self):
        self.run_for(3)
        self.volt.release_bug()
        self.run_for(1)
        self.volt.bug.held = True
        self.volt.bug.spot = self.volt.feet - QPointF(0, 62)
        self.assertTrue({"Yum!", "munch"} <= self.signs_during(3))
        self.assertFalse(self.volt.bug.isVisible())
        self.assertEqual(battery.load_settings()["bugs_eaten"], 1)

    def test_catches_a_bug_you_ignore(self):
        self.run_for(3)
        self.volt.release_bug()
        seen = self.run_for(20)
        self.assertTrue({"hunt", "snack"} <= set(seen))
        self.assertFalse(self.volt.bug.isVisible())
        self.assertEqual(self.volt.feet.y(), self.area.bottom() + 1)


if __name__ == "__main__":
    unittest.main()
