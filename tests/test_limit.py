"""Checks that every kind of firmware reply is understood. Never touches the firmware."""
import sys
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
