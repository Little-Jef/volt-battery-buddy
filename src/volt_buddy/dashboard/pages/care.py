"""Treats, games and tricks."""
from PyQt6.QtCore import QEasingCurve, QPropertyAnimation
from PyQt6.QtWidgets import (QGridLayout, QLabel, QListWidget, QProgressBar, QPushButton,
                             QVBoxLayout, QWidget)

from volt_buddy.character.tricks import TRICK_LIST
from volt_buddy.dashboard.widgets import TrickPreview


class CarePage:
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
