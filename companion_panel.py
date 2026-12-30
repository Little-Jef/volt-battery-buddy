"""Editable tasks, reminders and local system history in a keyboard-accessible window."""
import csv
import logging
import math
import os
import sqlite3
import shutil
import site
import sys
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from PyQt6.QtCore import (QEasingCurve, QDateTime, QParallelAnimationGroup, QPoint, QPointF,
                          QProcess, QPropertyAnimation, QRectF, QSize, Qt, QTimer, pyqtSignal)
from PyQt6.QtGui import (QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                         QRadialGradient)
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QDateTimeEdit, QDialog, QFileDialog,
                             QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                             QMessageBox, QProgressBar, QPushButton, QScrollArea, QTabWidget,
                             QGraphicsOpacityEffect, QSlider, QSpinBox,
                             QToolButton, QVBoxLayout, QWidget)

import battery
import outfits
from companion_data import RETENTION, SAMPLE_PERIOD
from companion_metrics import Sampler
from prop import paint_trick_effects
from rig import FACE, Rig
from tricks import TRICK_BY_NAME, TRICK_LIST, juggling_frame, trick_frame


BACKLIGHTS = Path("/sys/class/backlight")


STYLE = """
QDialog#companion { background: #101019; color: #eef0f8; }
QWidget { color: #eef0f8; font-size: 13px; }
QWidget#sidebar { background: #181725; border-right: 1px solid #312d43; }
QLabel#brand { color: #f8f2ff; font-size: 25px; font-weight: 800; }
QLabel#eyebrow { color: #c1a8f4; font-size: 10px; font-weight: 700; }
QLabel#pageTitle { color: #faf6ff; font-size: 27px; font-weight: 700; }
QLabel#muted { color: #b1aec0; font-size: 12px; }
QLabel#sectionTitle { color: #f6f1fc; font-size: 16px; font-weight: 700; }
QLabel#status { color: #c9b8ff; padding: 3px 0; }
QLabel#dim { color: #a5aabd; font-size: 12px; }
QLabel#value { color: #f7f6fc; font-size: 24px; font-weight: 700; }
QLabel#heroTitle { color: #fffaff; font-size: 30px; font-weight: 800; }
QLabel#heroNote { color: #e3d8f6; font-size: 13px; }
QLabel#heroPill { color: #f3eaff; background: #534170; border: 1px solid #796499;
                  border-radius: 9px; padding: 5px 10px; font-size: 11px; font-weight: 700; }
QLabel#metricLabel { color: #bcb4cd; font-size: 11px; font-weight: 700; }
QLabel#metricValue { color: #fcf8ff; font-size: 23px; font-weight: 700; }
QLabel#metricHint { color: #aca8bb; font-size: 11px; }
QLabel#countdownValue { color: #fcf8ff; font-size: 40px; font-weight: 700; }
QLabel#accentText { color: #cbb5ff; font-size: 16px; font-weight: 700; }
QFrame#card { background: #1d1b2b; border: 1px solid #363147; border-radius: 14px; }
QFrame#card QLabel, QFrame#card QCheckBox { background: transparent; }
QFrame#metricCard { background: #211e30; border: 1px solid #3b344f; border-radius: 13px; }
QFrame#metricCard QLabel { background: transparent; }
QProgressBar#metricBar { background: #373044; border: 0; border-radius: 2px; max-height: 4px; }
QProgressBar#metricBar::chunk { background: #bc9af3; border-radius: 2px; }
QProgressBar#needBar { background: #302d40; border: 0; border-radius: 5px; min-height: 10px;
                       max-height: 10px; text-align: center; }
QProgressBar#needBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                              stop:0 #9a79d1, stop:1 #d0b2ff); border-radius: 5px; }
QPushButton#careAction { text-align: left; padding: 11px 14px; min-height: 28px; }
QPushButton#careAction:checked { border: 1px solid #d2baff; }
QLabel#careStatus { color: #d4c1f4; background: #29233a; border: 1px solid #443752;
                    border-radius: 9px; padding: 9px 12px; }
QFrame#hero QLabel { background: transparent; }
QFrame#hero QLabel#heroPill { background: #534170; }
QWidget#legacyPage { background: #1d202d; border: 1px solid #303445; border-radius: 12px; }
QListWidget#navigation { background: transparent; border: 0; outline: 0; padding: 0; }
QListWidget#navigation::item { color: #b5b9c9; border-radius: 8px; padding: 10px 12px; }
QListWidget#navigation::item:hover { background: #292b3c; color: #ffffff; }
QListWidget#navigation::item:selected { background: #45375c; color: #f8efff; }
QScrollArea { border: 0; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QPushButton { background: #303344; border: 1px solid #3c4053; border-radius: 7px;
              padding: 8px 12px; color: #f2f1f8; }
QPushButton:hover { background: #3d4055; border-color: #77718d; }
QPushButton:focus { border-color: #c9b8ff; }
QPushButton:pressed { background: #504762; }
QPushButton:checked, QPushButton#primary { background: #bca3f4; color: #1b1528;
                                          border-color: #bca3f4; font-weight: 700; }
QPushButton#primary:hover { background: #d0bfff; }
QPushButton:disabled { background: #242632; color: #75798b; border-color: #343643; }
QToolButton { background: #262236; border: 1px solid #49405b; border-radius: 12px;
              padding: 8px; color: #f2f1f8; }
QToolButton:hover { background: #38304b; border-color: #bca3f4; }
QToolButton:checked { background: #49365f; border: 2px solid #cbb1ff; }
QToolButton:disabled { color: #8f899f; background: #1b1925; }
QLineEdit, QDateTimeEdit, QSpinBox, QListWidget#dataList {
    background: #151721; border: 1px solid #383b4c; border-radius: 7px;
    padding: 8px; selection-background-color: #615282; }
QLineEdit:focus, QDateTimeEdit:focus, QListWidget:focus { border-color: #bca3f4; }
QListWidget#dataList::item { padding: 6px; border-radius: 5px; }
QListWidget#dataList::item:selected { background: #4a3f60; }
QCheckBox { spacing: 9px; padding: 3px 0; }
QScrollBar:vertical { background: transparent; width: 9px; margin: 0; }
QScrollBar::handle:vertical { background: #515366; border-radius: 4px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


def navigation_icon(title):
    image = QPixmap(20, 20)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#c5b2e5"), 1.5, cap=Qt.PenCapStyle.RoundCap,
                        join=Qt.PenJoinStyle.RoundJoin))
    if title == "Overview":
        for x, y in ((3, 3), (11, 3), (3, 11), (11, 11)):
            painter.drawRoundedRect(QRectF(x, y, 5, 5), 1, 1)
    elif title == "Productivity":
        painter.drawRoundedRect(QRectF(3, 3, 14, 14), 3, 3)
        painter.drawPolyline(QPointF(6, 10), QPointF(9, 13), QPointF(14, 7))
    elif title == "Reminders":
        painter.drawEllipse(QRectF(3, 3, 14, 14))
        painter.drawPolyline(QPointF(10, 6), QPointF(10, 10), QPointF(13, 12))
    elif title == "System":
        painter.drawPolyline(QPointF(2, 11), QPointF(6, 11), QPointF(8, 6),
                             QPointF(11, 15), QPointF(13, 10), QPointF(18, 10))
    elif title == "History & privacy":
        path = QPainterPath(QPointF(10, 2))
        path.lineTo(16, 5)
        path.lineTo(16, 10)
        path.quadTo(16, 15, 10, 18)
        path.quadTo(4, 15, 4, 10)
        path.lineTo(4, 5)
        path.closeSubpath()
        painter.drawPath(path)
    elif title == "Battery":
        painter.drawRoundedRect(QRectF(3, 5, 13, 10), 2, 2)
        painter.drawLine(QPointF(18, 8), QPointF(18, 12))
        painter.drawPolyline(QPointF(10, 7), QPointF(8, 11), QPointF(11, 11), QPointF(9, 13))
    elif title == "Computer":
        painter.drawRoundedRect(QRectF(2, 3, 16, 11), 2, 2)
        painter.drawLine(QPointF(10, 14), QPointF(10, 17))
        painter.drawLine(QPointF(6, 17), QPointF(14, 17))
    else:
        painter.drawEllipse(QRectF(4, 4, 12, 12))
        painter.drawEllipse(QRectF(8, 8, 4, 4))
        for x1, y1, x2, y2 in ((10, 2, 10, 4), (10, 16, 10, 18),
                               (2, 10, 4, 10), (16, 10, 18, 10)):
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    painter.end()
    return QIcon(image)


def volt_face_icon(size=40):
    image = QPixmap(os.path.join(os.path.dirname(__file__), "volt.png"))
    for prefix in (sys.prefix, site.getuserbase()):
        if not image.isNull():
            break
        image.load(os.path.join(prefix, "share", "volt-battery-buddy", "volt.png"))
    if image.isNull():
        return QPixmap()
    return image.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)


class HeroCard(QFrame):
    """A small, self-contained backdrop for Volt's portrait."""

    def __init__(self):
        super().__init__(objectName="hero")
        self.setMinimumHeight(185)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(bounds, 18, 18)
        painter.setClipPath(path)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor("#372b50"))
        gradient.setColorAt(0.55, QColor("#29233d"))
        gradient.setColorAt(1, QColor("#22243a"))
        painter.fillPath(path, gradient)
        glow = QRadialGradient(QPointF(self.width() * 0.81, self.height() * 0.48),
                               self.height() * 0.72)
        glow.setColorAt(0, QColor(172, 132, 235, 85))
        glow.setColorAt(1, QColor(172, 132, 235, 0))
        painter.fillRect(bounds, glow)
        painter.setPen(QPen(QColor(210, 192, 245, 35), 1))
        center = QPointF(self.width() * 0.81, self.height() * 0.57)
        for radius in (65, 92, 119):
            painter.drawEllipse(center, radius, radius)
        painter.setPen(QPen(QColor(230, 215, 255, 115), 1.4, cap=Qt.PenCapStyle.RoundCap))
        for x, y, size in ((0.60, 0.20, 4), (0.94, 0.24, 5), (0.56, 0.75, 3), (0.92, 0.77, 3)):
            px, py = self.width() * x, self.height() * y
            painter.drawLine(QPointF(px - size, py), QPointF(px + size, py))
            painter.drawLine(QPointF(px, py - size), QPointF(px, py + size))
        painter.setClipping(False)
        painter.setPen(QPen(QColor("#67557f"), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)


class Portrait(QWidget):
    def __init__(self, settings):
        super().__init__()
        self.setFixedSize(170, 155)
        self.rig = Rig()
        self.appearance = None
        self.sync(settings)

    def sync(self, settings, mood=None, asleep=False):
        chosen = settings.get("outfit", "auto")
        outfit = (outfits.for_today(date.today()) if chosen == "auto"
                  else None if chosen == "none" else chosen)
        appearance = (outfit, settings.get("show_cable", False), mood, asleep)
        if appearance == self.appearance:
            return
        self.appearance = appearance
        self.rig.configure({**settings, "show_sign": False})
        self.rig.wear(outfit)
        self.rig.asleep = asleep
        self.rig.mood("grumpy" if mood == "grumpy" else "asleep" if asleep else
                      mood if mood == "cheerful" else "drowsy" if mood == "sleepy" else "calm")
        for key in FACE:
            self.rig.value[key] = self.rig.target[key]
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(85, 133)
        painter.scale(0.78, 0.78)
        self.rig.paint(painter)
        painter.end()


class CountdownDisplay(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(190, 60)
        self.current = QLabel("25:00", self, objectName="countdownValue")
        self.previous = QLabel(self, objectName="countdownValue")
        for label in (self.current, self.previous):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setGeometry(self.rect())
        self.previous.hide()
        self.animation = None

    def set_seconds(self, seconds):
        minutes, seconds = divmod(max(0, int(seconds)), 60)
        self.set_value(f"{minutes:02d}:{seconds:02d}")

    def set_value(self, value):
        if self.current.text() == value:
            return
        if self.animation is not None:
            self.animation.stop()
            self.animation.deleteLater()
        self.previous.hide()
        self.current.move(0, 0)
        old_value = self.current.text()
        self.previous.setText(old_value)
        self.previous.setGeometry(self.rect())
        self.previous.move(0, 0)
        self.previous.show()
        self.current.setText(value)
        self.current.setGeometry(self.rect())
        self.current.move(0, -self.height())
        self.current.show()
        self.current.raise_()

        self.animation = QParallelAnimationGroup(self)
        for label, start, end in (
                (self.previous, QPoint(0, 0), QPoint(0, self.height())),
                (self.current, QPoint(0, -self.height()), QPoint(0, 0))):
            animation = QPropertyAnimation(label, b"pos", self.animation)
            animation.setDuration(260)
            animation.setStartValue(start)
            animation.setEndValue(end)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            self.animation.addAnimation(animation)
        self.animation.finished.connect(self.previous.hide)
        self.animation.start()


class TrickPreview(QWidget):
    """A self-contained, explicitly started preview of the shared choreography."""

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.rig = Rig()
        self.name = None
        self.progress = 0.0
        self.gentle = False
        self.timer = QTimer(self, timeout=self.advance)
        self.timer.setInterval(33)
        self.setMinimumSize(200, 160)
        self.setAccessibleName("Trick preview")
        self.reset_rig()

    def reset_rig(self):
        self.rig = Rig()
        self.rig.configure(self.settings)
        chosen = self.settings.get("outfit", "auto")
        self.rig.wear(outfits.for_today(date.today()) if chosen == "auto"
                      else None if chosen == "none" else chosen)
        self.rig.mood("happy")

    def start(self, name):
        self.timer.stop()
        self.reset_rig()
        self.name, self.progress = name, 0.0
        self.gentle = bool(self.settings.get("reduced_motion", False))
        self.started = self.last_frame = time.monotonic()
        self.timer.start()
        self.update()

    def stop(self):
        self.timer.stop()
        self.name, self.progress = None, 0.0
        self.reset_rig()
        self.update()

    def advance(self):
        now = time.monotonic()
        elapsed = now - self.started
        self.progress = min(elapsed / TRICK_BY_NAME[self.name].duration, 1.0)
        t, rig = self.progress, self.rig
        frame = trick_frame(self.name, t, self.gentle)
        rig.whirl, rig.toss, rig.stride = frame.whirl, frame.toss, frame.stride
        rig.trick_opacity = frame.opacity
        if frame.spin is not None:
            rig.value["spin"] = frame.spin
            rig.target["spin"] = frame.spin
        airborne = TRICK_BY_NAME[self.name].airborne
        targets = dict(spread=0.9 if airborne else 0.35, tuck=1 if airborne else 0)
        if self.name == "flip":
            targets.update(spread=0.25, tuck=1)
        elif self.name == "whirl":
            targets.update(spread=0.65, tilt=5 * math.sin(math.pi * t))
        elif self.name == "juggle":
            beat = t * math.tau * (1.3 if self.gentle else 2.2)
            targets.update(spread=0.6 + 0.2 * math.sin(beat), lean=5 * math.sin(beat),
                           tilt=7 * math.sin(beat), nod=-5)
            rig.juggle = beat
            x, _, _ = juggling_frame(t, self.gentle)[0]
            rig.look = QPointF(x / 55, -0.8)
        elif self.name == "wingdance":
            beat = t * math.tau * (2 if self.gentle else 4)
            strength = 0.45 if self.gentle else 1
            rig.wingdance = beat, strength
            targets.update(spread=0.5 + 0.3 * math.sin(beat),
                           lean=12 * strength * math.sin(beat),
                           tilt=-10 * strength * math.sin(beat))
        elif self.name == "vanish":
            targets.update(spread=0.55, point=0.6, nod=-5)
        elif self.name == "swoop":
            targets.update(spread=1, power=0.55,
                           lean=math.sin(math.tau * t) * (8 if self.gentle else 24))
        rig.aim(**targets)
        rig.step(min(now - self.last_frame, 0.1))
        self.last_frame = now
        if t >= 1:
            self.stop()
        else:
            self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        background = QLinearGradient(0, 0, self.width(), self.height())
        background.setColorAt(0, QColor("#302540"))
        background.setColorAt(1, QColor("#211e31"))
        painter.setPen(QPen(QColor("#4c3b5f"), 1))
        painter.setBrush(background)
        painter.drawRoundedRect(QRectF(self.rect()), 12, 12)
        painter.setPen(QColor("#cdb7e7"))
        font = painter.font()
        font.setPixelSize(11)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRectF(14, 8, self.width() - 28, 20),
                         "PREVIEW" if self.name else "PREVIEW ON REQUEST")
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(193, 157, 231, 30))
        painter.drawEllipse(QPointF(self.width() / 2, self.height() - 12), 46, 5)
        extents = {"skywriting": (160, 330), "loop": (200, 350), "swoop": (240, 310),
                   "flip": (150, 310), "juggle": (130, 245), "toss": (120, 210)}
        width, height = extents.get(self.name, (120, 160))
        scale = min(0.9, (self.width() - 24) / (2 * width), (self.height() - 30) / height)
        painter.translate(self.width() / 2, self.height() - 15)
        painter.scale(scale, scale)
        if self.name:
            frame = trick_frame(self.name, self.progress, self.gentle)
            painter.save()
            painter.translate(frame.x, frame.y)
            self.rig.paint(painter)
            painter.restore()
            paint_trick_effects(painter, self.name, self.progress, self.gentle)
        else:
            self.rig.paint(painter)


