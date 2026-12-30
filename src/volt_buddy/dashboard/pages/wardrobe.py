"""Choosing what Volt wears."""
from datetime import date

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from volt_buddy.character import outfits
from volt_buddy.character.rig import Rig
from volt_buddy.dashboard.widgets import HeroCard, Portrait


class WardrobePage:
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
