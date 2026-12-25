"""Checks that every kind of firmware reply is understood. Never touches the firmware."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import battery_limit as limit  # noqa: E402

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
        with mock.patch.multiple(limit, CALL=firmware, BATTERY=folder, SAVED=choice), \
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


if __name__ == "__main__":
    unittest.main()
