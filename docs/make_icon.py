"""Draws Volt's face as the app icon. Run again if you change how he looks."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
SOURCE = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SOURCE))

from PyQt6.QtCore import QPointF, Qt  # noqa: E402
from PyQt6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402

from volt_buddy.character.rig import Rig  # noqa: E402

SIZE = 512
app = QGuiApplication([])
volt = Rig()
volt.blink_at = 1e9
volt.mood("happy")
for _ in range(300):
    volt.step(1 / 60)
volt.gaze = QPointF(0, 0)
image = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32)
image.fill(Qt.GlobalColor.transparent)
p = QPainter(image)
p.setRenderHint(QPainter.RenderHint.Antialiasing)
p.translate(SIZE / 2, SIZE / 2)
p.scale(5.6, 5.6)
p.translate(0, 82)
volt.paint_head(p, volt.value, 0)
p.end()
image.save(str(SOURCE / "volt_buddy/volt.png"))
