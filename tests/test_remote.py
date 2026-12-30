"""Checks the volt command: its private socket, and what it prints."""
import contextlib
import io
import json
import socket
import stat
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from volt_buddy import remote  # noqa: E402
from volt_buddy.power import battery  # noqa: E402

INFO = {"percent": 80, "status": "Not charging", "plugged": True, "health": 86, "watts": 0.0,
        "hours": None}


class RemoteTest(unittest.TestCase):
    def setUp(self):
        folder = Path(tempfile.mkdtemp())
        for name, value in (("DATA", folder), ("SETTINGS", folder / "settings.json"),
                            ("read", lambda: dict(INFO))):
            patch = mock.patch.object(battery, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.heard = []

    def volt_answers(self, *reply):
        server = remote.listen()
        server.setblocking(True)
        self.addCleanup(server.close)

        def handle(*words):
            self.heard.append(words)
            return reply
        threading.Thread(target=remote.answer, args=(server, handle), daemon=True).start()

    def run_command(self, *words):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["volt", *words]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                self.assertRaises(SystemExit) as end:
            remote.main()
        return end.exception.code, out.getvalue(), err.getvalue()

    def test_carries_a_message(self):
        self.volt_answers(True, "")
        self.assertEqual(self.run_command("say", "Build", "done! ✓"), (0, "", ""))
        self.assertEqual(self.heard, [("say", "Build done! ✓")])

    def test_says_when_he_could_not(self):
        self.volt_answers(False, "Volt is busy.")
        self.assertEqual(self.run_command("trick"), (1, "", "Volt is busy.\n"))
        self.assertEqual(self.heard, [("trick",)])

    def test_status_shows_the_battery_even_when_he_is_not_running(self):
        code, out, err = self.run_command("status")
        self.assertEqual((code, out), (1, "Battery: 80%, plugged in, health 86%\n"))
        self.assertIn("isn't running", err)

    def test_waits_for_him_if_he_is_only_just_starting(self):
        starting = threading.Timer(0.4, self.volt_answers, (True, ""))
        starting.start()
        self.assertEqual(self.run_command("say", "Hi"), (0, "", ""))
        starting.join()
        self.assertEqual(self.heard, [("say", "Hi")])

    def test_only_you_can_open_the_socket(self):
        remote.listen().close()
        self.assertEqual(stat.S_IMODE(remote.address().stat().st_mode), 0o600)

    def test_a_socket_left_by_a_crash_is_replaced(self):
        remote.listen().close()
        self.assertIsNone(remote.ask("status"))
        self.volt_answers(True, "here")
        self.assertEqual(remote.ask("status"), (True, "here"))

    def test_nonsense_does_no_harm(self):
        for sent in (b"", b"hello\n", b"{}\n", b"[]\n", b"[1]\n", b"\xff\n", b"[" * 60000 + b"\n"):
            server = remote.listen()
            with server, socket.socket(socket.AF_UNIX) as client:
                client.connect(str(remote.address()))
                client.sendall(sent)
                client.shutdown(socket.SHUT_WR)
                remote.answer(server, lambda *_: self.fail("should not get this far"))
                self.assertFalse(json.loads(client.recv(1000))[0])

    def test_a_silent_caller_does_not_hold_him_up(self):
        with remote.listen() as server, socket.socket(socket.AF_UNIX) as client:
            client.connect(str(remote.address()))
            start = time.monotonic()
            remote.answer(server, lambda *_: self.fail("nothing was asked"))
            self.assertLess(time.monotonic() - start, 1)


if __name__ == "__main__":
    unittest.main()
