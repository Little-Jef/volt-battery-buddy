"""Read local system totals without retaining process or window information."""
import shutil
import subprocess
import time
from pathlib import Path


class Sampler:
    def __init__(self, proc=Path("/proc"), network=Path("/sys/class/net")):
        self.proc, self.network = proc, network
        self.previous_cpu = None
        self.previous_network = None

    def cpu(self):
        try:
            numbers = [int(value) for value in (self.proc / "stat").read_text().splitlines()[0].split()[1:9]]
            total, idle = sum(numbers), numbers[3] + numbers[4]
        except (OSError, ValueError, IndexError):
            self.previous_cpu = None
            return None
        previous, self.previous_cpu = self.previous_cpu, (total, idle)
        if previous is None or total <= previous[0] or idle < previous[1]:
            return None
        return max(0.0, min(100.0, 100 * (1 - (idle - previous[1]) / (total - previous[0]))))

    def memory(self):
        try:
            lines = (self.proc / "meminfo").read_text().splitlines()
            values = {line.split(":")[0]: int(line.split()[1]) for line in lines}
            return (values["MemTotal"] - values["MemAvailable"]) * 1024, values["MemTotal"] * 1024
        except (OSError, ValueError, IndexError, KeyError):
            return None, None

    def network_totals(self):
        try:
            interfaces = self.active_interfaces()
            if len(interfaces) != 1:
                self.previous_network = None
                status = "No active interface" if not interfaces else "Multiple active interfaces"
                return None, status, None, None
            interface = interfaces[0]
            received = int((interface / "statistics/rx_bytes").read_text())
            sent = int((interface / "statistics/tx_bytes").read_text())
        except (OSError, ValueError):
            self.previous_network = None
            return None, None, None, None
        name = self.connection_name(interface.name)
        now, wall = time.monotonic(), time.time()
        previous = self.previous_network
        self.previous_network = (interface.name, name, received, sent, now, wall)
        if (previous is None or previous[:2] != (interface.name, name)
                or not 0 <= now - previous[4] <= 600
                or abs((wall - previous[5]) - (now - previous[4])) > 3
                or received < previous[2] or sent < previous[3]):
            return name, "Interface up", None, None
        return name, "Interface up", received - previous[2], sent - previous[3]

    def active_interfaces(self):
        return [entry for entry in self.network.iterdir()
                if entry.name != "lo" and (entry / "operstate").read_text().strip() == "up"]

    def interface_status(self):
        try:
            count = len(self.active_interfaces())
        except OSError:
            return "Unavailable"
        return "No active interface" if count == 0 else (
            "One interface up" if count == 1 else "Multiple interfaces up")

    @staticmethod
    def connection_name(interface):
        if not shutil.which("nmcli"):
            return None
        try:
            reply = subprocess.run(
                ["nmcli", "-g", "GENERAL.CONNECTION", "device", "show", interface],
                capture_output=True, text=True, timeout=2, check=True)
        except (OSError, subprocess.SubprocessError):
            return None
        name = reply.stdout.strip()
        return name if name and name != "--" else None

    def read(self, thermometer, battery_info, collect_network=True):
        try:
            disk = shutil.disk_usage(Path.home())
            disk_free, disk_total = disk.free, disk.total
        except OSError:
            disk_free = disk_total = None
        memory, memory_total = self.memory()
        name, connectivity, received, sent = (self.network_totals() if collect_network
                                               else (None, None, None, None))
        return {
            "cpu": self.cpu(), "memory": memory, "memory_total": memory_total,
            "temperature": thermometer(), "disk_free": disk_free, "disk_total": disk_total,
            "network": name, "received": received, "sent": sent,
            "battery": battery_info.get("percent") if battery_info.get("status") != "No battery" else None,
            "connectivity": connectivity,
        }
