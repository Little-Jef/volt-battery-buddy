"""Getting the computer ready for the night: a checklist of heavy programs to close.

Nothing happens until you press the button. Programs are asked to close as if you'd clicked
their X, so they can still offer to save your work. Volt never forces them.
"""
import shutil

from PyQt6.QtCore import QProcess, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from volt_buddy.computer import system
from volt_buddy.computer.desktop import FLOATING, monitor_at
from volt_buddy.dashboard.widgets import Choice
from volt_buddy.power import battery

LOOK = 2000              # milliseconds spent watching how busy everything is
BUSY, BIG = 2, 0.4       # percent of the processor, or GB of memory, that makes a program heavy
# These often have something running inside, so they start out unticked.
CAREFUL = ("term", "konsole", "kitty", "alacritty", "foot", "tilix", "wezterm", "ghostty",
           "code", "codium", "cursor", "jetbrains", "idea", "pycharm", "emacs", "virt", "vmware")
ENDINGS = [("screen", "Screen off"), ("sleep", "Sleep")]

STYLE = """
#panel { background: #282a36; border: 1px solid #6272a4; border-radius: 14px; }
QLabel, QCheckBox { color: #f8f8f2; font-size: 13px; }
#title { font-size: 16px; font-weight: bold; }
#dim { color: #b6bfdb; font-size: 12px; }
QPushButton { background: #44475a; color: #f8f8f2; border: 0; border-radius: 7px;
              padding: 7px 11px; font-size: 13px; }
QPushButton:hover { background: #565a73; }
QPushButton:checked { background: #bd93f9; color: #21222c; font-weight: bold; }
QPushButton:disabled { color: #8a8ea3; }
QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid #b6bfdb; border-radius: 4px; }
QCheckBox::indicator:checked { background: #bd93f9; border-color: #bd93f9; }
"""


def is_careful(*names):
    return any(word in name.lower() for name in names for word in CAREFUL)


def can_sleep():
    return shutil.which("systemctl") is not None


def sleep_now():
    QProcess.startDetached("systemctl", ["suspend"])


def heavy_programs(windows, before, after):
    """Programs with windows that use a lot, busiest first: [(name, windows, note, careful)].

    What a program started counts towards it, such as a browser's tabs.
    """
    found = {}
    for window, pid, kind in windows:
        used = system.family_use(pid, before, after)
        process = after[1][pid].name if used else ""
        name = system.FRIENDLY.get(process) or kind or process or "Unknown program"
        entry = found.setdefault(name, [set(), {}, False])
        entry[0].add(window)
        entry[1][pid] = used
        entry[2] |= is_careful(process, kind)
    programs = []
    for name, (ids, uses, careful) in found.items():
        if None in uses.values():  # in a sandbox, which hides its real process
            programs.append((0, 0, name, ids, "couldn't measure", True))
            continue
        busy, memory = (sum(use[i] for use in uses.values()) for i in (0, 1))
        if busy >= BUSY or memory >= BIG:
            programs.append((busy, memory, name, ids, f"{busy:.0f}% processor, {memory:.1f} GB",
                             careful))
    programs.sort(key=lambda program: program[:2], reverse=True)
    return [program[2:] for program in programs]


class NightCard(QWidget):
    """What to close, and what to do after. Emits chosen({window: name}, lower, ending)."""
    chosen = pyqtSignal(dict, bool, str)

    def __init__(self, settings, desktop, can_lower):
        super().__init__(None, FLOATING)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Get ready for the night")
        self.settings, self.desktop = settings, desktop
        self.ticks = {}  # name -> (checkbox, windows)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QWidget(objectName="panel")
        frame.setStyleSheet(STYLE)
        frame.setFixedWidth(372)
        outer.addWidget(frame)
        self.frame = frame
        box = QVBoxLayout(frame)
        box.setContentsMargins(16, 14, 16, 14)
        box.setSpacing(10)
        box.addWidget(QLabel("Get ready for the night", objectName="title"))
        self.heading = QLabel("Looking for heavy programs...")
        box.addWidget(self.heading)
        self.list = QVBoxLayout()
        self.list.setSpacing(8)
        box.addLayout(self.list)
        self.note = QLabel("", objectName="dim")
        self.note.setWordWrap(True)
        box.addWidget(self.note)
        box.addSpacing(2)
        self.lower = QCheckBox("Rest the battery at 70% (asks for your password)",
                               checked=can_lower and settings.get("night_lower", True))
        self.lower.setVisible(can_lower)
        box.addWidget(self.lower)
        self.ending = settings.get("night_ending", "screen") if can_sleep() else "screen"
        self.endings = Choice(self, ENDINGS if can_sleep() else ENDINGS[:1], self.ending, self.pick)
        row = QHBoxLayout()
        row.addWidget(QLabel("Then"))
        row.addLayout(self.endings, 1)
        box.addLayout(row)
        row = QHBoxLayout()
        self.cancel = QPushButton("Not now")
        self.cancel.clicked.connect(self.close)
        self.go = QPushButton("Good night", enabled=False)
        self.go.clicked.connect(self.choose)
        row.addWidget(self.cancel)
        row.addStretch()
        row.addWidget(self.go)
        box.addLayout(row)
        self.before = system.snapshot()
        self.look = QTimer(self, timeout=self.fill, singleShot=True)
        self.look.start(LOOK)

    def pick(self, ending):
        self.ending = ending

    def open_near(self, spot):
        self.spot = spot
        self.show()
        self.place()

    def place(self):
        """The very center of the monitor Volt is on."""
        inside = self.frame.layout()
        inside.activate()
        self.frame.setFixedHeight(max(inside.totalHeightForWidth(self.frame.width()),
                                      inside.totalSizeHint().height()))
        self.layout().activate()
        self.adjustSize()
        area = monitor_at(self.spot)
        screen = QGuiApplication.screenAt(area.center())
        # The whole monitor, as the usable area leaves out the desktop's own panels.
        middle = QRectF(screen.geometry() if screen else area).center()
        self.move(round(middle.x() - self.width() / 2), round(middle.y() - self.height() / 2))

    def fill(self):
        programs = heavy_programs(self.desktop.programs(), self.before, system.snapshot())
        kept = self.settings.get("night_close", {})
        for name, windows, use, careful in programs[:8]:
            tick = QCheckBox(f"{name}  ({use})", checked=kept.get(name, not careful))
            self.ticks[name] = tick, windows
            self.list.addWidget(tick)
            tick.show()  # so it counts towards the card's size right away
        self.heading.setText("Close these programs:" if programs else "Nothing heavy is open.")
        if programs:
            self.note.setText("They can still ask you to save. Leave anything with downloads "
                              "or work running unticked.")
        self.go.setEnabled(True)
        self.place()

    def choose(self):
        kept = self.settings.setdefault("night_close", {})
        kept.update({name: tick.isChecked() for name, (tick, _windows) in self.ticks.items()})
        self.settings["night_ending"] = self.ending
        if not self.lower.isHidden():
            self.settings["night_lower"] = self.lower.isChecked()
        battery.save_settings(self.settings)
        windows = {window: name for name, (tick, ids) in self.ticks.items()
                   if tick.isChecked() for window in ids}
        self.chosen.emit(windows, not self.lower.isHidden() and self.lower.isChecked(), self.ending)

    def wait(self, message, waiting):
        """Say what's going on, and lock the buttons while waiting."""
        self.note.setText(message)
        for button in (self.go, self.cancel):
            button.setEnabled(not waiting)
        self.place()
