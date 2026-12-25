#!/usr/bin/env python3
"""Volt: a little bat who lives on your desktop and holds up your battery status.

Run:  python3 buddy.py        Click Volt for the panel, or drag to move.
"""
import math
import random
import re
import signal
import sys
import time

from PyQt6.QtCore import QLockFile, QPointF, QProcess, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen, QRegion
from PyQt6.QtWidgets import QApplication, QWidget

import battery
from panel import Panel

W, H = 150, 176
POP_TIME = 0.55  # seconds the click bounce lasts
SLEEP_AFTER = 180  # seconds without mouse movement
BODY, WING, DARK = QColor("#bd93f9"), QColor("#7d5fc0"), QColor("#21222c")

# Reports the window you're using, so Volt can perch on it.
WINDOW_QUERY = ('w=$(xdotool getactivewindow) && xwininfo -id "$w" && '
                'xprop -id "$w" _NET_FRAME_EXTENTS _NET_WM_STATE _NET_WM_WINDOW_TYPE')


def cpu_times():
    with open("/proc/stat") as f:
        numbers = [int(n) for n in f.readline().split()[1:9]]
    return sum(numbers), numbers[3] + numbers[4]


class Buddy(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Volt")
        self.setFixedSize(W, H)
        # Only Volt and the sign catch clicks. The empty corners let them through.
        self.setMask(QRegion(10, 0, 130, 62).united(QRegion(0, 62, W, H - 62)))

        self.settings = battery.load_settings()
        self.info = battery.read()
        battery.log_health(self.info["health"])
        self.action = "idle"  # idle, walk, fly, drag or sleep
        self.message, self.message_until = "", 0
        self.next_walk = time.time() + 5
        self.cursor, self.cursor_moved = QCursor.pos(), time.time()
        self.cpu, self.cpu_last = 0.0, cpu_times()
        self.grab_at = None
        self.dragged = False
        self.fly_from = self.fly_to = QPointF()
        self.fly_start = self.fly_time = 0
        self.walk_to = 0
        self.warned_low = False
        self.popped = 0  # when Volt was last clicked

        self.perch = self.floor()
        spot = self.settings.get("spot")
        if self.settings.get("stay") and spot:
            self.move_inside(*spot)
        else:
            self.move(self.perch[1], self.perch[2])

        self.panel = Panel(self.settings)
        self.panel.limit_changed.connect(self.limit_changed)
        self.panel.stay_changed.connect(self.set_stay)
        self.panel.quit_clicked.connect(QApplication.quit)

        self.query = QProcess(self)
        self.query.finished.connect(self.window_found)
        self.frames = QTimer(self, timeout=self.tick)
        self.frames.start(40)
        self.sensors = QTimer(self, timeout=self.sense)
        self.sensors.start(2000)
        self.say("Hi! I'm Volt")

    # --- where to stand -------------------------------------------------
    def area(self):
        return QApplication.primaryScreen().availableGeometry()

    def floor(self):
        a = self.area()
        return a.left(), a.right() - W, a.bottom() - H + 1

    def move_inside(self, x, y):
        a = self.area()
        self.move(int(min(max(x, a.left()), a.right() - W)),
                  int(min(max(y, a.top()), a.bottom() - H + 1)))

    def window_found(self, code, _status):
        text = bytes(self.query.readAllStandardOutput()).decode(errors="replace")
        if code or "_NET_WM_WINDOW_TYPE_NORMAL" not in text:
            return
        self.setVisible("_NET_WM_STATE_FULLSCREEN" not in text)
        if self.settings.get("stay") or self.action == "drag" or self.panel.isVisible():
            return
        perch = self.floor()
        if "MAXIMIZED_VERT" not in text:
            x, y, width = (int(re.search(rf"{k}:\s+(-?\d+)", text)[1])
                           for k in ("Absolute upper-left X", "Absolute upper-left Y", "Width"))
            frame = re.search(r"FRAME_EXTENTS\(CARDINAL\) = \d+, \d+, (\d+)", text)
            top = y - (int(frame[1]) if frame else 0) - H + 5
            a = self.area()
            left, right = max(x, a.left()), min(x + width, a.right()) - W
            if top >= a.top() and top < perch[2] and right - left > 40:
                perch = (left, right, top)
        if any(abs(a - b) > 4 for a, b in zip(perch, self.perch)):
            self.perch = perch
            self.fly_home()

    def fly_home(self):
        left, right, y = self.perch
        self.fly_from = QPointF(self.pos())
        self.fly_to = QPointF(min(max(self.x(), left), right), y)
        gap = self.fly_to - self.fly_from
        self.fly_time = min(max(math.hypot(gap.x(), gap.y()) / 600, 0.4), 1.8)
        self.fly_start = time.time()
        self.action = "fly"

    # --- noticing what the computer is doing ----------------------------
    def say(self, text, seconds=4):
        self.message, self.message_until = text, time.time() + seconds

    def sense(self):
        old, self.info = self.info, battery.read()
        if self.info["plugged"] != old["plugged"]:
            self.say("Yum, power!" if self.info["plugged"] else "Unplugged!")
        if self.info["status"] == "Not charging" and old["status"] == "Charging":
            self.say("Charging paused")
        low = self.info["percent"] <= 20 and not self.info["plugged"]
        if low and not self.warned_low:
            self.say("Feed me!", 10)
        self.warned_low = low
        total, idle = cpu_times()
        spent = total - self.cpu_last[0]
        if spent:
            self.cpu = 1 - (idle - self.cpu_last[1]) / spent
        self.cpu_last = (total, idle)
        battery.log_health(self.info["health"])
        if self.panel.isVisible():
            self.panel.refresh(self.info)
        if self.query.state() == QProcess.ProcessState.NotRunning:
            self.query.start("sh", ["-c", WINDOW_QUERY])

    def limit_changed(self, mode):
        self.say("Auto limit" if mode == "auto" else f"Limit: {mode}%")

    def set_stay(self, stay):
        self.settings["stay"] = stay
        self.settings["spot"] = [self.x(), self.y()]
        battery.save_settings(self.settings)
        self.next_walk = time.time() + 5
        if not stay:
            self.fly_home()

    # --- animation ------------------------------------------------------
    def tick(self):
        now = time.time()
        cursor = QCursor.pos()
        if cursor != self.cursor:
            self.cursor, self.cursor_moved = cursor, now
        if self.action == "fly":
            t = min((now - self.fly_start) / self.fly_time, 1)
            ease = t * t * (3 - 2 * t)
            at = self.fly_from + (self.fly_to - self.fly_from) * ease
            self.move(int(at.x()), int(at.y() - 30 * math.sin(math.pi * t)))
            if t >= 1:
                self.action, self.next_walk = "idle", now + random.uniform(6, 20)
        elif self.action == "walk":
            step = self.walk_to - self.x()
            self.move(self.x() + max(-2, min(2, step)), self.y())
            if abs(step) <= 2 or self.panel.isVisible():
                self.action, self.next_walk = "idle", now + random.uniform(8, 25)
        elif self.action in ("idle", "sleep"):
            if now - self.cursor_moved > SLEEP_AFTER:
                self.action = "sleep"
            elif self.action == "sleep":
                self.action = "idle"
            elif (now > self.next_walk and not self.settings.get("stay")
                  and not self.panel.isVisible()):
                left, right, _y = self.perch
                self.walk_to = int(min(max(self.x() + random.randint(-260, 260), left), right))
                self.action = "walk"
        # Draw less often when standing still, to save the battery we're watching.
        pace = {"idle": 150, "sleep": 600}.get(self.action, 40)
        if now - self.popped < POP_TIME + 0.1:
            pace = 16
        if self.frames.interval() != pace:
            self.frames.setInterval(pace)
        self.update()

    def sign_text(self):
        if time.time() < self.message_until:
            return self.message, ""
        info = self.info
        pages = [{"Discharging": "On battery", "Not charging": "Plugged in"}.get(
            info["status"], info["status"]), f"Health {info['health']}%"]
        if info["hours"] is not None:
            tail = "left" if not info["plugged"] else "to full"
            pages.append(f"{battery.format_hours(info['hours'])} {tail}")
        if self.settings.get("limit") in ("80", "70"):
            pages.append(f"Limit {self.settings['limit']}%")
        return f"{info['percent']}%", pages[int(time.time() / 5) % len(pages)]

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        now = time.time()
        asleep, moving = self.action == "sleep", self.action in ("fly", "drag")
        hot = self.cpu > 0.7
        worried = self.info["percent"] <= 20 and not self.info["plugged"]
        bob = 0 if asleep else 1.5 * math.sin(now * 3)
        if self.action == "walk":
            bob = 2.5 * abs(math.sin(now * 10))
        flap = math.sin(now * 28) * 24 if moving else 3 * math.sin(now * 2)
        none = Qt.PenStyle.NoPen
        pop = (now - self.popped) / POP_TIME
        p.save()
        if pop < 1:  # squash, then spring back
            wobble = 0.24 * math.exp(-4 * pop) * math.cos(pop * 14)
            p.translate(75, 170)
            p.scale(1 + wobble * 0.5, min(1 - wobble, 1.03))
            p.translate(-75, -170)

        p.setPen(none)
        p.setBrush(WING)
        for side in (-1, 1):
            p.save()
            p.translate(75, 126 + bob)
            p.scale(side, 1)
            wing = QPainterPath(QPointF(20, -8))
            wing.quadTo(QPointF(48, -34 + flap), QPointF(70, -20 + flap))
            wing.quadTo(QPointF(60, -4 + flap / 2), QPointF(58, 12 + flap / 2))
            wing.quadTo(QPointF(50, 4), QPointF(42, 18))
            wing.quadTo(QPointF(34, 10), QPointF(22, 20))
            wing.closeSubpath()
            p.drawPath(wing)
            p.restore()

        stride = 4 * math.sin(now * 10) if self.action == "walk" else 0
        p.setBrush(QColor("#ffb86c"))
        p.drawEllipse(QRectF(54, 160 + min(stride, 0), 16, 10))
        p.drawEllipse(QRectF(80, 160 + min(-stride, 0), 16, 10))

        p.translate(0, bob)
        for side in (-1, 1):
            for color, size in ((BODY, 1.0), (QColor("#ff79c6"), 0.55)):
                p.save()
                p.translate(75 + side * 21, 96)
                p.scale(side * size, size)
                ear = QPainterPath(QPointF(-12, 6))
                ear.quadTo(QPointF(2, -14), QPointF(12, -24))
                ear.quadTo(QPointF(16, -4), QPointF(9, 14))
                ear.closeSubpath()
                p.setBrush(color)
                p.drawPath(ear)
                p.restore()
        p.setBrush(BODY)
        p.drawEllipse(QRectF(42, 90, 66, 74))
        p.setBrush(QColor("#d9c2ff"))
        p.drawEllipse(QRectF(57, 132, 36, 28))

        blink = asleep or now % 4.3 < 0.16
        for x in (62, 88):
            if blink:
                p.setPen(QPen(DARK, 2.5, cap=Qt.PenCapStyle.RoundCap))
                p.drawArc(QRectF(x - 7, 106, 14, 10), 200 * 16, 140 * 16)
                p.setPen(none)
                continue
            p.setBrush(QColor("white"))
            p.drawEllipse(QPointF(x, 112), 9, 10)
            look = QPointF(self.cursor - self.pos()) - QPointF(x, 112)
            far = max(math.hypot(look.x(), look.y()), 1)
            p.setBrush(DARK)
            p.drawEllipse(QPointF(x, 112) + look * (min(far / 20, 4) / far), 4.5, 5)

        p.setPen(QPen(DARK, 2, cap=Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if worried or hot:
            p.drawArc(QRectF(68, 127, 14, 9), 20 * 16, 140 * 16)
        else:
            p.drawArc(QRectF(67, 119, 16, 11), 200 * 16, 140 * 16)
            p.setPen(none)
            p.setBrush(QColor("white"))
            p.drawPolygon(QPointF(70, 129), QPointF(74, 130), QPointF(72, 134))
        p.setPen(none)
        if hot:  # sweat drops when the processor is busy
            p.setBrush(QColor("#8be9fd"))
            drop = (now * 14) % 18
            p.drawEllipse(QRectF(47, 104 + drop, 5, 8))
            p.drawEllipse(QRectF(98, 104 + (drop + 9) % 18, 5, 8))

        p.setPen(QPen(BODY, 7, cap=Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(46, 124), QPointF(29, 60))
        p.drawLine(QPointF(104, 124), QPointF(121, 60))
        self.paint_sign(p)
        if asleep:
            p.setPen(QColor("#f8f8f2"))
            self.set_font(p, 13, True)
            p.drawText(QPointF(112, 88 - 3 * math.sin(now)), "z z")
        p.restore()
        if pop < 1:
            self.paint_sparks(p, pop)

    @staticmethod
    def paint_sparks(p, pop):
        """A quick burst of lines flying out from Volt's middle."""
        colors = ("#f1fa8c", "#ff79c6", "#8be9fd", "#50fa7b")
        reach = 1 - (1 - pop) ** 3
        p.setOpacity(1 - pop)
        for i in range(12):
            angle = math.tau * i / 12
            way = QPointF(math.cos(angle), math.sin(angle))
            p.setPen(QPen(QColor(colors[i % 4]), 3, cap=Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(75, 118) + way * (34 + 32 * reach),
                       QPointF(75, 118) + way * (42 + 32 * reach))
        p.setOpacity(1)

    @staticmethod
    def set_font(p, size, bold):
        font = p.font()
        font.setPixelSize(size)
        font.setBold(bold)
        p.setFont(font)

    def paint_sign(self, p):
        percent = self.info["percent"]
        color = QColor("#50fa7b" if percent > 40 else "#ffb86c" if percent > 20 else "#ff5555")
        p.setPen(QPen(QColor("#6272a4"), 2))
        p.setBrush(QColor("#282a36"))
        p.drawRoundedRect(QRectF(13, 4, 124, 56), 8, 8)
        big, small = self.sign_text()
        p.setPen(QColor("#f8f8f2"))
        if not small:
            self.set_font(p, 16, True)
            p.drawText(QRectF(15, 4, 120, 56), Qt.AlignmentFlag.AlignCenter, big)
            return
        self.set_font(p, 21, True)
        p.drawText(QRectF(15, 6, 120, 26), Qt.AlignmentFlag.AlignCenter, big)
        self.set_font(p, 12, False)
        p.drawText(QRectF(15, 30, 120, 16), Qt.AlignmentFlag.AlignCenter, small)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#44475a"))
        p.drawRoundedRect(QRectF(25, 50, 100, 5), 2.5, 2.5)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(25, 50, max(percent, 5), 5), 2.5, 2.5)

    # --- mouse ----------------------------------------------------------
    def mousePressEvent(self, event):
        self.grab_at, self.dragged = event.globalPosition().toPoint() - self.pos(), False

    def mouseMoveEvent(self, event):
        if self.grab_at is None:
            return
        spot = event.globalPosition().toPoint() - self.grab_at
        if self.dragged or (spot - self.pos()).manhattanLength() > 8:
            self.dragged = True
            self.action = "drag"
            self.move(spot)

    def mouseReleaseEvent(self, _event):
        if self.grab_at is None:
            return
        self.grab_at = None
        if not self.dragged:
            self.toggle_panel()
        elif self.settings.get("stay"):
            self.move_inside(self.x(), self.y())
            self.action = "idle"
            self.set_stay(True)
        else:
            self.fly_home()

    def toggle_panel(self):
        self.popped = time.time()
        self.frames.setInterval(16)
        if self.panel.opened:
            self.panel.pop_close()
            return
        self.panel.refresh(self.info)
        self.panel.refresh_chart()
        self.panel.pop_open()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("battery-buddy")
    app.setQuitOnLastWindowClosed(False)
    battery.DATA.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(battery.DATA / "buddy.lock"))
    if not lock.tryLock(100):
        print("Volt is already running.")
        return
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    buddy = Buddy()
    buddy.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