class CompanionPanel(QDialog):
    start_focus = pyqtSignal()
    stop_focus = pyqtSignal()
    battery_settings = pyqtSignal()
    sample_ready = pyqtSignal(object)
    visibility_changed = pyqtSignal(bool)
    care_requested = pyqtSignal(str)
    cancel_treat_requested = pyqtSignal()
    play_requested = pyqtSignal(str)
    cancel_play_requested = pyqtSignal()
    pop_bubble_requested = pyqtSignal()
    outfit_requested = pyqtSignal(str)
    trick_requested = pyqtSignal(str)

    def __init__(self, store, settings, thermometer, battery_info, locked, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.store, self.settings = store, settings
        self.thermometer, self.battery_info, self.locked = thermometer, battery_info, locked
        self.character_info = lambda: None
        self.actions_enabled = False
        self.trick_availability = lambda _name: "Desktop tricks require the X11/XWayland pet."
        self.wardrobe_signature = None
        self.setWindowTitle("Volt — desktop companion")
        self.setObjectName("companion")
        self.setStyleSheet(STYLE)
        self.resize(920, 680)
        self.sampler = Sampler()
        self.live_sampler = Sampler()
        self.alert = None
        self.latest = None
        self.sampling = False
        self.closing = threading.Event()
        self.destroyed.connect(lambda _object=None, event=self.closing: event.set())
        self.notifications = set()
        self.error_alert = None
        self.disk_alert = None
        self.last_disk_alert = None
        self.summary_day = None
        self.screen_sleep_action = None
        self.screen_sleep_deadline = None
        self.backlight = None
        self.backlight_max = 0
        self.brightness_pending = None

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        sidebar = QWidget(objectName="sidebar")
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(16, 26, 16, 20)
        side.setSpacing(8)
        sidebar.setFixedWidth(205)
        brand = QWidget()
        brand_row = QHBoxLayout(brand)
        brand_row.setContentsMargins(0, 0, 0, 0)
        brand_row.setSpacing(8)
        face = QLabel(objectName="brandIcon")
        face.setPixmap(volt_face_icon())
        face.setFixedSize(40, 40)
        face.setScaledContents(True)
        face.setAccessibleName("Volt")
        brand_row.addWidget(face)
        brand_row.addWidget(QLabel("VOLT", objectName="brand"))
        brand_row.addStretch()
        side.addWidget(brand)
        side.addWidget(QLabel("YOUR LITTLE CO-PILOT", objectName="eyebrow"))
        side.addSpacing(24)
        self.navigation = QListWidget(objectName="navigation")
        self.navigation.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.navigation.setAccessibleName("Companion navigation")
        self.navigation.setIconSize(QSize(20, 20))
        self.navigation.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.navigation.setTextElideMode(Qt.TextElideMode.ElideRight)
        side.addWidget(self.navigation, 1)
        footer = QLabel("✦  HERE WITH YOU\n\nMade for your desktop.\nYour data stays with you.",
                        objectName="muted")
        footer.setWordWrap(True)
        side.addWidget(footer)
        outer.addWidget(sidebar)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 27, 32, 20)
        layout.setSpacing(8)
        self.page_title = QLabel(objectName="pageTitle")
        self.page_subtitle = QLabel(objectName="muted")
        self.page_subtitle.setWordWrap(True)
        layout.addWidget(self.page_title)
        layout.addWidget(self.page_subtitle)
        layout.addSpacing(12)
        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        self.tabs.setDocumentMode(True)
        layout.addWidget(self.tabs, 1)
        outer.addWidget(content, 1)
        self.page_descriptions = []
        for title, description, page in (
                ("Overview", "Your little corner of the desktop.", self.overview_page()),
                ("Productivity", "Make room for what matters.", self.productivity_page()),
                ("Reminders", "A gentle nudge, right when you need it.", self.reminder_page()),
                ("System", "A closer look at your computer.", self.system_page()),
                ("History & privacy", "Your information, on your terms.", self.privacy_page()),
                ("Care & play", "A little time together goes a long way.", self.care_page()),
                ("Wardrobe", "Find a look that feels like Volt.", self.wardrobe_page())):
            self.add_page(title, description, page)
        self.navigation.currentRowChanged.connect(self.select_page)
        self.tabs.currentChanged.connect(self.navigation.setCurrentRow)
        self.navigation.setCurrentRow(0)
        self.status = QLabel("", objectName="status")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.refresh()
        self.sample_ready.connect(self.save_sample)

        self.reminder_timer = QTimer(self, timeout=self.check_reminders)
        self.reminder_timer.start(15000)
        self.sample_timer = QTimer(self, timeout=self.sample)
        self.sample_timer.start(SAMPLE_PERIOD * 1000)
        self.live_timer = QTimer(self, timeout=self.refresh_system)
        self.live_timer.start(5000)
        self.disk_timer = QTimer(self, timeout=self.check_disk_alert)
        self.disk_timer.start(SAMPLE_PERIOD * 1000)
        self.screen_sleep_timer = QTimer(self, timeout=self.update_screen_sleep)
        self.brightness_timer = QTimer(self, singleShot=True, timeout=self.apply_brightness)
        self.brightness_process = QProcess(self)
        self.brightness_process.finished.connect(self.brightness_finished)
        self.brightness_process.errorOccurred.connect(self.brightness_process_error)
        self.brightness_timeout = QTimer(self, singleShot=True, timeout=self.brightness_process.kill)
        self.setup_brightness()
        QTimer.singleShot(0, self.check_reminders)
        QTimer.singleShot(0, self.sample)
        QTimer.singleShot(0, self.check_disk_alert)
        self.set_actions_enabled(False)

    def add_page(self, title, description, page):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        index = self.tabs.addTab(scroll, title)
        self.page_descriptions.append(description)
        self.navigation.addItem(QListWidgetItem(navigation_icon(title), title))
        return index

    def select_page(self, index):
        if index < 0:
            return
        if index != 5:
            self.trick_preview.stop()
        self.tabs.setCurrentIndex(index)
        self.page_title.setText(self.tabs.tabText(index))
        self.page_subtitle.setText(self.page_descriptions[index])

    def showEvent(self, event):
        super().showEvent(event)
        self.visibility_changed.emit(True)
        self.refresh_system()

    def hideEvent(self, event):
        if hasattr(self, "trick_preview"):
            self.trick_preview.stop()
        super().hideEvent(event)
        self.visibility_changed.emit(False)

    @staticmethod
    def card(title=None, description=None):
        frame = QFrame(objectName="card")
        box = QVBoxLayout(frame)
        box.setContentsMargins(18, 16, 18, 16)
        box.setSpacing(10)
        if title:
            box.addWidget(QLabel(title, objectName="sectionTitle"))
        if description:
            note = QLabel(description, objectName="muted")
            note.setWordWrap(True)
            box.addWidget(note)
        return frame, box

    @staticmethod
    def metric_card(title):
        frame = QFrame(objectName="metricCard")
        box = QVBoxLayout(frame)
        box.setContentsMargins(15, 13, 15, 13)
        box.setSpacing(5)
        heading = QLabel(title, objectName="metricLabel")
        heading.setWordWrap(True)
        value = QLabel("—", objectName="metricValue")
        hint = QLabel("", objectName="metricHint")
        hint.setWordWrap(True)
        bar = QProgressBar(objectName="metricBar")
        bar.setRange(0, 100)
        bar.setTextVisible(False)
        bar.setFixedHeight(4)
        box.addWidget(heading)
        box.addWidget(value)
        box.addWidget(hint)
        box.addStretch()
        box.addWidget(bar)
        return frame, value, hint, bar

    def overview_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 4, 0)
        box.setSpacing(14)
        hero = HeroCard()
        hero_box = QHBoxLayout(hero)
        hero_box.setContentsMargins(24, 19, 12, 19)
        hero_box.setSpacing(8)
        details = QVBoxLayout()
        details.setSpacing(8)
        details.addWidget(QLabel("✦  YOUR DESKTOP COMPANION", objectName="eyebrow"))
        details.addWidget(QLabel("Hey, I'm Volt.", objectName="heroTitle"))
        welcome = QLabel("A little company for your day, and a little clarity for your desktop.",
                         objectName="heroNote")
        welcome.setWordWrap(True)
        details.addWidget(welcome)
        details.addSpacing(5)
        self.mood_badge = QLabel("Companion mood unavailable", objectName="heroPill")
        self.mood_badge.setWordWrap(True)
        details.addWidget(self.mood_badge, alignment=Qt.AlignmentFlag.AlignLeft)
        details.addStretch()
        hero_box.addLayout(details, 1)
        self.portrait = Portrait(self.settings)
        hero_box.addWidget(self.portrait, alignment=Qt.AlignmentFlag.AlignCenter)
        box.addWidget(hero)

        heading = QHBoxLayout()
        heading.addWidget(QLabel("Your desktop, at a glance", objectName="sectionTitle"))
        heading.addStretch()
        heading.addWidget(QLabel("LIVE READINGS", objectName="eyebrow"))
        box.addLayout(heading)
        metrics = QHBoxLayout()
        metrics.setSpacing(10)
        charge, self.overview, self.charge_hint, self.charge_bar = self.metric_card("BATTERY")
        health, self.battery_health, self.health_hint, self.health_bar = self.metric_card("BATTERY HEALTH")
        cpu, self.cpu_value, self.cpu_hint, self.cpu_bar = self.metric_card("PROCESSOR")
        for metric in (charge, health, cpu):
            metrics.addWidget(metric, 1)
        box.addLayout(metrics)

        companion_card, companion_box = self.card()
        companion_heading = QHBoxLayout()
        companion_heading.addWidget(QLabel("A little about Volt", objectName="sectionTitle"))
        companion_heading.addStretch()
        self.battery_button = QPushButton("Battery details")
        self.battery_button.clicked.connect(self.battery_settings)
        companion_heading.addWidget(self.battery_button)
        companion_box.addLayout(companion_heading)
        self.friendship = QLabel("Companion feelings are unavailable in this mode.", objectName="accentText")
        self.friendship.setWordWrap(True)
        companion_box.addWidget(self.friendship)
        self.memories = QLabel("Volt's memories are available with the X11/XWayland pet.",
                               objectName="muted")
        self.memories.setWordWrap(True)
        companion_box.addWidget(self.memories)
        self.recent_interaction = QLabel("A new day for little moments together.", objectName="muted")
        self.recent_interaction.setWordWrap(True)
        companion_box.addWidget(self.recent_interaction)
        self.needs_summary = QLabel("Care needs are unavailable in this mode.", objectName="muted")
        self.needs_summary.setWordWrap(True)
        companion_box.addWidget(self.needs_summary)
        self.capabilities = QLabel()
        self.capabilities.setWordWrap(True)
        self.capabilities.setObjectName("muted")
        self.capabilities.hide()
        companion_box.addWidget(self.capabilities)
        self.native_controls = QWidget()
        native_box = QVBoxLayout(self.native_controls)
        native_box.setContentsMargins(0, 0, 0, 0)
        self.native_pet = QPushButton("Start experimental desktop pet")
        self.native_hide = QPushButton("Hide dashboard")
        self.native_hide.setEnabled(False)
        native_box.addWidget(self.native_pet)
        native_box.addWidget(self.native_hide)
        self.native_controls.hide()
        companion_box.addWidget(self.native_controls)
        box.addWidget(companion_card)
        box.addStretch()
        return page

    def care_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(14)
        frame, content = self.card("Care for your buddy",
                                   "Care changes only while Volt is running and unlocked. "
                                   "There is no penalty for taking time away.")
        self.care_state = QLabel("Companion care is unavailable in this mode.")
        self.care_state.setWordWrap(True)
        self.care_state.setObjectName("careStatus")
        content.addWidget(self.care_state)
        self.needs_controls = QWidget()
        needs = QGridLayout(self.needs_controls)
        needs.setContentsMargins(0, 0, 0, 0)
        needs.setHorizontalSpacing(12)
        needs.setVerticalSpacing(8)
        self.fullness_bar = QProgressBar()
        self.playfulness_bar = QProgressBar()
        for row, (label, bar) in enumerate((("Fullness", self.fullness_bar),
                                            ("Playfulness", self.playfulness_bar))):
            bar.setRange(0, 100)
            bar.setFormat("%v / 100")
            bar.setObjectName("needBar")
            bar.setAccessibleName(label)
            title = QLabel(label)
            title.setStyleSheet("font-weight: 700;")
            needs.addWidget(title, row, 0)
            needs.addWidget(bar, row, 1)
        content.addWidget(self.needs_controls)
        self.care_message = QLabel("", objectName="muted")
        self.care_message.setWordWrap(True)
        self.care_message.setMinimumHeight(22)
        content.addWidget(self.care_message)
        self.care_controls = QWidget()
        grid = QGridLayout(self.care_controls)
        grid.setContentsMargins(0, 0, 0, 0)
        for index, (text, action, accessible) in enumerate((
                ("♡  Pet Volt", "pet", "Pet Volt"), ("✦  Firefly", "bug", "Release a firefly"),
                ("●  Berry", "berry", "Give a berry"), ("★  Star biscuit", "star", "Give a star biscuit"))):
            button = QPushButton(text)
            button.setObjectName("careAction")
            button.setAccessibleName(accessible)
            button.setToolTip(accessible)
            button.clicked.connect(lambda _checked=False, value=action: self.care_requested.emit(value))
            grid.addWidget(button, index // 2, index % 2)
        cancel_treat = QPushButton("Remove treat")
        cancel_treat.setAccessibleName("Remove waiting treat")
        cancel_treat.setObjectName("careAction")
        cancel_treat.clicked.connect(self.cancel_treat_requested)
        grid.addWidget(cancel_treat, 2, 0)
        content.addWidget(self.care_controls)
        box.addWidget(frame)
        play, play_box = self.card("Play together", "Choose a short desktop game. "
                                   "Cancel anytime; only completed games count.")
        self.game_status = QLabel("Ready to play", objectName="careStatus")
        self.game_status.setWordWrap(True)
        play_box.addWidget(self.game_status)
        self.play_controls = QWidget()
        grid = QGridLayout(self.play_controls)
        grid.setContentsMargins(0, 0, 0, 0)
        self.play_buttons = {}
        for index, (text, action) in enumerate((
                ("◫  Fetch a toy", "fetch"), ("◫  Keyboard fetch", "fetch_keyboard"),
                ("○  Pop bubbles", "bubbles"), ("↻  Do a trick", "trick"),
                ("⌖  Chase my mouse", "chase"))):
            button = QPushButton(text)
            button.setObjectName("careAction")
            if action == "fetch_keyboard":
                button.setAccessibleName("Fetch without dragging")
                button.setToolTip("Fetch without dragging")
            button.setCheckable(True)
            button.clicked.connect(lambda _checked=False, value=action: self.play_requested.emit(value))
            grid.addWidget(button, index // 2, index % 2)
            self.play_buttons[action] = button
        self.pop_button = QPushButton("Pop next bubble")
        self.pop_button.clicked.connect(self.pop_bubble_requested)
        grid.addWidget(self.pop_button, 2, 1)
        self.cancel_game_button = QPushButton("Cancel play")
        self.cancel_game_button.clicked.connect(self.cancel_play_requested)
        grid.addWidget(self.cancel_game_button, 3, 0)
        play_box.addWidget(self.play_controls)
        box.addWidget(play)
        showcase, showcase_box = self.card("Trick showcase",
                                          "Choose a trick, preview it on request, or ask Volt to perform.")
        self.trick_showcase = showcase
        self.trick_list = QListWidget(objectName="dataList")
        self.trick_list.setAccessibleName("Choose a trick")
        self.trick_list.setMaximumHeight(150)
        for trick in TRICK_LIST:
            self.trick_list.addItem(trick.title)
        showcase_box.addWidget(self.trick_list)
        self.trick_description = QLabel(objectName="muted")
        self.trick_description.setWordWrap(True)
        showcase_box.addWidget(self.trick_description)
        self.trick_preview = TrickPreview(self.settings)
        showcase_box.addWidget(self.trick_preview)
        controls = QGridLayout()
        self.preview_trick_button = QPushButton("Preview")
        self.perform_trick_button = QPushButton("Ask Volt")
        self.surprise_trick_button = QPushButton("Surprise me")
        self.preview_trick_button.clicked.connect(self.preview_selected_trick)
        self.perform_trick_button.clicked.connect(self.perform_selected_trick)
        self.surprise_trick_button.clicked.connect(self.perform_surprise_trick)
        controls.addWidget(self.preview_trick_button, 0, 0)
        controls.addWidget(self.perform_trick_button, 0, 1)
        controls.addWidget(self.surprise_trick_button, 1, 0, 1, 2)
        showcase_box.addLayout(controls)
        self.trick_message = QLabel(objectName="muted")
        self.trick_message.setWordWrap(True)
        showcase_box.addWidget(self.trick_message)
        self.trick_list.currentRowChanged.connect(self.update_trick_selection)
        self.trick_list.setCurrentRow(0)
        box.addWidget(showcase)
        box.addStretch()
        return page

    def selected_trick(self):
        return TRICK_LIST[max(0, self.trick_list.currentRow())]

    def update_trick_selection(self, _index):
        self.trick_preview.stop()
        trick = self.selected_trick()
        self.trick_description.setText(trick.description)
        self.preview_trick_button.setAccessibleName(f"Preview {trick.title}")
        self.perform_trick_button.setAccessibleName(f"Ask Volt to perform {trick.title}")
        self.update_trick_availability()

    def update_trick_availability(self):
        reason = self.trick_availability(self.selected_trick().name)
        self.perform_trick_button.setEnabled(self.actions_enabled and not reason)
        self.surprise_trick_button.setEnabled(self.actions_enabled)
        self.trick_message.setText(reason)
        self.trick_message.setVisible(bool(reason))

    def preview_selected_trick(self):
        self.trick_preview.start(self.selected_trick().name)

    def perform_selected_trick(self):
        self.trick_preview.stop()
        self.trick_requested.emit(self.selected_trick().name)

    def perform_surprise_trick(self):
        self.trick_preview.stop()
        self.trick_requested.emit("")

    def outfit_icon(self, name):
        image = QPixmap(96, 96)
        image.fill(Qt.GlobalColor.transparent)
        rig = Rig()
        rig.configure({**self.settings, "show_sign": False})
        selected = outfits.for_today(date.today()) if name == "auto" else None if name == "none" else name
        rig.wear(selected)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(48, 88)
        painter.scale(0.61, 0.61)
        rig.paint(painter)
        painter.end()
        return QIcon(image)

    def wardrobe_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 4, 0)
        frame, content = self.card("Volt's wardrobe",
                                   "Choose a look, or earn a few special pieces by spending time together.")
        self.wardrobe_note = QLabel("Wardrobe changes are unavailable in this mode.", objectName="muted")
        self.wardrobe_note.setWordWrap(True)
        content.addWidget(self.wardrobe_note)
        self.wardrobe_holiday = outfits.for_today(date.today())
        preview = HeroCard()
        preview_box = QHBoxLayout(preview)
        preview_box.setContentsMargins(12, 8, 16, 8)
        self.wardrobe_portrait = Portrait(self.settings)
        preview_box.addWidget(self.wardrobe_portrait)
        words = QVBoxLayout()
        words.addStretch()
        words.addWidget(QLabel("VOLT'S CURRENT LOOK", objectName="eyebrow"))
        self.wardrobe_selected = QLabel(objectName="sectionTitle")
        self.wardrobe_selected.setWordWrap(True)
        words.addWidget(self.wardrobe_selected)
        self.wardrobe_story = QLabel(objectName="muted")
        self.wardrobe_story.setWordWrap(True)
        words.addWidget(self.wardrobe_story)
        words.addStretch()
        preview_box.addLayout(words, 1)
        content.addWidget(preview)
        grid = QGridLayout()
        self.wardrobe_buttons = {}
        for index, (name, label) in enumerate(outfits.WARDROBE):
            button = QToolButton()
            button.setText(label)
            button.setAccessibleName(label + " outfit")
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setIcon(self.outfit_icon(name))
            button.setIconSize(QSize(88, 88))
            button.setCheckable(True)
            button.clicked.connect(lambda _checked=False, value=name: self.outfit_requested.emit(value))
            grid.addWidget(button, index // 3, index % 3)
            self.wardrobe_buttons[name] = button
        content.addLayout(grid)
        box.addWidget(frame)
        box.addStretch()
        return page

    def set_actions_enabled(self, enabled):
        self.actions_enabled = enabled
        self.care_controls.setEnabled(enabled)
        self.play_controls.setEnabled(enabled)
        self.needs_controls.setVisible(enabled)
        self.care_message.setText("" if enabled else
                                  "Care and play are available with the X11/XWayland pet.")
        self.update_trick_availability()
        self.set_game_state(None)
        self.update_wardrobe(None)

    def set_game_state(self, kind):
        self.pop_button.setEnabled(self.actions_enabled and kind == "bubbles")
        self.cancel_game_button.setEnabled(self.actions_enabled and kind is not None)
        for action, button in getattr(self, "play_buttons", {}).items():
            button.setChecked(action == kind)
            button.setEnabled(self.actions_enabled and kind is None)
        if kind is None:
            self.game_status.setText("Ready to play")
        else:
            names = {
                "fetch": "Fetch in progress",
                "bubbles": "Bubble pop in progress",
            }
            self.game_status.setText(names.get(kind, "Play in progress"))
        self.announce(self.game_status.text(), self.game_status)

    def announce(self, text, target=None):
        label = target or self.care_message
        label.setText(text)
        effect = getattr(label, "_fade_effect", None)
        if effect is None:
            effect = QGraphicsOpacityEffect(label)
            label.setGraphicsEffect(effect)
            label._fade_effect = effect
        animation = getattr(label, "_fade_animation", None)
        if animation is not None:
            animation.stop()
        animation = QPropertyAnimation(effect, b"opacity", label)
        animation.setDuration(220)
        animation.setStartValue(0.35)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.start()
        label._fade_animation = animation

    def animate_need(self, bar, value):
        animation = getattr(bar, "_value_animation", None)
        if animation is not None:
            animation.stop()
        animation = QPropertyAnimation(bar, b"value", bar)
        animation.setDuration(420)
        animation.setStartValue(bar.value())
        animation.setEndValue(value)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.start()
        bar._value_animation = animation

    def update_wardrobe(self, character):
        unlocked = set(character.get("unlocks", [])) if character else set()
        selected = self.settings.get("outfit", "auto")
        holiday = outfits.for_today(date.today())
        signature = (self.actions_enabled, selected, tuple(sorted(unlocked)), holiday)
        if signature == self.wardrobe_signature:
            return
        self.wardrobe_signature = signature
        if holiday != self.wardrobe_holiday:
            self.wardrobe_holiday = holiday
            self.wardrobe_buttons["auto"].setIcon(self.outfit_icon("auto"))
        self.wardrobe_note.setText(
            "Choose a look. Locked pieces show their milestones." if self.actions_enabled else
            "Wardrobe changes are available with the X11/XWayland pet.")
        self.wardrobe_selected.setText(dict(outfits.WARDROBE).get(selected, selected))
        self.wardrobe_story.setText(outfits.STORIES.get(selected, "A look chosen just for Volt."))
        self.wardrobe_portrait.sync(self.settings)
        for name, label in outfits.WARDROBE:
            button = self.wardrobe_buttons[name]
            milestone = outfits.MILESTONES.get(name)
            available = milestone is None or name in unlocked or name == selected
            button.setEnabled(self.actions_enabled and available)
            button.setChecked(name == selected)
            if available:
                button.setText(label)
            else:
                descriptions = {"pets": "cuddles", "plays": "games",
                                "treats": "treats", "days": "visit days"}
                button.setText(f"{label}\nLocked: {milestone[1]} {descriptions[milestone[0]]}")
            description = outfits.STORIES[name]
            if milestone and not available:
                description += " Unlock: " + milestone[2] + "."
            button.setToolTip(description)
            button.setAccessibleDescription(description)

    def productivity_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 4, 0)
        box.setSpacing(14)
        focus_card, focus_box = self.card("Focus", "Take 25 minutes for one thing at a time.")
        self.summary = QLabel()
        focus_box.addWidget(self.summary)
        self.focus_countdown = CountdownDisplay()
        focus_box.addWidget(self.focus_countdown)
        self.focus_status = QLabel("Focus timer: stopped")
        self.focus_status.setObjectName("muted")
        focus_box.addWidget(self.focus_status)
        row = QHBoxLayout()
        focus = QPushButton("Start 25-minute focus")
        focus.setObjectName("primary")
        focus.clicked.connect(self.start_focus)
        row.addWidget(focus)
        stop = QPushButton("Stop focus")
        stop.clicked.connect(self.stop_focus)
        row.addWidget(stop)
        row.addStretch()
        focus_box.addLayout(row)
        box.addWidget(focus_card)
        task_card, task_box = self.card("Tasks", "Keep a short list close at hand.")
        self.task_list = QListWidget(objectName="dataList")
        self.task_list.setMinimumHeight(100)
        self.task_list.setMaximumHeight(130)
        self.task_list.currentItemChanged.connect(self.load_task)
        task_box.addWidget(self.task_list)
        self.task_text = QLineEdit(placeholderText="Task description")
        self.task_text.setMaxLength(200)
        task_box.addWidget(self.task_text)
        row = QHBoxLayout()
        for label, action in (("Add", self.add_task), ("Save edit", self.edit_task),
                              ("Complete / reopen", self.toggle_task), ("Delete", self.delete_task)):
            button = QPushButton(label)
            if label == "Add":
                button.setObjectName("primary")
            button.clicked.connect(action)
            row.addWidget(button)
        task_box.addLayout(row)
        box.addWidget(task_card, 1)
        return page

    def set_focus_countdown(self, seconds):
        self.focus_countdown.set_seconds(seconds)

    def reminder_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 4, 0)
        frame, content = self.card("Your reminders", "Volt alerts you while running. "
                                   "Reminders missed while he is closed appear when he starts again.")
        self.reminder_notifications = QCheckBox(
            "Also send desktop notifications", checked=self.settings.get("reminder_notifications", True))
        self.reminder_notifications.toggled.connect(self.set_reminder_notifications)
        content.addWidget(self.reminder_notifications)
        self.reminder_list = QListWidget(objectName="dataList")
        self.reminder_list.setMinimumHeight(160)
        self.reminder_list.currentItemChanged.connect(self.load_reminder)
        content.addWidget(self.reminder_list)
        self.reminder_text = QLineEdit(placeholderText="Reminder")
        self.reminder_text.setMaxLength(200)
        content.addWidget(self.reminder_text)
        self.reminder_time = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.reminder_time.setCalendarPopup(True)
        self.reminder_time.setDisplayFormat("yyyy-MM-dd HH:mm")
        content.addWidget(self.reminder_time)
        row = QHBoxLayout()
        for label, action in (("Add", self.add_reminder), ("Save edit", self.edit_reminder),
                              ("Delete", self.delete_reminder)):
            button = QPushButton(label)
            if label == "Add":
                button.setObjectName("primary")
            button.clicked.connect(action)
            row.addWidget(button)
        content.addLayout(row)
        box.addWidget(frame, 1)
        return page

    def system_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 4, 0)
        box.setSpacing(14)
        current_card, current_box = self.card("Right now", "Live readings from this computer.")
        self.current = QLabel("Reading local system information…")
        self.current.setWordWrap(True)
        current_box.addWidget(self.current)
        box.addWidget(current_card)
        brightness_card, brightness_box = self.card(
            "Screen brightness", "Adjust the built-in display backlight.")
        self.brightness_slider = QSlider(Qt.Orientation.Horizontal)
        self.brightness_slider.setRange(1, 100)
        self.brightness_slider.setAccessibleName("Screen brightness")
        self.brightness_slider.setEnabled(False)
        self.brightness_slider.valueChanged.connect(self.queue_brightness)
        brightness_box.addWidget(self.brightness_slider)
        self.brightness_status = QLabel("Screen brightness is unavailable.")
        self.brightness_status.setWordWrap(True)
        brightness_box.addWidget(self.brightness_status)
        box.addWidget(brightness_card)
        sleep_card, sleep_box = self.card(
            "Screen sleep", "Turn off the screen once after a countdown, even if you're active. "
            "Volt must keep running; your computer and programs stay on.")
        self.screen_sleep_minutes = QSpinBox()
        self.screen_sleep_minutes.setRange(1, 720)
        self.screen_sleep_minutes.setValue(30)
        self.screen_sleep_minutes.setSuffix(" minutes")
        self.screen_sleep_minutes.setAccessibleName("Screen sleep countdown in minutes")
        sleep_box.addWidget(self.screen_sleep_minutes)
        self.screen_sleep_status = QLabel("Screen sleep is unavailable on this desktop.")
        self.screen_sleep_status.setWordWrap(True)
        sleep_box.addWidget(self.screen_sleep_status)
        row = QHBoxLayout()
        self.screen_sleep_start = QPushButton("Start screen sleep timer")
        self.screen_sleep_start.setEnabled(False)
        self.screen_sleep_start.clicked.connect(self.start_screen_sleep)
        row.addWidget(self.screen_sleep_start)
        self.screen_sleep_cancel = QPushButton("Cancel screen sleep timer")
        self.screen_sleep_cancel.setEnabled(False)
        self.screen_sleep_cancel.clicked.connect(self.cancel_screen_sleep)
        row.addWidget(self.screen_sleep_cancel)
        sleep_box.addLayout(row)
        box.addWidget(sleep_card)
        history_card, history_box = self.card("Recent history", "A summary of locally recorded samples.")
        self.history = QLabel()
        self.history.setWordWrap(True)
        history_box.addWidget(self.history)
        box.addWidget(history_card)
        self.disk_alerts = QCheckBox(
            "Warn about critically low home disk space",
            checked=self.settings.get("disk_alerts", False))
        self.disk_alerts.toggled.connect(self.set_disk_alerts)
        box.addWidget(self.disk_alerts)
        box.addStretch()
        return page

    def setup_brightness(self):
        self.brightness_command = shutil.which("gdbus")
        if not self.brightness_command:
            self.brightness_status.setText("Screen brightness needs gdbus and systemd-logind.")
            return
        for device in sorted(BACKLIGHTS.glob("*")):
            try:
                maximum = int((device / "max_brightness").read_text().strip())
                current = int((device / "brightness").read_text().strip())
                if maximum <= 0 or not 0 <= current <= maximum:
                    continue
            except (OSError, ValueError):
                continue
            self.backlight, self.backlight_max = device, maximum
            self.brightness_slider.setEnabled(True)
            self.refresh_brightness()
            return
        self.brightness_status.setText("No readable built-in display backlight was found.")

    def refresh_brightness(self):
        if (self.backlight is None or self.brightness_pending is not None
                or self.brightness_timer.isActive()
                or self.brightness_process.state() != QProcess.ProcessState.NotRunning
                or self.brightness_slider.isSliderDown()):
            return
        try:
            current = int((self.backlight / "brightness").read_text().strip())
            if not 0 <= current <= self.backlight_max:
                raise ValueError("invalid brightness reading")
        except (OSError, ValueError) as error:
            self.brightness_slider.setEnabled(False)
            self.brightness_status.setText(f"Could not read screen brightness: {error}")
            return
        self.brightness_slider.blockSignals(True)
        self.brightness_slider.setValue(max(1, round(current * 100 / self.backlight_max)))
        self.brightness_slider.blockSignals(False)
        self.brightness_slider.setEnabled(True)
        self.brightness_status.setText(f"Brightness: {round(current * 100 / self.backlight_max)}%")

    def queue_brightness(self, value):
        self.brightness_pending = value
        self.brightness_status.setText(f"Brightness: {value}% (applying)")
        self.brightness_timer.start(150)

    def apply_brightness(self):
        if (self.brightness_pending is None or self.backlight is None
                or self.brightness_process.state() != QProcess.ProcessState.NotRunning):
            return
        self.brightness_timer.stop()
        value, self.brightness_pending = self.brightness_pending, None
        raw = max(1, round(value * self.backlight_max / 100))
        self.brightness_timeout.start(5000)
        self.brightness_process.start(self.brightness_command, [
            "call", "--system", "--dest", "org.freedesktop.login1",
            "--object-path", "/org/freedesktop/login1/session/self",
            "--method", "org.freedesktop.login1.Session.SetBrightness",
            "backlight", self.backlight.name, f"uint32 {raw}"])

    def brightness_finished(self, code, status):
        self.brightness_timeout.stop()
        if self.closing.is_set():
            return
        if code or status != QProcess.ExitStatus.NormalExit:
            detail = bytes(self.brightness_process.readAllStandardError()).decode(errors="replace").strip()
            self.brightness_pending = None
            self.brightness_timer.stop()
            self.refresh_brightness()
            self.report_error(f"Could not change screen brightness: {detail or 'request failed or timed out'}")
            return
        if self.brightness_pending is not None:
            self.apply_brightness()
        else:
            self.refresh_brightness()

    def brightness_process_error(self, error):
        if not self.closing.is_set() and error == QProcess.ProcessError.FailedToStart:
            self.brightness_timeout.stop()
            self.brightness_pending = None
            self.brightness_timer.stop()
            self.refresh_brightness()
            self.report_error(f"Could not start brightness control: {self.brightness_process.errorString()}")

    def set_screen_sleep_action(self, action):
        self.screen_sleep_action = action
        self.screen_sleep_start.setEnabled(action is not None)
        self.screen_sleep_status.setText(
            "Screen sleep timer: stopped" if action is not None
            else "Screen sleep is unavailable on this desktop; use your desktop's power settings.")

    def start_screen_sleep(self):
        if self.screen_sleep_action is None:
            return
        self.screen_sleep_deadline = time.monotonic() + self.screen_sleep_minutes.value() * 60
        self.screen_sleep_cancel.setEnabled(True)
        self.screen_sleep_timer.start(1000)
        self.update_screen_sleep()

    def cancel_screen_sleep(self):
        self.screen_sleep_timer.stop()
        self.screen_sleep_deadline = None
        self.screen_sleep_cancel.setEnabled(False)
        self.screen_sleep_status.setText("Screen sleep timer: stopped")

    def update_screen_sleep(self):
        if self.screen_sleep_deadline is None:
            return
        remaining = math.ceil(self.screen_sleep_deadline - time.monotonic())
        if remaining > 0:
            minutes, seconds = divmod(remaining, 60)
            self.screen_sleep_status.setText(f"Screen sleeps in {minutes}:{seconds:02d}")
            return
        self.screen_sleep_timer.stop()
        self.screen_sleep_deadline = None
        self.screen_sleep_cancel.setEnabled(False)
        if self.screen_sleep_action():
            self.screen_sleep_status.setText("Screen sleep timer: complete")
        else:
            self.screen_sleep_status.setText("Screen sleep failed.")
            self.report_error("Volt could not turn off the screen on this desktop.")

    def privacy_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 4, 0)
        frame, content = self.card(
            "Local history", "System and network history stays on this computer and is pruned "
            "after 30 days while Volt runs. It can include connection names. Battery health "
            "readings are stored separately and do not expire automatically. "
            "Volt does not track apps or websites.")
        self.recording = QCheckBox("Record system and network history",
                                   checked=self.settings.get("record_history", True))
        self.recording.toggled.connect(self.set_recording)
        content.addWidget(self.recording)
        clear = QPushButton("Delete system and network history")
        clear.clicked.connect(self.confirm_clear)
        content.addWidget(clear, alignment=Qt.AlignmentFlag.AlignLeft)
        export = QPushButton("Export recorded system history as CSV")
        export.clicked.connect(self.export_history)
        content.addWidget(export, alignment=Qt.AlignmentFlag.AlignLeft)
        kept = QLabel("Tasks, reminders, settings, and character memories are kept.", objectName="muted")
        kept.setWordWrap(True)
        content.addWidget(kept)
        box.addWidget(frame)
        box.addStretch()
        return page

    @staticmethod
    def selected(widget):
        item = widget.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def perform(self, action):
        try:
            action()
            self.status.clear()
            self.refresh()
        except (sqlite3.Error, OSError, ValueError) as error:
            self.status.setText(f"Could not save or read Volt's data: {error}")

    def report_error(self, message):
        logging.error("%s", message)
        self.status.setText(message)
        if self.error_alert is None:
            alert = QMessageBox(QMessageBox.Icon.Warning, "Volt companion", message)
            self.error_alert = alert
            alert.finished.connect(lambda _result: self.clear_error_alert())
            alert.open()

    def clear_error_alert(self):
        self.error_alert.deleteLater()
        self.error_alert = None

    def load_task(self, current, _previous):
        if current:
            self.task_text.setText(current.data(Qt.ItemDataRole.UserRole + 1)[0])

    def add_task(self):
        self.perform(lambda: self.store.add_task(self.task_text.text()))

    def edit_task(self):
        task = self.selected(self.task_list)
        if task is not None:
            self.perform(lambda: self.store.edit_task(task, self.task_text.text()))

    def toggle_task(self):
        item = self.task_list.currentItem()
        if item:
            task = item.data(Qt.ItemDataRole.UserRole)
            done = item.data(Qt.ItemDataRole.UserRole + 1)[1]
            self.perform(lambda: self.store.complete_task(task, not done))

    def delete_task(self):
        task = self.selected(self.task_list)
        if task is not None:
            self.perform(lambda: self.store.delete_task(task))

    def load_reminder(self, current, _previous):
        if current:
            text, due = current.data(Qt.ItemDataRole.UserRole + 1)
            self.reminder_text.setText(text)
            self.reminder_time.setDateTime(QDateTime.fromSecsSinceEpoch(int(due)))

    def add_reminder(self):
        self.perform(lambda: self.store.add_reminder(
            self.reminder_text.text(), self.reminder_time.dateTime().toSecsSinceEpoch()))

    def edit_reminder(self):
        reminder = self.selected(self.reminder_list)
        if reminder is not None:
            self.perform(lambda: self.store.edit_reminder(
                reminder, self.reminder_text.text(), self.reminder_time.dateTime().toSecsSinceEpoch()))

    def delete_reminder(self):
        reminder = self.selected(self.reminder_list)
        if reminder is not None:
            self.perform(lambda: self.store.delete_reminder(reminder))

    def refresh(self):
        self.task_list.clear()
        for task, text, completed in self.store.tasks():
            item = QListWidgetItem(("✓ " if completed is not None else "○ ") + text)
            item.setData(Qt.ItemDataRole.UserRole, task)
            item.setData(Qt.ItemDataRole.UserRole + 1, (text, completed is not None))
            self.task_list.addItem(item)
        self.reminder_list.clear()
        for reminder, text, due in self.store.reminders():
            item = QListWidgetItem(f"{datetime.fromtimestamp(due):%Y-%m-%d %H:%M}  {text}")
            item.setData(Qt.ItemDataRole.UserRole, reminder)
            item.setData(Qt.ItemDataRole.UserRole + 1, (text, due))
            self.reminder_list.addItem(item)
        self.refresh_summary()
        self.refresh_system()

    def refresh_summary(self):
        today = date.today()
        start = time.mktime(today.timetuple())
        end = time.mktime((today + timedelta(days=1)).timetuple())
        focus, tasks = self.store.summary(start, end)
        self.summary.setText(f"Today: {focus} completed focus sessions · {tasks} completed tasks")
        self.summary_day = today

    def set_recording(self, enabled):
        previous = self.settings.get("record_history", True)
        self.settings["record_history"] = enabled
        try:
            battery.save_settings(self.settings)
        except OSError as error:
            self.settings["record_history"] = previous
            self.recording.blockSignals(True)
            self.recording.setChecked(previous)
            self.recording.blockSignals(False)
            self.status.setText(f"Could not save the history setting: {error}")
            return
        self.reset_sampling()
        self.status.setText("History recording is on." if enabled else "History recording is paused.")

    def set_reminder_notifications(self, enabled):
        previous = self.settings.get("reminder_notifications", True)
        self.settings["reminder_notifications"] = enabled
        try:
            battery.save_settings(self.settings)
        except OSError as error:
            self.settings["reminder_notifications"] = previous
            self.reminder_notifications.blockSignals(True)
            self.reminder_notifications.setChecked(previous)
            self.reminder_notifications.blockSignals(False)
            self.status.setText(f"Could not save the notification setting: {error}")

    def set_disk_alerts(self, enabled):
        previous = self.settings.get("disk_alerts", False)
        self.settings["disk_alerts"] = enabled
        try:
            battery.save_settings(self.settings)
        except OSError as error:
            self.settings["disk_alerts"] = previous
            self.disk_alerts.blockSignals(True)
            self.disk_alerts.setChecked(previous)
            self.disk_alerts.blockSignals(False)
            self.status.setText(f"Could not save the disk alert setting: {error}")
            return
        if enabled:
            self.check_disk_alert()

    def check_disk_alert(self):
        if (self.closing.is_set() or not self.settings.get("disk_alerts", False)
                or self.settings.get("quiet", False) or self.locked() or self.disk_alert is not None):
            return
        now = time.monotonic()
        if self.last_disk_alert is not None and now - self.last_disk_alert < 3600:
            return
        try:
            disk = shutil.disk_usage(os.path.expanduser("~"))
        except OSError as error:
            logging.warning("Could not check home disk space: %s", error)
            return
        if disk.total <= 0 or disk.free > 5 * 2**30 or disk.free / disk.total >= 0.05:
            return
        self.last_disk_alert = now
        alert = QMessageBox(QMessageBox.Icon.Warning, "Volt disk space warning",
                            f"Your home filesystem has {self.value(disk.free, ' GiB', 2**30)} "
                            "free (less than 5%). Consider freeing space.")
        self.disk_alert = alert

        def closed(_result):
            self.disk_alert = None
            alert.deleteLater()

        alert.finished.connect(closed)
        alert.open()

    def reset_sampling(self):
        self.sampler = Sampler()

    def confirm_clear(self):
        if QMessageBox.question(self, "Delete history", "Delete Volt's system, network and battery "
                                "health history? Tasks and reminders will remain. UPower's system "
                                "history is managed separately.") == QMessageBox.StandardButton.Yes:
            self.perform(self.clear_history)

    def clear_history(self):
        self.reset_sampling()
        self.store.clear_history()
        battery.HEALTH_LOG.unlink(missing_ok=True)

    def export_history(self):
        path, _selected = QFileDialog.getSaveFileName(
            self, "Export system history (includes network names)", "volt-history.csv", "CSV files (*.csv)")
        if not path:
            return
        try:
            rows = self.store.samples(time.time() - RETENTION)
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            with os.fdopen(descriptor, "w", newline="", encoding="utf-8") as file:
                os.fchmod(file.fileno(), 0o600)
                writer = csv.writer(file)
                writer.writerow(("timestamp_utc_seconds", "cpu_percent", "memory_bytes", "temperature_c",
                                 "disk_free_bytes", "connection_name", "received_bytes",
                                 "sent_bytes", "battery_percent", "interface_status"))
                writer.writerows(rows)
        except (OSError, sqlite3.Error) as error:
            self.status.setText(f"Could not export history: {error}")
            return
        self.status.setText("History exported. The file may contain network names.")

    def sample(self):
        if self.closing.is_set():
            return
        try:
            self.store.prune()
        except sqlite3.Error as error:
            self.sample_timer.stop()
            self.report_error(f"System history cleanup stopped: {error}")
            return
        if not self.settings.get("record_history", True) or self.locked():
            self.sampler = Sampler()
            return
        if self.sampling:
            return
        self.sampling = True
        sampler, info = self.sampler, dict(self.battery_info())

        def read():
            try:
                values = sampler.read(self.thermometer, info)
            except (OSError, ValueError) as error:
                values = error
            if not self.closing.is_set():
                try:
                    self.sample_ready.emit((sampler, values))
                except RuntimeError as error:
                    logging.warning("Could not deliver a system sample: %s", error)

        threading.Thread(target=read, daemon=True).start()

    def save_sample(self, result):
        self.sampling = False
        if self.closing.is_set():
            return
        sampler, values = result
        if sampler is not self.sampler or not self.settings.get("record_history", True) or self.locked():
            return
        if isinstance(values, (OSError, ValueError)):
            self.sample_timer.stop()
            self.report_error(f"System history stopped: {values}")
            return
        try:
            values = dict(values)
            values.pop("memory_total")
            values.pop("disk_total")
            timestamp = int(time.time() // SAMPLE_PERIOD) * SAMPLE_PERIOD
            self.store.save_sample(timestamp, **values)
        except sqlite3.Error as error:
            self.sample_timer.stop()
            self.report_error(f"System history stopped: {error}")

    @staticmethod
    def value(number, unit="", scale=1):
        return "Unavailable" if number is None else f"{number / scale:.1f}{unit}"

    def refresh_system(self):
        if self.closing.is_set() or not self.isVisible():
            return
        self.refresh_brightness()
        self.update_trick_availability()
        try:
            if self.summary_day != date.today():
                self.refresh_summary()
            info = self.battery_info()
            values = self.live_sampler.read(self.thermometer, info, collect_network=False)
            samples = self.store.samples(time.time() - RETENTION)
        except (sqlite3.Error, OSError) as error:
            self.status.setText(f"System information unavailable: {error}")
            return
        self.current.setText(
            f"CPU: {self.value(values['cpu'], '%')}   "
            f"Memory: {self.value(values['memory'], ' GiB', 2**30)} used of "
            f"{self.value(values['memory_total'], ' GiB', 2**30)}\n"
            f"Temperature: {self.value(values['temperature'], ' °C')}   "
            f"Free space (home): {self.value(values['disk_free'], ' GiB', 2**30)} of "
            f"{self.value(values['disk_total'], ' GiB', 2**30)}\n"
            f"Battery: {self.value(values['battery'], '%')}   "
            f"Network: {self.live_sampler.interface_status()} (not an internet test)\n"
            f"Last recorded connection: {samples[-1][5] or samples[-1][9] or 'Unavailable' if samples else 'Unavailable'}")
        self.overview.setText(self.value(values["battery"], "%"))
        self.charge_hint.setText(info.get("status", "Unavailable"))
        health = info.get("health") if info.get("status") != "No battery" else None
        self.battery_health.setText(self.value(health, "%"))
        self.health_hint.setText("Of design capacity" if health is not None else "Not reported")
        self.cpu_value.setText(self.value(values["cpu"], "%"))
        self.cpu_hint.setText("Current usage" if values["cpu"] is not None else "Waiting for a reading")
        for bar, reading in ((self.charge_bar, values["battery"]), (self.health_bar, health),
                             (self.cpu_bar, values["cpu"])):
            bar.setVisible(reading is not None)
            if reading is not None:
                bar.setValue(max(0, min(100, round(reading))))
        character = self.character_info()
        if character is not None:
            mood = character["mood"]
            self.mood_badge.setText(f"✦  Feeling {mood}" + (" · resting" if character["asleep"] else ""))
            self.friendship.setText(character["story"][0])
            self.memories.setText(character["story"][1])
            self.recent_interaction.setText(character.get("recent") or
                                            "A new day for little moments together.")
            fullness = character.get("fullness")
            playfulness = character.get("playfulness")
            if fullness is not None and playfulness is not None:
                needs = f"Fullness {fullness:.0f}/100  ·  Playfulness {playfulness:.0f}/100"
                self.needs_summary.setText(needs)
                self.animate_need(self.fullness_bar, round(fullness))
                self.animate_need(self.playfulness_bar, round(playfulness))
                cues = []
                if fullness < 30:
                    cues.append("A treat would be nice.")
                if playfulness < 30:
                    cues.append("Volt could use a little play.")
                self.care_state.setText(" ".join(cues) or "Volt is happy to spend time with you.")
            self.portrait.sync(self.settings, mood, character["asleep"])
        else:
            self.mood_badge.setText("Companion mood unavailable")
            self.friendship.setText("Companion feelings are unavailable in this mode.")
            self.memories.setText("Volt's memories are available with the X11/XWayland pet.")
            self.recent_interaction.setText("Companion interactions are unavailable in this mode.")
            self.needs_summary.setText("Care needs are unavailable in this mode.")
            self.care_state.setText("Companion care is unavailable in this mode.")
            self.portrait.sync(self.settings)
        self.update_wardrobe(character)
        received = sum(row[6] for row in samples if row[6] is not None)
        sent = sum(row[7] for row in samples if row[7] is not None)
        measured = any(row[6] is not None and row[7] is not None for row in samples)
        traffic = (f"Measured traffic: {self.value(received, ' MiB', 2**20)} down, "
                   f"{self.value(sent, ' MiB', 2**20)} up." if measured else "Traffic: unavailable.")
        def average(index, unit, scale=1):
            readings = [row[index] for row in samples if row[index] is not None]
            return self.value(sum(readings) / len(readings), unit, scale) if readings else "Unavailable"

        self.history.setText(f"Local history: {len(samples)} samples over up to 30 days.\n"
                             f"Sample averages — CPU: {average(1, '%')}   Memory: {average(2, ' GiB', 2**30)}   "
                             f"Temperature: {average(3, ' °C')}\n{traffic} "
                             "Traffic has gaps with multiple interfaces, resets, or while Volt is stopped.")

    def check_reminders(self):
        if self.closing.is_set() or self.alert is not None or self.locked():
            return
        try:
            reminders = self.store.due_reminders()
        except sqlite3.Error as error:
            self.reminder_timer.stop()
            self.report_error(f"Reminders stopped: {error}")
            return
        if not reminders:
            return
        reminder, text, _due = reminders[0]
        self.notify(text)
        alert = QMessageBox(QMessageBox.Icon.Information, "Volt reminder", text, parent=self)
        done = alert.addButton("Done", QMessageBox.ButtonRole.AcceptRole)
        snooze = alert.addButton("Snooze 10 minutes", QMessageBox.ButtonRole.ActionRole)
        later = alert.addButton("Later", QMessageBox.ButtonRole.RejectRole)
        alert.setEscapeButton(later)
        self.alert = alert

        def finish(button):
            try:
                if button is done:
                    self.store.mark_delivered(reminder)
                elif button is snooze:
                    self.store.snooze(reminder, time.time() + 600)
                self.refresh()
            except sqlite3.Error as error:
                self.report_error(f"Could not update reminder: {error}")
            self.alert = None
            alert.deleteLater()

        alert.buttonClicked.connect(finish)
        def rejected():
            self.alert = None
            alert.deleteLater()

        alert.rejected.connect(rejected)
        alert.open()

    def notify(self, text, title="Reminder"):
        if not self.settings.get("reminder_notifications", True):
            return
        command = shutil.which("notify-send")
        if not command:
            self.status.setText("Desktop notifications are unavailable; check Volt's window.")
            return
        process = QProcess(self)
        self.notifications.add(process)

        def ended(code, _status):
            if code:
                self.status.setText("Desktop notification failed; see Volt's window.")
            self.notifications.discard(process)
            process.deleteLater()

        def failed(error):
            if error == QProcess.ProcessError.FailedToStart:
                self.status.setText("Could not start desktop notifications; see Volt's window.")
                self.notifications.discard(process)
                process.deleteLater()

        process.finished.connect(ended)
        process.errorOccurred.connect(failed)
        process.start(command, ["--app-name=Volt", "--", title, text])

    def shutdown(self):
        if self.closing.is_set():
            return
        self.closing.set()
        self.trick_preview.stop()
        self.reminder_timer.stop()
        self.sample_timer.stop()
        self.live_timer.stop()
        self.disk_timer.stop()
        self.screen_sleep_timer.stop()
        self.brightness_timer.stop()
        self.brightness_timeout.stop()
        if self.brightness_process.state() != QProcess.ProcessState.NotRunning:
            self.brightness_process.kill()
            self.brightness_process.waitForFinished(1000)
        if self.disk_alert is not None:
            self.disk_alert.close()
        self.store.close()
