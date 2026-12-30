"""A limited native Wayland dashboard when no X11 display is available."""
import math
import os
import shutil
import sqlite3
import time
import uuid

from PyQt6.QtCore import QObject, QProcess, QTimer

from volt_buddy.computer.senses import Senses
from volt_buddy.dashboard.data import Store
from volt_buddy.dashboard.window import Dashboard
from volt_buddy.power import battery


class NativeDashboard(QObject):
    def __init__(self):
        super().__init__()
        self.settings = battery.load_settings()
        self.info = battery.read()
        self.locked = False
        self.senses = Senses()
        self.senses.locked.connect(self.set_locked)
        self.store = Store(battery.DATA / "companion.sqlite3")
        try:
            self.store.prune()
            self.dashboard = Dashboard(self.store, self.settings, self.senses.temperature,
                                        lambda: self.info, lambda: self.locked)
        except (sqlite3.Error, OSError):
            self.store.close()
            raise
        self.dashboard.capabilities.setText(
            "Native Wayland mode: the optional experimental pet walks along one screen edge. "
            "Window perching, pointer following, battery controls, the night checklist and "
            "the volt command need XWayland. Lock detection depends on your desktop.")
        self.dashboard.capabilities.show()
        self.dashboard.battery_button.setEnabled(False)
        self.dashboard.battery_button.hide()
        self.dashboard.native_controls.show()
        self.dashboard.native_pet.clicked.connect(self.toggle_pet)
        self.dashboard.native_hide.clicked.connect(self.dashboard.hide)
        self.dashboard.start_focus.connect(self.start_focus)
        self.dashboard.stop_focus.connect(self.stop_focus)
        self.overlay = None
        self.shutting_down = False
        self.probe_expired = False
        self.probe = QProcess(self)
        self.probe.finished.connect(self.probe_finished)
        self.probe.errorOccurred.connect(self.probe_error)
        self.probe_timer = QTimer(self, singleShot=True, timeout=self.probe_timeout)
        self.session = None
        self.focus_timer = QTimer(self, timeout=self.check_focus)
        self.refresh_timer = QTimer(self, timeout=self.refresh_battery)
        self.refresh_timer.start(10000)

    def show(self):
        self.dashboard.show()
        self.dashboard.raise_()
        self.dashboard.activateWindow()
        try:
            self.dashboard.refresh()
        except sqlite3.Error as error:
            self.dashboard.report_error(f"Could not read Volt's companion data: {error}")

    def refresh_battery(self):
        self.info = battery.read()
        if self.overlay is not None:
            self.overlay.set_battery(self.info)

    def set_locked(self, locked):
        self.locked = locked
        if locked:
            self.dashboard.reset_sampling()
        if self.overlay is not None:
            self.overlay.set_locked(locked)
            self.update_pet_pause()

    def toggle_pet(self):
        if self.overlay is not None:
            self.overlay.close()
            return
        command = shutil.which("wayland-info")
        if not command:
            self.dashboard.report_error("The experimental pet needs wayland-info to check "
                                        "compositor support.")
            return
        self.dashboard.native_pet.setEnabled(False)
        self.dashboard.status.setText("Checking Wayland compositor support...")
        self.probe_expired = False
        self.probe_timer.start(3000)
        self.probe.start(command, ["-i", "zwlr_layer_shell_v1"])

    def probe_timeout(self):
        self.probe_expired = True
        self.probe.kill()

    def probe_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.probe_timer.stop()
            self.dashboard.native_pet.setEnabled(True)
            if not self.shutting_down:
                self.dashboard.report_error(f"Could not check Wayland support: {self.probe.errorString()}")

    def probe_finished(self, code, status):
        self.probe_timer.stop()
        self.dashboard.native_pet.setEnabled(True)
        if self.shutting_down:
            return
        if self.probe_expired:
            self.dashboard.report_error("The Wayland capability check timed out.")
            return
        if code or status != QProcess.ExitStatus.NormalExit:
            detail = bytes(self.probe.readAllStandardError()).decode(errors="replace").strip()
            self.dashboard.report_error(f"Could not check Wayland support: {detail or 'wayland-info failed'}")
            return
        output = bytes(self.probe.readAllStandardOutput()).decode(errors="replace")
        if not any(line.strip().startswith("interface: 'zwlr_layer_shell_v1',")
                   for line in output.splitlines()):
            self.dashboard.report_error("This compositor does not advertise the layer-shell protocol.")
            return
        render_loop = os.environ.get("QSG_RENDER_LOOP", "")
        if render_loop not in ("", "basic"):
            self.dashboard.report_error("The experimental pet requires Qt's basic render loop.")
            return
        os.environ["QSG_RENDER_LOOP"] = "basic"
        try:
            from volt_buddy.wayland.overlay import NativeOverlay
            self.overlay = NativeOverlay(self.show, self.pet_closed, self.info)
        except (ImportError, OSError, RuntimeError) as error:
            self.dashboard.report_error(f"Could not start the experimental pet: {error}")
            return
        self.dashboard.native_pet.setText("Stop experimental desktop pet")
        self.dashboard.native_hide.setEnabled(True)
        self.dashboard.status.setText("Experimental pet active. Click Volt to open the dashboard.")
        self.overlay.set_locked(self.locked)
        self.update_pet_pause()

    def pet_closed(self):
        self.overlay = None
        self.dashboard.native_pet.setText("Start experimental desktop pet")
        self.dashboard.native_hide.setEnabled(False)
        if not self.shutting_down and not self.dashboard.isVisible():
            self.show()

    def update_pet_pause(self):
        if self.overlay is not None:
            working = self.session is not None and self.session[0] == "work"
            self.overlay.set_paused(self.locked or working or self.settings.get("quiet", False))

    def start_focus(self):
        self.session = ("work", uuid.uuid4().hex, time.monotonic() + 25 * 60)
        self.dashboard.focus_status.setText("Focus timer: 25 minutes started")
        self.dashboard.set_focus_countdown(25 * 60)
        self.focus_timer.start(1000)
        self.update_pet_pause()

    def stop_focus(self):
        self.session = None
        self.focus_timer.stop()
        self.dashboard.focus_status.setText("Focus timer: stopped")
        self.update_pet_pause()

    def check_focus(self):
        if self.session is None or self.locked:
            return
        kind, session_id, end = self.session
        now = time.monotonic()
        if now < end:
            self.dashboard.set_focus_countdown(math.ceil(end - now))
            return
        if kind == "work":
            try:
                self.store.record_focus(session_id, time.time() - (now - end))
                self.dashboard.refresh()
            except sqlite3.Error as error:
                self.dashboard.report_error(f"Could not save focus session: {error}")
            self.dashboard.notify("Time for a break!", title="Focus complete")
            if now < end + 300:
                self.session = ("break", None, end + 300)
                self.dashboard.focus_status.setText("Focus complete; break in progress")
                self.dashboard.set_focus_countdown(math.ceil(end + 300 - now))
                self.update_pet_pause()
                return
        self.session = None
        self.focus_timer.stop()
        self.dashboard.focus_status.setText("Focus timer: complete")
        self.dashboard.set_focus_countdown(0)
        self.update_pet_pause()

    def shutdown(self):
        self.shutting_down = True
        self.probe_timer.stop()
        if self.probe.state() != QProcess.ProcessState.NotRunning:
            self.probe.kill()
            self.probe.waitForFinished(1000)
        if self.overlay is not None:
            self.overlay.close()
            self.overlay = None
        self.focus_timer.stop()
        self.refresh_timer.stop()
        self.dashboard.shutdown()
