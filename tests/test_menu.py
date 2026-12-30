"""Interaction tests for Volt's expandable menu."""
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from PyQt6.QtCore import QPoint, QRect, Qt
from PyQt6.QtGui import QCursor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from volt_buddy.windows.menu import EDGE_ROOM, HEADER, ROW, Item, Menu


app = QApplication.instance() or QApplication([])


class MenuInteractionTest(unittest.TestCase):
    def setUp(self):
        QTest.qWait(150)
        self.chosen = []
        choices = [Item("First", "focus", lambda: self.chosen.append("first")),
                   Item("Disabled", "focus", lambda: self.chosen.append("disabled"), enabled=False),
                   Item("Last", "focus", lambda: self.chosen.append("last"))]
        self.menu = Menu("Volt", "Test", [[Item("Timer", "focus", None, children=choices),
                                            Item("Other", "trick", lambda: self.chosen.append("other"))]])
        self.menu.open_beside(QPoint(450, 350), 70, QRect(0, 0, 1280, 1024))
        QTest.qWait(350)

    def tearDown(self):
        if not self.menu.leaving:
            self.menu.fold()
        QTest.qWait(160)

    def move(self, widget, x, y):
        start = QCursor.pos()
        end = widget.mapToGlobal(QPoint(x, y))
        for step in range(1, 11):
            QCursor.setPos(start + (end - start) * (step / 10))
            QTest.qWait(10)
        QTest.qWait(40)

    @unittest.skipUnless(app.platformName() == "xcb" and os.environ.get("VOLT_X11_POINTER_TESTS") == "1"
                         and shutil.which("xdotool"), "requires an isolated X11 display and xdotool")
    def test_pointer_can_cross_return_reopen_and_select(self):
        menu = self.menu
        self.move(menu, EDGE_ROOM + 80, EDGE_ROOM + menu.tops[0] + ROW // 2)
        self.assertIsNotNone(menu.flyout)
        self.assertTrue(menu.isVisible())
        flyout = menu.flyout
        self.move(flyout, 80, HEADER + ROW // 2)
        self.assertIs(menu.flyout, flyout)
        self.move(menu, EDGE_ROOM + menu.card_offset + 80, EDGE_ROOM + menu.tops[0] + ROW // 2)
        self.assertIs(menu.flyout, flyout)
        self.move(menu, EDGE_ROOM + menu.card_offset + 80, EDGE_ROOM + menu.tops[1] + ROW // 2)
        self.assertIsNone(menu.flyout)
        self.move(menu, EDGE_ROOM + menu.card_offset + 80, EDGE_ROOM + menu.tops[0] + ROW // 2)
        self.assertIsNotNone(menu.flyout)
        flyout = menu.flyout
        self.move(flyout, 80, HEADER + ROW + ROW // 2)
        subprocess.run(["xdotool", "click", "1"], check=True, timeout=5)
        QTest.qWait(80)
        self.assertEqual(self.chosen, [])
        self.assertIs(menu.flyout, flyout)
        self.move(flyout, 80, HEADER + 2 * ROW + ROW // 2)
        subprocess.run(["xdotool", "click", "1"], check=True, timeout=5)
        QTest.qWait(80)
        self.assertEqual(self.chosen, ["last"])
        self.assertTrue(menu.leaving)

    @unittest.skipUnless(app.platformName() == "xcb" and os.environ.get("VOLT_X11_POINTER_TESTS") == "1"
                         and shutil.which("xdotool"), "requires an isolated X11 display and xdotool")
    def test_left_flyout_closes_when_pointer_leaves(self):
        menu = self.menu
        menu.move(980, menu.y())
        self.move(menu, EDGE_ROOM + 80, EDGE_ROOM + menu.tops[0] + ROW // 2)
        self.assertIsNotNone(menu.flyout)
        self.assertGreater(menu.card_offset, 0)
        self.assertTrue(menu.open_area.contains(menu.geometry()))
        self.move(menu.flyout, 80, HEADER + ROW // 2)
        self.move(menu, EDGE_ROOM + menu.card_offset + 80, EDGE_ROOM + menu.tops[1] + ROW // 2)
        self.assertIsNone(menu.flyout)
        self.assertTrue(menu.isVisible())
        self.move(menu, EDGE_ROOM + 80, EDGE_ROOM + menu.tops[0] + ROW // 2)
        self.assertIsNotNone(menu.flyout)
        QCursor.setPos(20, 20)
        QTest.qWait(100)
        self.assertIsNone(menu.flyout)
        subprocess.run(["xdotool", "click", "1"], check=True, timeout=5)
        QTest.qWait(80)
        self.assertTrue(menu.leaving)

    def test_keyboard_selection_skips_disabled_items(self):
        menu = self.menu
        QTest.keyClick(menu, Qt.Key.Key_Down)
        QTest.keyClick(menu, Qt.Key.Key_Right)
        self.assertIsNotNone(menu.flyout)
        self.assertEqual(menu.flyout.pointed, 0)
        QTest.keyClick(menu, Qt.Key.Key_Down)
        self.assertEqual(menu.flyout.pointed, 2)
        QTest.keyClick(menu, Qt.Key.Key_Left)
        self.assertIsNone(menu.flyout)
        QTest.keyClick(menu, Qt.Key.Key_Right)
        self.assertEqual(menu.flyout.pointed, 0)
        QTest.keyClick(menu, Qt.Key.Key_Down)
        QTest.keyClick(menu, Qt.Key.Key_Return)
        self.assertEqual(self.chosen, ["last"])

    def test_reopening_during_fold_keeps_new_menu_open(self):
        self.menu.fold()
        self.menu = Menu("Volt", "Test", [[Item("Other", "trick", lambda: None)]])
        self.menu.open_beside(QPoint(450, 350), 70, QRect(0, 0, 1280, 1024))
        QTest.qWait(350)
        self.assertTrue(self.menu.isVisible())
        QTest.keyClick(self.menu, Qt.Key.Key_Down)
        self.assertEqual(self.menu.pointed, 0)


if __name__ == "__main__":
    unittest.main()
