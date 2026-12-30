"""Checks that every kind of firmware reply is understood. Never touches the firmware."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from volt_buddy.power import battery_limit as limit  # noqa: E402

READ = "[0x0, 0x8001, 0x1, 0x3, 0x2, {0x00, 0x00, 0x00, 0x00}]"
WRITE = ("[0x0, {0x84, 0x01, 0x00, 0x00}, {0x01, 0x00, 0x00, 0x00}, {0x00, 0x00, 0x00, 0x00}, "
         "{0x00, 0x00, 0x00, 0x00}, {0x00, 0x00, 0x00, 0x00}]")


class ReplyTest(unittest.TestCase):
    def ask(self, reply, action=limit.READ, value=0):
        class Call:
            def write_text(self, text):
                self.sent = text

            def read_text(self):
                return reply + "\0"
        old, limit.CALL = limit.CALL, Call()
        self.addCleanup(setattr, limit, "CALL", old)
        return limit.firmware(action, value)

    def test_read_and_write_replies(self):
        self.assertEqual(self.ask(READ), 1)
        self.assertEqual(self.ask(WRITE, limit.WRITE, 1), 1)
        self.assertEqual(limit.CALL.sent, r"\_SB.VALZ.GHCI b00f40000 b84010000 b01000000 "
                         "b00000000 b00000000 b00000000")

    def test_refusals_and_nonsense_stop(self):
        for reply, words in ((WRITE.replace("[0x0", "[0x8400"), "write protected"),
                             (READ.replace("[0x0", "[0x8000"), "not supported"),
                             ("Error: AE_NOT_FOUND", "Unexpected"), ("[0x0]", "Unexpected")):
            with self.assertRaises(SystemExit) as stop:
                self.ask(reply)
            self.assertIn(words, str(stop.exception))

    def command(self, word, saved=None, mode=0):
        """Run the whole script against a pretend firmware. Returns (mode, saved, output)."""
        class Firmware:
            now = mode

            def exists(self):
                return True

            def write_text(self, text):
                self.sent = text.split()
                if self.sent[1] == "b00f40000":
                    self.now = int(self.sent[3][1:3], 16)

            def read_text(self):
                return READ.replace("0x1, 0x3", f"{hex(self.now)}, 0x3")
        folder = Path(tempfile.mkdtemp())
        (folder / "capacity").write_text("87")
        (folder / "status").write_text("Charging")
        choice, firmware, out = folder / "choice", Firmware(), io.StringIO()
        if saved is not None:
            choice.write_text(saved)
        real = Path.read_text
        with mock.patch.multiple(limit, CALL=firmware, SAVED=choice, batteries=lambda: [folder]), \
                mock.patch.object(sys, "argv", ["battery_limit.py", word]), \
                mock.patch("os.geteuid", return_value=0), \
                mock.patch.object(Path, "read_text", lambda p, *a, **k: limit.SUPPORTED_MODEL
                                  if p.name == "product_name" else real(p, *a, **k)), \
                contextlib.redirect_stdout(out):
            limit.main()
        return firmware.now, choice.read_text() if choice.exists() else None, out.getvalue()

    def test_restore_sets_the_saved_limit(self):
        mode, saved, out = self.command("restore", "80\n", mode=0)
        self.assertEqual((mode, saved), (1, "80\n"))
        self.assertIn("Before:       100%", out)
        self.assertIn("Charge limit: 80%", out)
        for bad in (None, "", "90", "80; reboot"):
            with self.assertRaises(SystemExit):
                self.command("restore", bad)

    def test_choices_are_remembered_only_with_the_service(self):
        self.assertEqual(self.command("70", "80\n")[:2], (3, "70\n"))
        self.assertEqual(self.command("70")[:2], (3, None))
        self.assertEqual(self.command("status", "80\n", mode=2)[:2], (2, "80\n"))



class DiagnoseTest(unittest.TestCase):
    def test_diagnose_is_read_only_and_reports_available_battery_data(self):
        power = Path(tempfile.mkdtemp())
        bat = power / "BAT0"
        bat.mkdir()
        (bat / "type").write_text("Battery")
        (bat / "scope").write_text("System")
        (bat / "capacity").write_text("72")
        (bat / "status").write_text("Charging")
        (bat / "charge_control_end_threshold").write_text("80")
        dmi = Path(tempfile.mkdtemp())
        for name, text in (("sys_vendor", "LENOVO"), ("product_name", "21CBCTO1WW"),
                           ("product_version", "ThinkPad X1"), ("product_family", "ThinkPad X1"),
                           ("product_serial", "SECRET")):
            (dmi / name).write_text(text)

        out = io.StringIO()
        with mock.patch.object(limit, "POWER", power), \
                mock.patch.object(limit, "DMI", dmi), \
                contextlib.redirect_stdout(out):
            limit.diagnose()

        report = out.getvalue()
        self.assertIn("Volt hardware diagnostics", report)
        self.assertIn("Battery: BAT0", report)
        self.assertIn("charge_control_end_threshold: 80", report)
        self.assertIn("Options: 100, 80, 70", report)
        self.assertIn("Laptop: LENOVO / 21CBCTO1WW / ThinkPad X1\n", report)
        self.assertNotIn("SECRET", report)


class LenovoTest(unittest.TestCase):
    def setUp(self):
        self.power = Path(tempfile.mkdtemp())
        self.saved = self.power / "choice"
        bat = self.power / "BAT0"
        bat.mkdir()
        (bat / "type").write_text("Battery")
        (bat / "charge_types").write_text("Fast Standard [Long_Life]")
        for patch in (mock.patch.object(limit, "POWER", self.power),
                      mock.patch.object(limit, "SAVED", self.saved),
                      mock.patch.object(limit, "SUPPORTED_MODEL", "some other laptop")):
            patch.start()
            self.addCleanup(patch.stop)

    def run_command(self, word, uid=0):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["battery_limit.py", word]), \
                mock.patch("os.geteuid", return_value=uid), contextlib.redirect_stdout(out):
            limit.main()
        return out.getvalue()

    def test_long_life_mode_is_not_reported_as_a_percentage(self):
        bat = self.power / "BAT0"
        self.assertEqual((limit.method(), limit.options()),
                         ("lenovo", ("standard", "long_life")))
        out = self.run_command("long_life")
        self.assertIn("Charge mode: long_life", out)
        self.assertNotIn("80%", out)
        self.assertEqual((bat / "charge_types").read_text(), "Long_Life")
        (bat / "charge_types").write_text("Fast Standard [Long_Life]")
        self.assertIn("Charge mode: standard", self.run_command("standard"))
        self.assertIn("Standard", (bat / "charge_types").read_text())

    def test_status_is_readable_without_admin_rights(self):
        self.assertIn("Charge mode: long_life", self.run_command("status", uid=1000))

    def test_only_offers_modes_the_battery_supports(self):
        bat = self.power / "BAT0"
        (bat / "charge_types").write_text("[Standard]")
        self.assertEqual(limit.options(), ("standard",))
        with self.assertRaises(SystemExit):
            self.run_command("long_life")

    def test_reports_unknown_active_mode_without_claiming_a_limit(self):
        bat = self.power / "BAT0"
        (bat / "charge_types").write_text("[Fast] Standard Long_Life")
        out = self.run_command("status")
        self.assertIn("Charge mode: fast", out)
        self.assertNotIn("100%", out)


class StandardTest(unittest.TestCase):
    """Laptops with Linux's own charge limit files, made up in a temporary folder."""

    def setUp(self):
        self.power = Path(tempfile.mkdtemp())
        self.saved = self.power / "choice"
        for patch in (mock.patch.object(limit, "POWER", self.power),
                      mock.patch.object(limit, "SAVED", self.saved),
                      mock.patch.object(limit, "SUPPORTED_MODEL", "some other laptop")):
            patch.start()
            self.addCleanup(patch.stop)

    def supply(self, name, **files):
        (self.power / name).mkdir()
        for file, text in files.items():
            (self.power / name / file).write_text(str(text) + "\n")
        return self.power / name

    def run_command(self, word, uid=0):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["battery_limit.py", word]), \
                mock.patch("os.geteuid", return_value=uid), contextlib.redirect_stdout(out):
            limit.main()
        return out.getvalue()

    def thinkpad(self):
        return self.supply("BAT0", type="Battery", capacity=61, status="Charging",
                           charge_control_start_threshold=90, charge_control_end_threshold=100)

    def test_sets_and_restores(self):
        bat = self.thinkpad()
        self.assertEqual((limit.method(), limit.options()), ("standard", ("100", "80", "70")))
        self.assertIn("Charge limit: 80%", self.run_command("80"))
        self.assertEqual((bat / limit.START).read_text(), "75")  # start must stay below the end
        self.assertIn("Charge limit: 100% (no limit)", self.run_command("100"))
        self.saved.write_text("70\n")
        self.assertIn("Before:       100%", self.run_command("restore"))
        self.assertEqual((bat / limit.END).read_text(), "70")

    def test_reading_needs_no_password_but_changing_does(self):
        self.thinkpad()
        self.assertIn("100%", self.run_command("status", uid=1000))
        with self.assertRaises(SystemExit):
            self.run_command("80", uid=1000)
        with self.assertRaises(SystemExit):
            self.run_command("auto")

    def test_says_so_when_the_laptop_picks_another_number(self):
        self.thinkpad()
        with mock.patch.object(limit, "standard_limit", return_value=60):
            with self.assertRaises(SystemExit) as stop:
                self.run_command("80")
        self.assertIn("chose 60%", str(stop.exception))

    def test_ignores_mouse_batteries_and_laptops_without_a_limit(self):
        self.supply("hidpp_battery_0", type="Battery", scope="Device", capacity=50)
        self.assertEqual((limit.batteries(), limit.method()), ([], None))
        self.supply("BAT0", type="Battery", capacity=50)
        self.assertEqual([b.name for b in limit.batteries()], ["BAT0"])
        self.assertEqual(limit.options(), ())
        with self.assertRaises(SystemExit):
            self.run_command("80")

    def test_battery_readings_on_different_laptops(self):
        from volt_buddy.power import battery
        self.assertEqual(battery.read()["status"], "No battery")
        self.supply("AC", type="Mains", online=0)
        self.supply("usb", type="USB", online=1)  # the real charger has the last word
        bat = self.supply("BAT0", type="Battery", capacity=50, status="Discharging",
                          charge_full=4000000, charge_full_design=5000000, charge_now=2000000,
                          current_now=1000000, voltage_now=12000000, voltage_min_design=11000000)
        info = battery.read()
        self.assertEqual((info["plugged"], info["health"], info["watts"]), (False, 80, 12.0))
        self.assertAlmostEqual(info["hours"], 22 / 12)
        for file in ("charge_full", "charge_full_design", "charge_now", "current_now"):
            (bat / file).unlink()
        info = battery.read()
        self.assertEqual((info["percent"], info["health"], info["hours"]), (50, None, None))


if __name__ == "__main__":
    unittest.main()
