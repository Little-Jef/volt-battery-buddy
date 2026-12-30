"""The task list and the focus timer."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QVBoxLayout, QWidget

from volt_buddy.dashboard.widgets import CountdownDisplay


class TasksPage:
    def productivity_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 4, 0)
        box.setSpacing(14)
        focus_card, focus_box = self.card("Focus", "Take 25 minutes for one thing at a time.")
        self.summary = QLabel()
        self.summary.setWordWrap(True)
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
