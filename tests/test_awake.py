"""Checks keeping the screen on, with pretend desktop services."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from PyQt6.QtCore import QCoreApplication  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from volt_buddy.computer import awake  # noqa: E402

app = QCoreApplication.instance() or QApplication([])
XFCE, POWER = "org.xfce.ScreenSaver", "org.freedesktop.PowerManagement"


class AwakeTest(unittest.TestCase):
    def setUp(self):
        self.running, self.calls = {XFCE, POWER}, []
        bus = mock.Mock()
        bus.interface().isServiceRegistered = lambda name: mock.Mock(
            value=lambda: name in self.running)
        self.desktop = mock.Mock()
        self.desktop.hold_screen.return_value = True
        self.awake = awake.Awake(self.desktop, bus)
        self.awake.call = self.call

    def call(self, keeper, method, *_arguments):
        self.calls.append((keeper[0], method))
        return mock.Mock(arguments=lambda: [7])

    def test_asks_everyone_once_and_takes_it_back(self):
        self.assertTrue(self.awake.keep(True))
        self.assertTrue(self.awake.keep(True))
        self.assertEqual(self.calls, [(XFCE, "Inhibit"), (POWER, "Inhibit")])
        self.calls.clear()
        self.assertTrue(self.awake.keep(False))
        self.assertEqual(self.calls, [(XFCE, "UnInhibit"), (POWER, "UnInhibit")])
        self.assertEqual(self.awake.cookies, {})
        self.desktop.hold_screen.assert_called_with(False)

    def test_asks_a_lock_screen_that_starts_later(self):
        self.running.clear()
        started = mock.Mock(arguments=lambda: [XFCE, "", ":1.5"])
        stopped = mock.Mock(arguments=lambda: [XFCE, ":1.5", ""])
        self.awake.owner_changed(started)
        self.assertEqual(self.calls, [])  # nobody wants the screen kept on yet
        self.awake.keep(True)
        self.awake.owner_changed(started)
        self.awake.owner_changed(stopped)
        self.assertEqual(self.awake.cookies, {})
        self.awake.owner_changed(started)
        self.assertEqual(self.calls, [(XFCE, "Inhibit")] * 2)

    def test_reports_when_nobody_listens(self):
        self.running.clear()
        self.desktop.hold_screen.return_value = False
        self.assertFalse(self.awake.keep(True))
        self.assertTrue(self.awake.keep(False))


if __name__ == "__main__":
    unittest.main()
