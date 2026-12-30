"""Draws the README's pictures, with made-up battery data. Needs Pillow for the animation."""
import io
import math
import os
import random
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.dont_write_bytecode = True
DOCS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOCS.parent / "src"))

from PIL import Image  # noqa: E402
from PyQt6.QtCore import QBuffer, QPointF, QRectF, Qt  # noqa: E402
from PyQt6.QtGui import QColor, QImage, QPainter, QPainterPath, QPixmap  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from volt_buddy import buddy  # noqa: E402
from volt_buddy.character.rig import DIP, Rig  # noqa: E402
from volt_buddy.dashboard.pages import settings  # noqa: E402
from volt_buddy.power import battery, battery_limit  # noqa: E402

random.seed(7)
folder = Path(tempfile.mkdtemp())
battery.DATA, battery.SETTINGS = folder, folder / "settings.json"
battery.HEALTH_LOG = folder / "health.csv"
settings.AUTOSTART = folder / "autostart.desktop"
battery_limit.options = lambda: ("100", "80", "70")
INFO = {"percent": 64, "status": "Discharging", "plugged": False, "health": 96, "watts": 7.8,
        "hours": 4.6}
battery.read = lambda: dict(INFO)
NOW = time.time()


def pretend_history(_seconds):
    rows = [(NOW - 21000 + i * 300, 38 + min(i * 1.4, 42), 1) for i in range(36)]
    return rows + [(NOW - 10200 + i * 300, 80 - i * 0.47 - math.sin(i / 4), 2) for i in range(35)]


battery._history = pretend_history
app = QApplication([])
BACK = QColor("#20222e")
PAGE = ("64%", "4h 36m left", 64, "")


def settle(rig, mood, seconds=4, **aim):
    rig.blink_at = 1e9
    rig.aim(**aim)
    rig.mood(mood)
    for _ in range(int(seconds * 60)):
        rig.step(1 / 60)


def hero():
    k, wide, high = 2, 236, 236
    looks = (("santa", "cheerful", ("Ho ho ho!", "", 64, ""), {}),
             (None, "happy", PAGE, {"point": 1, "turn": 0.5}),
             ("hacker", "cheerful", ("sudo nap", "zzz... granted", 64, "code"), {}))
    image = QImage(wide * 3 * k, high * k, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(k, k)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, wide * 3, high), 18, 18)
    p.fillPath(path, BACK)
    for i, (outfit, mood, page, aim) in enumerate(looks):
        rig = Rig()
        rig.resize(k)
        rig.wear(outfit)
        rig.page = rig.next_page = page
        settle(rig, mood, **aim)
        p.save()
        p.translate(wide * (i + 0.5), 207)
        rig.paint(p)
        p.restore()
    p.end()
    image.save(str(DOCS / "hero.png"))


def windows():
    volt = buddy.Buddy()
    volt.timer.stop()
    volt.today = lambda: date(2026, 6, 10)
    volt.settings.update(limit="80", limit_checked="Jun 10 at 09:12")
    volt.dashboard.show_mode()
    volt.mind.memory.update(met="2026-05-20", days=18, bond=0.4, joy=0.8, pets=42, treats=17, throws=6)
    dashboard = volt.dashboard
    dashboard.live_sampler.read = lambda *_args, **_options: {
        "cpu": 12.0, "memory": 5.2 * 2**30, "memory_total": 16 * 2**30, "temperature": 48,
        "disk_free": 210 * 2**30, "disk_total": 460 * 2**30, "battery": INFO["percent"]}
    dashboard.resize(920, 680)
    volt.open_dashboard()
    QTest.qWait(900)
    save(dashboard.grab(), "dashboard.png")
    volt.dashboard.show_page("Battery")
    volt.dashboard.refresh_battery(INFO)
    volt.dashboard.refresh_chart()
    QTest.qWait(1500)
    volt.dashboard.chart.drawn = 1.0
    save(dashboard.grab(), "battery.png")
    dashboard.close()
    volt.state = "stand"
    volt.show_menu()
    menu = volt.menu
    menu.unfold.stop()
    menu.unfold.setCurrentTime(300)
    menu.point_at(4)
    menu.glide.setCurrentTime(130)
    save(menu.grab(), "menu.png")
    menu.fold()


