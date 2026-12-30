"""What he wears."""
import unittest
from datetime import date
from unittest import mock

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPainter

from support import VoltCase  # first, as it finds Volt's code
from volt_buddy.behavior import shared
from volt_buddy.character import outfits
from volt_buddy.character.mind import Mind
from volt_buddy.character.rig import MOODS, Rig
from volt_buddy.power import battery


class OutfitTest(VoltCase):
    def test_dresses_for_holidays(self):
        for day, outfit in ((date(2026, 12, 25), "santa"), (date(2026, 12, 27), None),
                            (date(2026, 12, 31), "party"), (date(2027, 1, 1), "party"),
                            (date(2026, 10, 31), "witch"), (date(2026, 6, 1), None)):
            self.date = day
            self.run_for(3)
            self.assertEqual(self.volt.rig.outfit, outfit, day)
        self.volt.panel.set_option("outfit", "hacker")
        self.date = date(2026, 12, 25)
        self.run_for(3)
        self.assertEqual(self.volt.rig.outfit, "hacker")  # your choice beats the calendar
        self.volt.panel.set_option("outfit", "none")
        self.assertIsNone(self.volt.rig.outfit)

    def test_hacker_types_on_his_sign(self):
        self.run_for(3)
        self.volt.show_menu()
        self.pick("Wardrobe")
        self.assertEqual(self.volt.companion.page_title.text(), "Wardrobe")
        self.volt.companion.wardrobe_buttons["hacker"].click()
        self.assertEqual(self.volt.settings["outfit"], "hacker")
        self.volt.panel.pop_close()
        self.run_for(4)
        self.assertIn("hack", self.volt.ideas())
        self.volt.hack = ("whoami", "volt")
        self.volt.do("hack", shared.FIDGETS["hack"])
        seen = []
        self.run_for(5, each=lambda _t: seen.append(self.volt.rig.page))
        self.assertIn(("who", "", 60, "code"), seen)
        self.assertIn(("whoami", "volt", 60, "code"), seen)
        self.run_for(2)
        self.assertFalse(self.volt.rig.hacking)
        self.assertNotEqual(self.volt.rig.page[3], "code")

    def test_outfit_milestones_and_previously_selected_outfit(self):
        self.run_for(3)
        self.assertFalse(self.volt.choose_outfit("aviator"))
        for _ in range(5):
            self.assertTrue(self.volt.care_action("pet")[0])
        self.assertTrue(self.volt.choose_outfit("aviator"))
        self.assertEqual(battery.load_settings()["outfit"], "aviator")
        self.assertIn("aviator", Mind(self.volt.mind.path).memory["unlocks"])
        self.volt.settings["outfit"] = "stargazer"
        self.volt.update_unlocks()
        self.assertTrue(self.volt.outfit_available("stargazer"))

    def test_every_outfit_draws_in_every_mood(self):
        for outfit in (None, *(name for name, _label in outfits.WARDROBE
                               if name not in ("auto", "none"))):
            self.volt.rig.wear(outfit)
            for scale in (0.7, 1, 1.3):
                self.volt.rig.resize(scale)
                for sign, headphones in ((False, False), (False, True), (True, False), (True, True)):
                    self.volt.rig.configure({"show_sign": sign})
                    self.volt.rig.listen(headphones)
                    for mood in MOODS:
                        self.volt.rig.mood(mood)
                        self.volt.rig.hacking = mood == "focused"
                        for spread, spin in ((0, 0), (0.8, 25)):
                            self.volt.rig.value.update(spread=spread, spin=spin)
                            painter = QPainter(self.canvas)
                            self.volt.rig.paint(painter)
                            painter.end()

    def test_companion_outfits_draw_details_on_the_body_in_both_rendering_paths(self):
        def render(outfit, moving):
            rig = Rig()
            rig.configure({"show_sign": False, "show_cable": False})
            rig.wear(outfit)
            rig.value["spread"] = 0.8 if moving else 0
            image = QImage(180, 190, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            painter.translate(90, 160)
            rig.paint(painter)
            painter.end()
            return image

        for moving in (False, True):
            plain = render(None, moving)
            for name in ("santa", "party", "witch", "explorer", "chef", "aviator", "stargazer",
                         "raincoat", "scarf", "gardener", "artist", "dreamer"):
                with self.subTest(outfit=name, moving=moving):
                    image = render(name, moving)
                    changed = sum(plain.pixel(x, y) != image.pixel(x, y)
                                  for x in range(60, 120) for y in range(110, 150))
                    self.assertGreater(changed, 50)

    def test_charging_surge_does_not_draw_the_bolt_over_a_costume(self):
        rig = Rig()
        rig.configure({"show_sign": False, "show_cable": False})
        rig.value["glow"] = 1
        rig.surge = 1
        image = QImage(180, 190, QImage.Format.Format_ARGB32_Premultiplied)
        painter = QPainter(image)
        try:
            for outfit, expected in (("raincoat", False), ("scarf", True)):
                rig.wear(outfit)
                with self.subTest(outfit=outfit), mock.patch.object(rig, "brighten_bolt") as brighten:
                    rig.paint_still(painter, rig.value, 0)
                    self.assertEqual(brighten.called, expected)
        finally:
            painter.end()


if __name__ == "__main__":
    unittest.main()
