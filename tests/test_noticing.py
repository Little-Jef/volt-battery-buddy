"""Things he notices: Wi-Fi, USB, music, heat and notifications."""
import tempfile
import unittest
from pathlib import Path

from PyQt6.QtCore import QPointF
from support import VoltCase  # first, as it finds Volt's code


class NoticingTest(VoltCase):
    def test_wifi_drop_and_return(self):
        self.run_for(3)
        self.volt.senses.online_changed.emit(False)
        seen = self.signs_during(8)
        self.assertTrue({"No signal", "search"} <= seen)
        self.volt.senses.online_changed.emit(True)
        self.assertIn("Online!", self.signs_during(5))
        self.assertFalse(self.volt.offline)

    def test_brief_wifi_blip_is_ignored(self):
        self.run_for(3)
        self.volt.senses.online_changed.emit(False)
        self.run_for(1)
        self.volt.senses.online_changed.emit(True)
        self.assertFalse({"No signal", "Online!"} & self.signs_during(8))

    def test_dances_to_music_with_breaks(self):
        self.volt.next_walk = 1e9
        self.run_for(8)
        self.volt.senses.play(True)
        self.assertTrue(self.volt.rig.headphones)
        self.assertIn("Ooh, music!", self.signs_during(3))
        dancing = []
        self.run_for(120, each=lambda _t: dancing.append(self.volt.act == "dance"))
        self.assertTrue(0.2 < sum(dancing) / len(dancing) < 0.75)
        self.assertEqual(self.volt.state, "stand")
        while self.volt.act != "dance":
            self.run_for(0.1)
        self.volt.senses.play(False)
        self.run_for(1)
        self.volt.senses.play(True)  # the next song
        self.assertEqual((self.volt.rig.headphones, self.volt.queue), (True, {}))
        self.volt.senses.play(False)
        self.run_for(4)
        self.assertFalse(self.volt.rig.headphones)
        self.assertNotIn("dance", self.signs_during(60))

    def test_does_not_dance_when_he_should_not(self):
        self.volt.senses.play(True)
        self.volt.settings["quiet"] = True
        self.assertNotIn("dance", self.signs_during(60))
        self.assertTrue(self.volt.rig.headphones)
        self.volt.settings["quiet"] = False
        self.battery.update(percent=15)
        self.run_for(6)
        self.assertNotIn("dance", self.signs_during(60))
        self.battery.update(percent=60)
        self.volt.dashboard.dance.setChecked(False)
        self.assertFalse(self.volt.rig.headphones)
        self.assertNotIn("dance", self.signs_during(60))

    def test_notices_a_mouse_or_keyboard(self):
        self.run_for(2)
        self.volt.senses.gadget_added.emit("Mouse + keys")
        seen = []
        self.run_for(6, each=lambda _t: seen.append((self.volt.act, self.volt.message)))
        self.assertTrue(any(act == "inspect" and message == ("New USB!", "Mouse + keys", "usb")
                            for act, message in seen))
        self.volt.senses.gadget_removed.emit("Mouse + keys")
        self.assertEqual(self.volt.message, ("Bye bye!", "Mouse + keys", "usb"))

    def test_tells_gadgets_from_drives(self):
        from volt_buddy.computer import senses
        def device(*parts, device_class="00", removable="removable"):
            folder = Path(tempfile.mkdtemp())
            (folder / "bDeviceClass").write_text(device_class)
            (folder / "removable").write_text(removable)
            for i, (kind, protocol) in enumerate(parts):
                part = folder / f"3-4:1.{i}"
                part.mkdir()
                (part / "bInterfaceClass").write_text(kind + "\n")
                (part / "bInterfaceProtocol").write_text(protocol + "\n")
            return senses.describe_gadget(folder)
        self.assertEqual(device(("03", "01"), ("03", "02")), "Mouse + keys")
        self.assertEqual(device(("03", "02")), "Mouse")
        self.assertEqual(device(("01", "00"), ("03", "00")), "Headset")
        self.assertEqual(device(("ff", "00")), "Some gadget")
        self.assertIsNone(device(("08", "50")))
        self.assertIsNone(device(("09", "00"), device_class="09"))
        self.assertIsNone(device(("0e", "00"), removable="fixed"))  # the built-in webcam
        self.assertIsNone(device())

    def test_flies_over_to_a_usb_stick(self):
        self.run_for(3)
        start = self.volt.feet.x()
        self.volt.senses.drive_added.emit("SanDisk Ultra")
        self.volt.senses.drive_named.emit("PHOTOS")
        seen = self.signs_during(9)
        self.assertTrue({"spot", "inspect", "PHOTOS"} <= seen)
        self.assertGreater(abs(self.volt.feet.x() - start), 100)
        self.assertFalse(self.volt.stick.isVisible())

    def test_removing_the_stick_mid_look(self):
        self.run_for(3)
        self.volt.senses.drive_added.emit("SanDisk")
        self.run_for(2)
        self.volt.senses.drive_removed.emit()
        self.assertIn("Bye bye!", self.signs_during(1))
        self.run_for(8)
        self.assertIn(self.volt.state, ("stand", "walk"))

    def test_heat(self):
        self.run_for(2)
        self.volt.senses.warmth = 96
        self.run_for(4)
        self.assertFalse(self.volt.hot)  # a short spike is normal
        self.assertIn("fan", self.signs_during(40))
        self.volt.senses.warmth = 50
        self.run_for(40)
        self.assertFalse(self.volt.hot)

    def test_notification_gets_a_look_but_only_a_twitch_when_asleep(self):
        self.run_for(3)
        self.volt.desktop.popup = (700, 60)
        self.assertIn("ping", self.signs_during(3))
        self.volt.next_walk = 1e9
        self.volt.desktop.idle = 999
        self.run_for(12)
        self.assertEqual(self.volt.state, "sleep")
        self.volt.desktop.popup = (700, 60)
        self.run_for(2)
        self.assertEqual(self.volt.state, "sleep")

    def test_most_important_event_goes_first(self):
        self.run_for(3)
        self.volt.react("ping", QPointF(1, 1))
        self.volt.react("usb", "Stick")
        self.volt.react("belly")
        self.run_for(0.1)
        self.assertEqual(self.volt.act, "spot")
        self.assertIn("belly", self.signs_during(16))

    def test_usb_wakes_him_from_hanging(self):
        self.hour = 2
        self.volt.next_walk = 1e9
        self.run_for(6)
        self.volt.desktop.idle = 70
        self.run_for(8)
        self.volt.senses.drive_added.emit("Stick")
        self.assertIn("inspect", self.signs_during(12))


if __name__ == "__main__":
    unittest.main()