def save(picture, name):
    clear = QPixmap(picture.size())
    clear.fill(Qt.GlobalColor.transparent)
    p = QPainter(clear)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if name in ("dashboard.png", "battery.png"):
        path = QPainterPath()
        path.addRoundedRect(QRectF(picture.rect()), 14, 14)
        p.setClipPath(path)
    p.drawPixmap(0, 0, picture)
    p.end()
    clear.save(str(DOCS / name))


def animation():
    """A short loop: a look around, a hop, a twirl into each outfit, and ducking away."""
    fps, wide, high = 20, 290, 224
    rig = Rig()
    rig.blink_at = 1.0
    rig.page = rig.next_page = PAGE
    frames = []
    dip = 0.0

    def play(seconds, page, mood, each=None, **aim):
        nonlocal dip
        neutral = dict.fromkeys(("turn", "tilt", "nod", "hop", "spread", "point", "away", "power",
                                 "swing", "squash"), 0)
        for i in range(int(seconds * fps)):
            t = i / (seconds * fps)
            rig.show(*(page(t) if callable(page) else page))
            rig.aim(**(neutral | aim))
            rig.mood(mood)
            if each:
                each(t)
            for _ in range(3):
                rig.step(1 / fps / 3)
            image = QImage(wide, high, QImage.Format.Format_RGB32)
            image.fill(BACK)
            p = QPainter(image)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.translate(QPointF(wide / 2, high - 12 + dip))
            rig.paint(p)
            p.end()
            data = QBuffer()
            data.open(QBuffer.OpenModeFlag.WriteOnly)
            image.save(data, "PNG")
            frames.append(Image.open(io.BytesIO(bytes(data.data()))).convert("RGB"))

    def twirl(outfit, kind, color=None):
        def each(t):
            rig.whirl = 2 * t * t * (3 - 2 * t)
            if t >= 0.4 and rig.outfit != outfit:
                rig.wear(outfit)
                rig.burst(kind, 20, color=color)
            if t > 0.95:
                rig.whirl = 0.0
        return each

    def duck(t):
        nonlocal dip
        dip = (DIP + 12) * (t if t < 1 else 1) ** 2

    def rise(t):
        nonlocal dip
        dip = (DIP + 12) * (1 - min(t * 2.5, 1))

    play(1.4, PAGE, "calm")
    play(0.9, PAGE, "curious", turn=-0.9, tilt=-7)
    play(0.9, PAGE, "curious", turn=0.9, tilt=7)
    play(0.5, PAGE, "happy", hop=24, spread=0.8)
    play(1.1, ("Ho ho ho!", "", 64, ""), "happy", twirl("santa", "snow"), spread=0.35)
    play(1.5, ("Ho ho ho!", "", 64, ""), "cheerful")
    play(1.1, ("I'm in.", "", 64, ""), "happy", twirl("hacker", "spark", QColor("#50fa7b")),
         spread=0.35)

    def typing(t):
        rig.hacking = t < 0.96
    play(2.8, lambda t: ("sudo nap"[:int(t * 14)], "zzz... granted" if t > 0.7 else "", 64, "code"),
         "focused", typing, nod=4)
    rig.hacking = False
    play(0.8, ("sudo nap", "zzz... granted", 64, "code"), "cheerful", hop=6)
    play(0.6, PAGE, "happy", duck, away=1)
    play(1.2, PAGE, "calm", away=1)
    play(1.1, PAGE, "happy", lambda t: (rise(t), twirl(None, "spark")(t)), spread=0.6)
    play(0.8, PAGE, "calm")
    palette = Image.new("RGB", (wide * 4, high))
    for i, n in enumerate((10, len(frames) // 3, len(frames) * 5 // 9, len(frames) * 2 // 3)):
        palette.paste(frames[n], (wide * i, 0))
    palette = palette.quantize(160)
    small = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    small[0].save(DOCS / "volt.gif", save_all=True, append_images=small[1:], duration=1000 // fps,
                  loop=0, optimize=True)
    sheet = Image.new("RGB", (wide * 7, high * 3))
    for i in range(21):
        sheet.paste(frames[i * (len(frames) - 1) // 20], (i % 7 * wide, i // 7 * high))
    return sheet


if sys.argv[1:] != ["windows"]:  # "windows" redraws only the dashboard and menu
    hero()
    contact = animation()
    if len(sys.argv) > 1:  # an overview of the animation, for checking it
        contact.save(sys.argv[1])
windows()
