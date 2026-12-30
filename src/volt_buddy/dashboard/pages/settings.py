"""Volt's settings: his size, energy and bedtime, what he shows, and starting at login."""
import re
import sys
import sysconfig
from pathlib import Path

from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton

from volt_buddy.dashboard.widgets import Choice
from volt_buddy.power import battery

HERE = Path(__file__).resolve().parents[4]  # the project folder, unless pip installed him
# Named after his first name, so people who had him then don't get two.
AUTOSTART = Path.home() / ".config/autostart/battery-buddy.desktop"
SIZES = [("small", "Small"), ("medium", "Medium"), ("large", "Large")]
ENERGIES = [("calm", "Calm"), ("normal", "Normal"), ("playful", "Playful")]
BEDTIMES = [(21, "9 PM"), (22, "10 PM"), (23, "11 PM"), (0, "12 AM"), (None, "Never")]


def launcher():
    """The restart wrapper in a source install, or the installed console command."""
    bundled = HERE / "start.sh"
    if bundled.is_file():
        return bundled
    running = Path(sys.argv[0]).resolve()
    if running.name == "volt-desktop-buddy" and running.is_file():
        return running
    return Path(sysconfig.get_path("scripts")) / "volt-desktop-buddy"


def login_entry_is_old():
    """Whether it has his old name, or starts a copy that's gone, as after a package was renamed."""
    try:
        entry = AUTOSTART.read_text()
    except (OSError, UnicodeError):
        return False
    command = re.search(r'^Exec="?([^"\n]+)"?$', entry, re.MULTILINE)
    return "Name=Battery Buddy" in entry or bool(command and not Path(command[1]).exists())


class SettingsPage:
    def settings_page(self):
        page, box = self.controls_page()
        self.choices = {}
        wardrobe = QPushButton("Open Volt's wardrobe")
        wardrobe.clicked.connect(lambda: self.show_page("Wardrobe"))
        box.addWidget(wardrobe)
        for name, key, options, usual in (("Size", "size", SIZES, "medium"),
                                          ("Energy", "energy", ENERGIES, "normal"),
                                          ("Bedtime", "bedtime", BEDTIMES, 23)):
            self.choices[key] = Choice(self, options, self.settings.get(key, usual),
                                       lambda value, k=key: self.set_option(k, value))
            row = QHBoxLayout()
            label = QLabel(name)
            label.setFixedWidth(62)
            row.addWidget(label)
            row.addLayout(self.choices[key], 1)
            box.addLayout(row)
        note = QLabel("Holiday auto dresses him up for holidays. Calm moves the least and uses "
                      "the least power.", objectName="dim")
        note.setWordWrap(True)
        box.addWidget(note)
        box.addSpacing(4)
        self.quiet = QCheckBox("Quiet mode: no wandering, chasing or dancing",
                               checked=self.settings.get("quiet", False))
        self.quiet.toggled.connect(lambda on: self.set_option("quiet", on))
        self.dance = QCheckBox("Dance when music is playing",
                               checked=self.settings.get("dance", True))
        self.dance.toggled.connect(lambda on: self.set_option("dance", on))
        self.stay = QCheckBox("Stay where I put you", checked=self.settings.get("stay", False))
        self.stay.toggled.connect(self.stay_changed)
        self.keep_awake = QCheckBox("Keep the screen on",
                                    checked=self.settings.get("keep_awake", False))
        self.keep_awake.setToolTip("Stop the screen turning off or locking by itself while Volt is running.")
        self.keep_awake.toggled.connect(lambda on: self.set_option("keep_awake", on))
        self.show_cable = QCheckBox("Show charging cable",
                                    checked=self.settings.get("show_cable", False))
        self.show_cable.toggled.connect(lambda on: self.set_option("show_cable", on))
        self.show_sign = QCheckBox("Show battery sign",
                                   checked=self.settings.get("show_sign", False))
        self.show_sign.toggled.connect(lambda on: self.set_option("show_sign", on))
        self.show_percent = QCheckBox("Show battery percentage",
                                      checked=self.settings.get("show_percent", False))
        self.show_percent.toggled.connect(lambda on: self.set_option("show_percent", on))
        self.reduced_motion = QCheckBox("Gentler trick animations",
                                        checked=self.settings.get("reduced_motion", False))
        self.reduced_motion.setToolTip("Reduce movement, rotation and effects during Volt's tricks.")
        self.reduced_motion.toggled.connect(lambda on: self.set_option("reduced_motion", on))
        if "autostart" not in self.settings:  # on by default, until you untick it
            self.set_autostart(True)
        elif login_entry_is_old():
            self.set_autostart(True)
        login = QCheckBox("Start at login", checked=AUTOSTART.exists())
        login.toggled.connect(self.set_autostart)
        for tick in (self.quiet, self.dance, self.stay, self.keep_awake, self.show_cable,
                     self.show_sign, self.show_percent, self.reduced_motion, login):
            box.addWidget(tick)
        box.addStretch()
        row = QHBoxLayout()
        self.about_him = QLabel("", objectName="dim")
        row.addWidget(self.about_him)
        row.addStretch()
        leave = QPushButton("Quit Volt")
        leave.clicked.connect(self.quit_clicked)
        row.addWidget(leave)
        box.addLayout(row)
        return page

    def set_option(self, name, value):
        self.settings[name] = value
        battery.save_settings(self.settings)
        self.setting_changed.emit(name)

    def set_autostart(self, on):
        self.settings["autostart"] = on
        battery.save_settings(self.settings)
        if on:
            AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
            AUTOSTART.write_text(
                "[Desktop Entry]\nType=Application\nName=Volt Desktop Buddy\n"
                f'Exec="{launcher()}"\n')
        else:
            AUTOSTART.unlink(missing_ok=True)
