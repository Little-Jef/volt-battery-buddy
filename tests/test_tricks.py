"""Trick choreography and click-through effect behavior."""
import math
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from PyQt6.QtCore import QPointF, QRect
from PyQt6.QtGui import QCursor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton

from volt_buddy.character.prop import TrickEffects
from volt_buddy.character.tricks import (
    SKYWRITING_TRAIL_HEIGHT,
    TRICK_LIST,
    juggling_frame,
    skywriting_frame,
    trick_frame,
)

app = QApplication.instance() or QApplication([])


class TrickChoreographyTest(unittest.TestCase):
    def test_skywriting_finishes_a_star_then_returns_to_start(self):
        start, trail = skywriting_frame(0)
        self.assertEqual((start, trail), ((0.0, 0.0), []))
        _position, trail = skywriting_frame(0.82)
        self.assertEqual(len(trail), 6)
        self.assertEqual(trail[0], trail[-1])
        end, _trail = skywriting_frame(1)
        self.assertEqual(end, (0.0, 0.0))

    def test_gentler_skywriting_has_less_travel(self):
        normal, _ = skywriting_frame(0.5)
        gentle, _ = skywriting_frame(0.5, True)
        self.assertLess(math.hypot(*gentle), math.hypot(*normal))

    def test_juggling_orbs_remain_separate_and_fade_out(self):
        for gentle in (False, True):
            for step in range(101):
                orbs = juggling_frame(step / 100, gentle)
                self.assertEqual(len(orbs), 2 if gentle else 3)
                for index, first in enumerate(orbs):
                    for second in orbs[:index]:
                        self.assertGreaterEqual(math.dist(first[:2], second[:2]), 20)
            self.assertTrue(all(orb[2] == 0 for orb in juggling_frame(1, gentle)))

    def test_all_choreographies_return_to_their_origin_with_bounded_motion(self):
        for trick in TRICK_LIST:
            for gentle in (False, True):
                with self.subTest(trick=trick.name, gentle=gentle):
                    for step in range(101):
                        frame = trick_frame(trick.name, step / 100, gentle)
                        self.assertLessEqual(abs(frame.x), 150)
                        self.assertGreaterEqual(frame.y, -230)
                        self.assertLessEqual(frame.y, 0)
                        self.assertGreater(frame.opacity, 0)
                    end = trick_frame(trick.name, 1, gentle)
                    self.assertAlmostEqual(end.x, 0)
                    self.assertAlmostEqual(end.y, 0)
                    self.assertEqual(end.opacity, 1)

    def test_terminal_help_lists_every_supported_trick(self):
        command = Path(__file__).resolve().parent.parent / "src/volt_buddy/remote.py"
        result = subprocess.run([sys.executable, str(command), "trick", "--help"],
                                check=True, capture_output=True, text=True, timeout=5)
        for trick in TRICK_LIST:
            self.assertIn(trick.name, result.stdout)

    def test_effects_paint_visible_pixels(self):
        parent = QPushButton()
        parent.show()
        effects = TrickEffects(parent)
        self.addCleanup(parent.close)
        self.addCleanup(effects.clear)
        origin = QPointF(400, 500)
        for name in ("skywriting", "juggle", "vanish"):
            with self.subTest(name=name):
                effects.begin(name, origin, QRect(0, 0, 800, 800), 1, False)
                effects.advance(0.5)
                image = effects.grab().toImage()
                point = (skywriting_frame(0.5)[1][-1] if name == "skywriting" else
                         juggling_frame(0.5)[0][:2] if name == "juggle" else (55, -70))
                x = round(origin.x() - effects.x() + point[0])
                y = round(origin.y() - effects.y() + point[1])
                if name == "skywriting":
                    y -= SKYWRITING_TRAIL_HEIGHT
                ratio = image.devicePixelRatio()
                self.assertGreater(image.pixelColor(round(x * ratio), round(y * ratio)).alpha(), 0)

    @unittest.skipUnless(app.platformName() == "xcb" and os.environ.get("VOLT_X11_POINTER_TESTS") == "1"
                         and shutil.which("xdotool"), "requires an isolated X11 display and xdotool")
    def test_effect_window_does_not_intercept_clicks(self):
        button = QPushButton("Click target")
        button.setGeometry(450, 450, 200, 80)
        clicked = []
        button.clicked.connect(lambda: clicked.append(True))
        button.show()
        QTest.qWait(100)
        origin = button.mapToGlobal(button.rect().center())
        effects = TrickEffects(button)
        effects.begin("juggle", QPointF(origin), app.primaryScreen().availableGeometry(), 1, False)
        effects.advance(0.5)
        QTest.qWait(100)
        QCursor.setPos(origin)
        subprocess.run(["xdotool", "click", "1"], check=True, timeout=5)
        QTest.qWait(100)
        self.assertEqual(clicked, [True])
        effects.clear()
        button.close()
