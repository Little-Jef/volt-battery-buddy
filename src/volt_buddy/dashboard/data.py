"""Private local storage for Volt's productivity data and system history."""
import os
import sqlite3
import time
from pathlib import Path

RETENTION = 30 * 24 * 60 * 60
SAMPLE_PERIOD = 5 * 60


class Store:
    def __init__(self, path):
        """path is None to keep everything in memory only, when the file can't be opened."""
        if path is not None:
            path = Path(path)
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            descriptor = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            try:
                os.fchmod(descriptor, 0o600)
            finally:
                os.close(descriptor)
        self.db = sqlite3.connect(":memory:" if path is None else path)
        self.db.execute("PRAGMA secure_delete = ON")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version > 1:
            self.close()
            raise sqlite3.DatabaseError("Volt's data was created by a newer version.")
        if version == 0:
            self.db.executescript("""
                BEGIN;
                CREATE TABLE tasks (
                    id INTEGER PRIMARY KEY,
                    text TEXT NOT NULL,
                    completed_at REAL
                );
                CREATE TABLE reminders (
                    id INTEGER PRIMARY KEY,
                    text TEXT NOT NULL,
                    due_at REAL NOT NULL,
                    delivered_at REAL
                );
                CREATE TABLE focus_sessions (
                    id TEXT PRIMARY KEY,
                    completed_at REAL NOT NULL
                );
                CREATE TABLE samples (
                    timestamp REAL PRIMARY KEY,
                    cpu REAL, memory REAL, temperature REAL, disk_free INTEGER,
                    network TEXT, received INTEGER, sent INTEGER,
                    battery INTEGER, connectivity TEXT
                );
                PRAGMA user_version = 1;
                COMMIT;
            """)

    def close(self):
        db = getattr(self, "db", None)
        if db is not None:
            self.db = None
            db.close()

    def __del__(self):
        self.close()

    def add_task(self, text):
        text = text.strip()
        if not text:
            raise ValueError("A task needs a description.")
        with self.db:
            return self.db.execute("INSERT INTO tasks (text) VALUES (?)", (text,)).lastrowid

    def tasks(self):
        return self.db.execute("SELECT id, text, completed_at FROM tasks ORDER BY id DESC").fetchall()

    def edit_task(self, task_id, text):
        text = text.strip()
        if not text:
            raise ValueError("A task needs a description.")
        with self.db:
            self.db.execute("UPDATE tasks SET text = ? WHERE id = ?", (text, task_id))

    def complete_task(self, task_id, completed, now=None):
        with self.db:
            if completed:
                self.db.execute("UPDATE tasks SET completed_at = ? "
                                "WHERE id = ? AND completed_at IS NULL",
                                (time.time() if now is None else now, task_id))
            else:
                self.db.execute("UPDATE tasks SET completed_at = NULL WHERE id = ?", (task_id,))

    def delete_task(self, task_id):
        with self.db:
            self.db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))

    def add_reminder(self, text, due_at):
        text = text.strip()
        if not text:
            raise ValueError("A reminder needs a description.")
        with self.db:
            return self.db.execute("INSERT INTO reminders (text, due_at) VALUES (?, ?)",
                                   (text, due_at)).lastrowid

    def due_reminders(self, now=None):
        now = time.time() if now is None else now
        return self.db.execute(
            "SELECT id, text, due_at FROM reminders WHERE delivered_at IS NULL AND due_at <= ? "
            "ORDER BY due_at, id", (now,)).fetchall()

    def reminders(self):
        return self.db.execute(
            "SELECT id, text, due_at FROM reminders WHERE delivered_at IS NULL "
            "ORDER BY due_at, id").fetchall()

    def edit_reminder(self, reminder_id, text, due_at):
        text = text.strip()
        if not text:
            raise ValueError("A reminder needs a description.")
        with self.db:
            self.db.execute("UPDATE reminders SET text = ?, due_at = ? WHERE id = ?",
                            (text, due_at, reminder_id))

    def delete_reminder(self, reminder_id):
        with self.db:
            self.db.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))

    def mark_delivered(self, reminder_id, now=None):
        with self.db:
            self.db.execute("UPDATE reminders SET delivered_at = ? WHERE id = ?",
                            (time.time() if now is None else now, reminder_id))

    def snooze(self, reminder_id, due_at):
        with self.db:
            self.db.execute("UPDATE reminders SET due_at = ?, delivered_at = NULL WHERE id = ?",
                            (due_at, reminder_id))

    def record_focus(self, session_id, completed_at=None):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO focus_sessions VALUES (?, ?)",
                            (session_id, time.time() if completed_at is None else completed_at))

    def summary(self, start, end):
        focus = self.db.execute(
            "SELECT count(*) FROM focus_sessions WHERE completed_at >= ? AND completed_at < ?",
            (start, end)).fetchone()[0]
        tasks = self.db.execute(
            "SELECT count(*) FROM tasks WHERE completed_at >= ? AND completed_at < ?",
            (start, end)).fetchone()[0]
        return focus, tasks

    def save_sample(self, timestamp, cpu, memory, temperature, disk_free, network, received, sent,
                    battery=None, connectivity=None):
        with self.db:
            self.db.execute("""INSERT INTO samples VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            ON CONFLICT(timestamp) DO UPDATE SET
                                cpu = excluded.cpu, memory = excluded.memory,
                                temperature = excluded.temperature, disk_free = excluded.disk_free,
                                network = CASE WHEN samples.network IS excluded.network
                                               THEN excluded.network ELSE NULL END,
                                received = CASE WHEN samples.received IS NULL THEN excluded.received
                                                WHEN excluded.received IS NULL THEN samples.received
                                                ELSE samples.received + excluded.received END,
                                sent = CASE WHEN samples.sent IS NULL THEN excluded.sent
                                            WHEN excluded.sent IS NULL THEN samples.sent
                                            ELSE samples.sent + excluded.sent END,
                                battery = excluded.battery, connectivity = excluded.connectivity""",
                            (timestamp, cpu, memory, temperature, disk_free, network, received, sent,
                             battery, connectivity))
            self.db.execute("DELETE FROM samples WHERE timestamp < ?", (timestamp - RETENTION,))

    def prune(self, now=None):
        with self.db:
            self.db.execute("DELETE FROM samples WHERE timestamp < ?",
                            ((time.time() if now is None else now) - RETENTION,))

    def samples(self, since):
        return self.db.execute(
            "SELECT timestamp, cpu, memory, temperature, disk_free, network, received, sent, "
            "battery, connectivity FROM samples WHERE timestamp >= ? ORDER BY timestamp",
            (since,)).fetchall()

    def clear_history(self):
        with self.db:
            self.db.execute("DELETE FROM samples")
