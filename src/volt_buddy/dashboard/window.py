"""The dashboard that opens when you click Volt. Each page is in its own file in pages/."""
import logging
import sqlite3
import threading
import time
from datetime import date, datetime, timedelta

from PyQt6.QtCore import QEasingCurve, QProcess, QPropertyAnimation, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from volt_buddy.computer.desktop import monitor_at
from volt_buddy.dashboard.data import RETENTION, SAMPLE_PERIOD
from volt_buddy.dashboard.metrics import Sampler
from volt_buddy.dashboard.pages.battery import BatteryPage
from volt_buddy.dashboard.pages.care import CarePage
from volt_buddy.dashboard.pages.computer import ComputerPage
from volt_buddy.dashboard.pages.overview import OverviewPage
from volt_buddy.dashboard.pages.privacy import PrivacyPage
from volt_buddy.dashboard.pages.reminders import RemindersPage
from volt_buddy.dashboard.pages.settings import SettingsPage
from volt_buddy.dashboard.pages.system import SystemPage
from volt_buddy.dashboard.pages.tasks import TasksPage
from volt_buddy.dashboard.pages.wardrobe import WardrobePage
from volt_buddy.dashboard.style import STYLE, navigation_icon, volt_face_icon

ROOMY, NARROWEST = 800, 640  # window widths: below the first, the sidebar shows only its icons


