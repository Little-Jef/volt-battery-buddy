"""Tests for local companion data; no real desktop or user data is touched."""
import stat
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from volt_buddy.dashboard.data import RETENTION, Store  # noqa: E402


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "data.sqlite"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)

    def test_tasks_and_focus_survive_reopening_and_do_not_double_count(self):
        task = self.store.add_task("Test Volt")
        self.store.complete_task(task, True, 110)
        self.store.complete_task(task, True, 210)
        self.store.record_focus("first", 120)
        self.store.record_focus("first", 120)
        reopened = Store(self.path)
        try:
            self.assertEqual(reopened.summary(100, 200), (1, 1))
            reopened.complete_task(task, False)
            self.assertEqual(reopened.summary(100, 200), (1, 0))
        finally:
            reopened.close()

    def test_reminders_are_persistent_and_snoozable(self):
        reminder = self.store.add_reminder("Take a break", 100)
        self.store.edit_reminder(reminder, "Take a break", 100)
        self.assertEqual(self.store.due_reminders(99), [])
        self.assertEqual(self.store.due_reminders(100), [(reminder, "Take a break", 100)])
        self.store.mark_delivered(reminder, 100)
        self.assertEqual(self.store.due_reminders(101), [])
        self.store.snooze(reminder, 200)
        self.assertEqual(self.store.due_reminders(200), [(reminder, "Take a break", 200)])
        self.store.delete_reminder(reminder)
        self.assertEqual(self.store.reminders(), [])

    def test_retention_and_clear_leave_tasks_and_reminders(self):
        task = self.store.add_task("Keep")
        reminder = self.store.add_reminder("Keep too", 200)
        self.store.save_sample(10, None, None, None, None, "Network", None, None)
        self.store.save_sample(RETENTION + 11, 1, 2, None, 3, "Other", 4, 5)
        self.assertEqual(self.store.db.execute("SELECT network FROM samples").fetchall(),
                         [("Other",)])
        self.store.clear_history()
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM samples").fetchone()[0], 0)
        self.assertEqual(self.store.tasks()[0][0], task)
        self.assertEqual(self.store.due_reminders(200)[0][0], reminder)

    def test_database_is_private_on_creation(self):
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)

    def test_prune_preserves_boundary_and_productivity(self):
        task = self.store.add_task("Keep")
        for timestamp in (99, 100, 101):
            self.store.save_sample(timestamp, None, None, None, None, "Private name", None, None)
        self.store.prune(100 + RETENTION)
        self.assertEqual([row[0] for row in self.store.samples(0)], [100, 101])
        self.assertEqual(self.store.tasks()[0][0], task)

    def test_samples_in_one_bucket_preserve_measured_traffic_without_misattribution(self):
        self.store.save_sample(300, 10, 20, None, 30, "Home", 3, 5)
        self.store.save_sample(300, 11, 21, None, 31, "Work", 7, 9)
        self.store.save_sample(300, 12, 22, None, 32, "Work", None, None)
        sample = self.store.samples(0)[0]
        self.assertEqual(sample[1:8], (12, 22, None, 32, None, 10, 14))

    def test_newer_schema_is_reported_without_changing_data(self):
        self.store.db.execute("PRAGMA user_version = 2")
        with self.assertRaisesRegex(sqlite3.DatabaseError, "newer version"):
            Store(self.path)
        self.assertEqual(self.store.db.execute("PRAGMA user_version").fetchone()[0], 2)

    def test_close_is_safe_after_partial_initialization(self):
        Store.__new__(Store).close()