class Dashboard(OverviewPage, CarePage, WardrobePage, TasksPage, RemindersPage, SystemPage,
                PrivacyPage, BatteryPage, ComputerPage, SettingsPage, QDialog):
    """The window itself: its sidebar, its timers, and keeping every page up to date."""

    start_focus = pyqtSignal()
    stop_focus = pyqtSignal()
    limit_changed = pyqtSignal(str)
    helper_ended = pyqtSignal(bool)  # whether the limit script worked
    stay_changed = pyqtSignal(bool)
    setting_changed = pyqtSignal(str)
    quit_clicked = pyqtSignal()
    sample_ready = pyqtSignal(object)
    care_requested = pyqtSignal(str)
    cancel_treat_requested = pyqtSignal()
    play_requested = pyqtSignal(str)
    cancel_play_requested = pyqtSignal()
    pop_bubble_requested = pyqtSignal()
    outfit_requested = pyqtSignal(str)
    trick_requested = pyqtSignal(str)

    def __init__(self, store, settings, thermometer, battery_info, locked, parent=None,
                 controls=False, saves=True):
        """controls adds the pages that need Volt himself. saves=False hides those that need the store."""
        super().__init__(parent, Qt.WindowType.Window)
        self.store, self.settings = store, settings
        self.thermometer, self.battery_info, self.locked = thermometer, battery_info, locked
        self.character_info = lambda: None
        self.actions_enabled = False
        self.controls, self.opened = controls, False
        self.origin = lambda: None  # where Volt is, to open on his monitor
        self.trick_availability = lambda _name: "Desktop tricks require the X11/XWayland pet."
        self.wardrobe_signature = None
        self.setWindowTitle("Volt — desktop companion")
        self.setObjectName("dashboard")
        self.setStyleSheet(STYLE)
        self.resize(920, 680)
        self.sampler = Sampler()
        self.live_sampler = Sampler()
        self.alert = None
        self.latest = None
        self.sampling = False
        self.closing = threading.Event()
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
        self.sidebar = sidebar = QWidget(objectName="sidebar")
        side = QVBoxLayout(sidebar)
        side.setSpacing(8)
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
        name = QLabel("VOLT", objectName="brand")
        brand_row.addWidget(name)
        brand_row.addStretch()
        side.addWidget(brand)
        motto = QLabel("YOUR LITTLE CO-PILOT", objectName="eyebrow")
        side.addWidget(motto)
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
        self.wide_only = (name, motto, footer)

        self.content = content = QWidget()
        layout = QVBoxLayout(content)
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
        if controls:
            self.add_page("Battery", "Charge, health and battery controls.", self.battery_page())
            self.add_page("Computer", "See what your computer is working on.", self.computer_page())
            self.add_page("Volt settings", "Make your companion feel at home.", self.settings_page())
        if not saves:
            for title in ("Productivity", "Reminders", "History & privacy"):
                self.navigation.item(self.page_index(title)).setHidden(True)
        self.compact = None
        self.setMinimumWidth(NARROWEST)
        self.fit_sidebar()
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
        item = QListWidgetItem(navigation_icon(title), title)
        item.setData(Qt.ItemDataRole.AccessibleTextRole, title)
        self.navigation.addItem(item)
        return index

    def fit_sidebar(self):
        """In a small window the sidebar shows only its icons, so the pages have room."""
        compact = self.width() < ROOMY
        if compact == self.compact:
            return
        self.compact = compact
        self.sidebar.setFixedWidth(64 if compact else 205)
        side = 10 if compact else 16
        self.sidebar.layout().setContentsMargins(side, 26, side, 20)
        margin = 16 if compact else 32
        self.content.layout().setContentsMargins(margin, 27, margin, 20)
        for label in self.wide_only:
            label.setVisible(not compact)
        for index in range(self.navigation.count()):
            title, item = self.tabs.tabText(index), self.navigation.item(index)
            item.setText("" if compact else title)
            item.setToolTip(title if compact else "")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "compact"):
            self.fit_sidebar()

    def page_index(self, title):
        return next(i for i in range(self.tabs.count()) if self.tabs.tabText(i) == title)

    def show_page(self, title):
        self.navigation.setCurrentRow(self.page_index(title))

    @staticmethod
    def controls_page():
        page = QWidget(objectName="controlsPage")
        box = QVBoxLayout(page)
        box.setContentsMargins(18, 18, 18, 18)
        box.setSpacing(10)
        return page, box

    def bring_up(self):
        """Open in the center of the monitor Volt is on, or come to the front."""
        if not self.isVisible():
            area = monitor_at(self.origin() or QApplication.primaryScreen().geometry().center())
            self.resize(min(self.width(), area.width()), min(self.height(), area.height()))
            self.move(area.center() - self.rect().center())
            if self.controls:
                self.refresh_chart()
        self.show()
        self.raise_()
        self.activateWindow()

    def start_page(self):
        """Start what the page in view needs, and stop what the others were doing."""
        if not self.controls:
            return
        self.gauge_timer.stop()
        title = self.tabs.tabText(self.tabs.currentIndex())
        if not self.opened:
            return
        if title == "Battery":
            self.chart.replay()
        elif title == "Computer":
            self.rewind_computer()
            self.system.reset()
            self.gauge_timer.start(700)  # a quick first look, then every 2 seconds
        elif title == "Volt settings":
            character = self.character_info()
            self.about_him.setText("\n".join(character["story"]) if character else "")

    def select_page(self, index):
        if index < 0:
            return
        if self.tabs.tabText(index) != "Care & play":
            self.trick_preview.stop()
        self.tabs.setCurrentIndex(index)
        self.page_title.setText(self.tabs.tabText(index))
        self.page_subtitle.setText(self.page_descriptions[index])
        self.start_page()

    def showEvent(self, event):
        super().showEvent(event)
        self.opened = True
        if self.controls:
            self.refresh_battery(self.battery_info())
        self.start_page()
        self.refresh_system()

    def hideEvent(self, event):
        if hasattr(self, "trick_preview"):
            self.trick_preview.stop()
        super().hideEvent(event)
        self.opened = False
        if hasattr(self, "gauge_timer"):
            self.gauge_timer.stop()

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
        connection = samples and (samples[-1][5] or samples[-1][9])
        self.current.setText(
            f"CPU: {self.value(values['cpu'], '%')}   "
            f"Memory: {self.value(values['memory'], ' GiB', 2**30)} used of "
            f"{self.value(values['memory_total'], ' GiB', 2**30)}\n"
            f"Temperature: {self.value(values['temperature'], ' °C')}   "
            f"Free space (home): {self.value(values['disk_free'], ' GiB', 2**30)} of "
            f"{self.value(values['disk_total'], ' GiB', 2**30)}\n"
            f"Battery: {self.value(values['battery'], '%')}   "
            f"Network: {self.live_sampler.interface_status()} (not an internet test)\n"
            f"Last recorded connection: {connection or 'Unavailable'}")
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

        if not samples and not self.settings.get("record_history", False):
            self.history.setText("System history is off. You can turn it on under History & privacy.")
            return
        self.history.setText(f"Local history: {len(samples)} samples over up to 30 days.\n"
                             f"Sample averages — CPU: {average(1, '%')}   "
                             f"Memory: {average(2, ' GiB', 2**30)}   "
                             f"Temperature: {average(3, ' °C')}\n{traffic} "
                             "Traffic has gaps with multiple interfaces, resets, or while Volt is stopped.")

    def shutdown(self):
        """Stop everything before Volt quits.

        Don't connect this to destroyed: when Python throws the window away, its attributes may
        already be gone by then, and an error there ends the whole program.
        """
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
